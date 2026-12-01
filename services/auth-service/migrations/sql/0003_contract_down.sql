-- downgrade of 0003_contract for auth_db. Only possible while no new 2-level address (district IS NULL) exists:
-- otherwise restoring NOT NULL on district fails and the downgrade stops (restore the backup instead).
DROP INDEX uq_addresses_one_default;
ALTER TABLE addresses DROP CONSTRAINT ck_addresses_phone;
ALTER INDEX ix_addresses_user RENAME TO ix_addresses_user_id;
ALTER TABLE addresses RENAME CONSTRAINT fk_addresses_user_id TO addresses_user_id_fkey;
ALTER TABLE addresses RENAME CONSTRAINT pk_addresses TO addresses_pkey;
COMMENT ON COLUMN addresses.district IS NULL;
ALTER TABLE addresses
    ALTER COLUMN district SET NOT NULL,
    ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN is_default DROP DEFAULT,
    ALTER COLUMN created_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP DEFAULT;

ALTER TABLE users DROP CONSTRAINT ck_users_phone;
ALTER TABLE users DROP CONSTRAINT ck_users_email_lower;
CREATE UNIQUE INDEX ix_users_email ON users (email);
ALTER TABLE users DROP CONSTRAINT uq_users_email;
ALTER TABLE users RENAME CONSTRAINT pk_users TO users_pkey;
ALTER TABLE users
    ALTER COLUMN password_changed_at DROP NOT NULL,
    ALTER COLUMN password_changed_at DROP DEFAULT,
    ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN role DROP DEFAULT,
    ALTER COLUMN is_active DROP DEFAULT,
    ALTER COLUMN created_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP DEFAULT;
-- backfilled values (legacy_district, password_changed_at, default flags) are kept: they are true facts, not new data.
