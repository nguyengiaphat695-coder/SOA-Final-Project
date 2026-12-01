-- downgrade of 0002_expand for auth_db

ALTER TABLE addresses DROP COLUMN legacy_district;
ALTER TABLE users DROP COLUMN password_changed_at;
ALTER TABLE users DROP COLUMN email_verified_at;
DROP TABLE outbox_events;
DROP TABLE login_attempts;
DROP TABLE refresh_sessions;
DROP TABLE account_tokens;
