-- 0003_contract for auth_db (P6-02): Backfill + Contract after 0002_expand.
-- Rules: ERD_SPECIFICATION.md 10.1/10.4, BR-AUTH-01/12, Architect decisions 01/12/2026 (IMPLEMENTATION_PLAN.md, P6-00).
-- Runs in ONE transaction (Alembic transaction_per_migration): any failed check rolls everything back.

-- ---------------------------------------------------------------- pre-checks: stop, never "fix" data silently
DO $$
DECLARE n_upper int; n_dup int; n_phone int; n_addr_phone int;
BEGIN
  SELECT count(*) INTO n_upper FROM users WHERE email <> lower(email);
  SELECT count(*) - count(DISTINCT lower(email)) INTO n_dup FROM users;
  SELECT count(*) INTO n_phone FROM users WHERE phone IS NOT NULL AND phone !~ '^0[0-9]{9}$';
  SELECT count(*) INTO n_addr_phone FROM addresses WHERE recipient_phone !~ '^0[0-9]{9}$';
  IF n_upper + n_dup + n_phone + n_addr_phone > 0 THEN
    RAISE EXCEPTION 'auth_db contract stopped: % e-mails not lower-case, % case-insensitive duplicates, % invalid user phones, % invalid recipient phones. Resolve manually (no automatic fix).',
      n_upper, n_dup, n_phone, n_addr_phone;
  END IF;
END $$;

-- ---------------------------------------------------------------- backfill
-- Real password-change date is unknown for legacy rows: the account creation time is the last known password set.
UPDATE users SET password_changed_at = created_at WHERE password_changed_at IS NULL;
-- email_verified_at stays NULL for every legacy account (decision: never auto-verify). Seed demo accounts are marked
-- verified by the application seed — a documented exception (BR-AUTH-11, README).

-- Three-level legacy addresses keep their district as history (BR-AUTH-12).
UPDATE addresses SET legacy_district = district WHERE legacy_district IS NULL AND district IS NOT NULL;

-- Default address (ERD 10.4): several defaults -> keep the newest; addresses but no default -> newest becomes default.
WITH ranked AS (
    SELECT id, row_number() OVER (PARTITION BY user_id ORDER BY created_at DESC, id DESC) AS rn
      FROM addresses WHERE is_default)
UPDATE addresses a SET is_default = false FROM ranked r WHERE a.id = r.id AND r.rn > 1;
UPDATE addresses SET is_default = true
 WHERE id IN (SELECT DISTINCT ON (user_id) id FROM addresses x
               WHERE NOT EXISTS (SELECT 1 FROM addresses d WHERE d.user_id = x.user_id AND d.is_default)
               ORDER BY user_id, created_at DESC, id DESC);

-- ---------------------------------------------------------------- contract: users
ALTER TABLE users
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN role SET DEFAULT 'customer',
    ALTER COLUMN is_active SET DEFAULT true,
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN password_changed_at SET DEFAULT now(),
    ALTER COLUMN password_changed_at SET NOT NULL;
ALTER TABLE users RENAME CONSTRAINT users_pkey TO pk_users;
ALTER TABLE users ADD CONSTRAINT uq_users_email UNIQUE (email);
DROP INDEX ix_users_email;
ALTER TABLE users ADD CONSTRAINT ck_users_email_lower CHECK (email = lower(email)) NOT VALID;
ALTER TABLE users VALIDATE CONSTRAINT ck_users_email_lower;
ALTER TABLE users ADD CONSTRAINT ck_users_phone CHECK (phone IS NULL OR phone ~ '^0[0-9]{9}$') NOT VALID;
ALTER TABLE users VALIDATE CONSTRAINT ck_users_phone;

-- ---------------------------------------------------------------- contract: addresses
ALTER TABLE addresses
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN is_default SET DEFAULT false,
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN district DROP NOT NULL;           -- deprecated: kept (with its data) until a later cleanup revision
COMMENT ON COLUMN addresses.district IS 'DEPRECATED since 0003_contract: copied to legacy_district; not written by the application; dropped by a later revision';
ALTER TABLE addresses RENAME CONSTRAINT addresses_pkey TO pk_addresses;
ALTER TABLE addresses RENAME CONSTRAINT addresses_user_id_fkey TO fk_addresses_user_id;
ALTER INDEX ix_addresses_user_id RENAME TO ix_addresses_user;
ALTER TABLE addresses ADD CONSTRAINT ck_addresses_phone CHECK (recipient_phone ~ '^0[0-9]{9}$') NOT VALID;
ALTER TABLE addresses VALIDATE CONSTRAINT ck_addresses_phone;
CREATE UNIQUE INDEX uq_addresses_one_default ON addresses (user_id) WHERE is_default;
