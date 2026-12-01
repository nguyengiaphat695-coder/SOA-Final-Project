-- BookStore3P target schema: notification_db (PostgreSQL 16)
-- GENERATED from the ERD model behind docs/ERD_SPECIFICATION.md (P6-00). Do not edit by hand.
-- Verification only in P6-00: applied to EMPTY databases; legacy data is migrated by staged revisions (IMPLEMENTATION_PLAN.md).

CREATE TABLE notifications (
    id UUID DEFAULT gen_random_uuid(),
    event_key VARCHAR(150) NOT NULL,
    type VARCHAR(30) NOT NULL,
    source_service VARCHAR(10) NOT NULL,
    recipient_email VARCHAR(150),
    recipient_name VARCHAR(120),
    template_data JSONB,
    secret_link TEXT,
    token_expires_at TIMESTAMPTZ,
    status VARCHAR(10) NOT NULL DEFAULT 'PENDING',
    attempt_count SMALLINT NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ,
    last_error VARCHAR(500),
    message_id VARCHAR(200),
    sent_at TIMESTAMPTZ,
    is_tombstone BOOLEAN NOT NULL DEFAULT false,
    resent_by UUID,
    resent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_notifications PRIMARY KEY (id),
    CONSTRAINT uq_notifications_event_key UNIQUE (event_key),
    CONSTRAINT ck_ntf_type CHECK (type IN ('EMAIL_VERIFICATION','PASSWORD_RESET','ORDER_PLACED','PAYMENT_CONFIRMED','ORDER_CANCELLED','REFUND_REQUESTED','REFUND_COMPLETED','SHIPMENT_HANDED_OVER')),
    CONSTRAINT ck_ntf_source CHECK (source_service IN ('AUTH','ORDER')),
    CONSTRAINT ck_ntf_status CHECK (status IN ('PENDING','SENT','FAILED','SKIPPED','CANCELLED')),
    CONSTRAINT ck_ntf_attempts CHECK (attempt_count BETWEEN 0 AND 6),
    CONSTRAINT ck_ntf_secret_link CHECK (secret_link IS NULL OR status = 'PENDING'),
    CONSTRAINT ck_ntf_token_resend CHECK (resent_by IS NULL OR type NOT IN ('EMAIL_VERIFICATION','PASSWORD_RESET')),
    CONSTRAINT ck_ntf_tombstone CHECK (NOT is_tombstone OR status = 'CANCELLED'),
    CONSTRAINT ck_ntf_recipient CHECK (is_tombstone OR recipient_email IS NOT NULL)
);
COMMENT ON TABLE notifications IS 'Thư thông báo: lưu trước khi gửi; idempotent theo event_key (BR-NTF-04/07).';

CREATE INDEX ix_ntf_due ON notifications (next_attempt_at) WHERE status = 'PENDING';
CREATE INDEX ix_ntf_failed ON notifications (updated_at) WHERE status = 'FAILED';
