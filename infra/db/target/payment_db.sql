-- BookStore3P target schema: payment_db (PostgreSQL 16)
-- GENERATED from the ERD model behind docs/ERD_SPECIFICATION.md (P6-00). Do not edit by hand.
-- Verification only in P6-00: applied to EMPTY databases; legacy data is migrated by staged revisions (IMPLEMENTATION_PLAN.md).

CREATE FUNCTION reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
END $$;

CREATE FUNCTION refund_completed_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status = 'COMPLETED' THEN
    RAISE EXCEPTION 'refund % is completed', OLD.id USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN COALESCE(NEW, OLD);
END $$;

CREATE TABLE payment_attempts (
    id UUID DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL,
    order_code VARCHAR(32) NOT NULL,
    user_id UUID NOT NULL,
    txn_ref VARCHAR(64) NOT NULL,
    amount BIGINT NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    vnp_create_date CHAR(14) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    payment_url TEXT,
    vnp_transaction_no VARCHAR(20),
    vnp_bank_code VARCHAR(20),
    vnp_response_code VARCHAR(4),
    vnp_transaction_status VARCHAR(4),
    paid_at TIMESTAMPTZ,
    review_flag VARCHAR(16),
    review_resolved_at TIMESTAMPTZ,
    review_resolved_by UUID,
    last_query_at TIMESTAMPTZ,
    next_query_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_payment_attempts PRIMARY KEY (id),
    CONSTRAINT uq_payment_attempts_txn_ref UNIQUE (txn_ref),
    CONSTRAINT uq_attempts_id_amount UNIQUE (id, amount),
    CONSTRAINT ck_attempts_status CHECK (status IN ('PENDING','PAID','FAILED','EXPIRED','UNCERTAIN','REFUND_PENDING','REFUNDED')),
    CONSTRAINT ck_attempts_amount CHECK (amount >= 5000),
    CONSTRAINT ck_attempts_paid CHECK (status NOT IN ('PAID','REFUND_PENDING','REFUNDED') OR (vnp_transaction_no IS NOT NULL AND paid_at IS NOT NULL)),
    CONSTRAINT ck_attempts_flag CHECK (review_flag IS NULL OR review_flag IN ('LATE_SUCCESS','CONFLICT','CUSTOMER_CARE')),
    CONSTRAINT ck_attempts_expiry CHECK (expires_at > created_at)
);
COMMENT ON TABLE payment_attempts IS 'Lần thử thanh toán VNPay (0..N mỗi đơn).';

CREATE TABLE cod_records (
    id UUID DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL,
    order_code VARCHAR(32),
    user_id UUID,
    amount BIGINT,
    status VARCHAR(12) NOT NULL,
    is_tombstone BOOLEAN NOT NULL DEFAULT false,
    collected_at TIMESTAMPTZ,
    settled_at TIMESTAMPTZ,
    settlement_ref VARCHAR(50),
    settled_by UUID,
    cancelled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_cod_records PRIMARY KEY (id),
    CONSTRAINT uq_cod_records_order_id UNIQUE (order_id),
    CONSTRAINT ck_cod_status CHECK (status IN ('COD_PENDING','COLLECTED','SETTLED','CANCELLED')),
    CONSTRAINT ck_cod_amount CHECK (is_tombstone OR (amount IS NOT NULL AND amount > 0 AND order_code IS NOT NULL AND user_id IS NOT NULL)),
    CONSTRAINT ck_cod_tombstone CHECK (NOT is_tombstone OR status = 'CANCELLED'),
    CONSTRAINT ck_cod_collected CHECK (status NOT IN ('COLLECTED','SETTLED') OR collected_at IS NOT NULL),
    CONSTRAINT ck_cod_settled CHECK (status <> 'SETTLED' OR (settled_at IS NOT NULL AND settlement_ref IS NOT NULL AND settled_by IS NOT NULL))
);
COMMENT ON TABLE cod_records IS 'Bản ghi tiền thu hộ COD của một đơn.';

CREATE TABLE refunds (
    id UUID DEFAULT gen_random_uuid(),
    attempt_id UUID NOT NULL,
    amount BIGINT NOT NULL,
    attempt_role VARCHAR(8) NOT NULL,
    reason VARCHAR(20) NOT NULL,
    status VARCHAR(10) NOT NULL DEFAULT 'REQUESTED',
    requested_by_type VARCHAR(10) NOT NULL,
    requested_by_id UUID,
    request_note VARCHAR(500),
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reference_no VARCHAR(50),
    completion_note VARCHAR(500),
    completed_by UUID,
    completed_at TIMESTAMPTZ,
    CONSTRAINT pk_refunds PRIMARY KEY (id),
    CONSTRAINT uq_refunds_attempt_id UNIQUE (attempt_id),
    CONSTRAINT fk_refunds_attempt_id FOREIGN KEY (attempt_id) REFERENCES payment_attempts (id) ON DELETE RESTRICT,
    CONSTRAINT ck_refunds_role CHECK (attempt_role IN ('COUNTED','EXCESS')),
    CONSTRAINT ck_refunds_reason CHECK (reason IN ('ORDER_CANCELLED','DELIVERY_FAILED','LATE_PAYMENT','DUPLICATE_PAYMENT')),
    CONSTRAINT ck_refunds_status CHECK (status IN ('REQUESTED','COMPLETED')),
    CONSTRAINT ck_refunds_requester CHECK (requested_by_type IN ('CUSTOMER','ADMIN','SYSTEM')),
    CONSTRAINT ck_refunds_completed CHECK ((status = 'COMPLETED') = (reference_no IS NOT NULL AND completed_by IS NOT NULL AND completed_at IS NOT NULL)),
    CONSTRAINT fk_refunds_attempt_amount FOREIGN KEY (attempt_id, amount) REFERENCES payment_attempts (id, amount)
);
COMMENT ON TABLE refunds IS 'Yêu cầu hoàn tiền mô phỏng cho một lần thử PAID (BR-REF).';

CREATE TABLE payment_logs (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY,
    attempt_id UUID,
    cod_record_id UUID,
    refund_id UUID,
    event_type VARCHAR(30) NOT NULL,
    raw_payload JSONB,
    signature_valid BOOLEAN,
    response_code VARCHAR(4),
    result_status VARCHAR(16),
    actor_id UUID,
    note VARCHAR(500),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_payment_logs PRIMARY KEY (id),
    CONSTRAINT fk_payment_logs_attempt_id FOREIGN KEY (attempt_id) REFERENCES payment_attempts (id) ON DELETE RESTRICT,
    CONSTRAINT fk_payment_logs_cod_record_id FOREIGN KEY (cod_record_id) REFERENCES cod_records (id) ON DELETE RESTRICT,
    CONSTRAINT fk_payment_logs_refund_id FOREIGN KEY (refund_id) REFERENCES refunds (id) ON DELETE RESTRICT,
    CONSTRAINT ck_paylogs_type CHECK (event_type IN ('CREATE_URL','RETURN','IPN','QUERYDR','LATE_SUCCESS','MANUAL_RESOLUTION','COD_EVENT','REFUND_EVENT')),
    CONSTRAINT ck_paylogs_manual CHECK (event_type <> 'MANUAL_RESOLUTION' OR (actor_id IS NOT NULL AND note IS NOT NULL))
);
COMMENT ON TABLE payment_logs IS 'Nhật ký thanh toán: tạo URL, Return, IPN, truy vấn, thao tác Admin (chỉ thêm).';

CREATE TABLE outbox_events (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY,
    event_id UUID NOT NULL DEFAULT gen_random_uuid(),
    aggregate_type VARCHAR(30) NOT NULL,
    aggregate_id UUID NOT NULL,
    aggregate_seq BIGINT NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    destination VARCHAR(20) NOT NULL,
    payload JSONB NOT NULL,
    status VARCHAR(12) NOT NULL DEFAULT 'PENDING',
    claim_token UUID,
    locked_until TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_error VARCHAR(500),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT pk_outbox_events PRIMARY KEY (id),
    CONSTRAINT uq_outbox_events_event_id UNIQUE (event_id),
    CONSTRAINT uq_outbox_aggregate_seq UNIQUE (aggregate_type, aggregate_id, aggregate_seq),
    CONSTRAINT ck_outbox_status CHECK (status IN ('PENDING','DISPATCHED','SKIPPED')),
    CONSTRAINT ck_outbox_completed CHECK ((status = 'PENDING') = (completed_at IS NULL)),
    CONSTRAINT ck_outbox_lease CHECK ((claim_token IS NULL) = (locked_until IS NULL) AND (status = 'PENDING' OR claim_token IS NULL)),
    CONSTRAINT ck_outbox_attempts CHECK (attempts >= 0),
    CONSTRAINT ck_outbox_seq CHECK (aggregate_seq >= 1)
);
COMMENT ON TABLE outbox_events IS 'Transactional outbox (BR-OBX-01): sự kiện/lệnh gửi Order, ghi cùng transaction với thay đổi nghiệp vụ; gửi tuần tự theo đơn hàng.';

CREATE UNIQUE INDEX uq_attempts_one_open ON payment_attempts (order_id) WHERE status IN ('PENDING','UNCERTAIN');
CREATE INDEX ix_attempts_order ON payment_attempts (order_id);
CREATE INDEX ix_attempts_pending_due ON payment_attempts (expires_at) WHERE status = 'PENDING';
CREATE INDEX ix_attempts_uncertain_due ON payment_attempts (next_query_at) WHERE status = 'UNCERTAIN';
CREATE INDEX ix_attempts_review ON payment_attempts (created_at) WHERE review_flag IS NOT NULL AND review_resolved_at IS NULL;
CREATE INDEX ix_attempts_vnp_txn ON payment_attempts (vnp_transaction_no) WHERE vnp_transaction_no IS NOT NULL;
CREATE INDEX ix_cod_status ON cod_records (status, collected_at);
CREATE INDEX ix_refunds_pending ON refunds (requested_at) WHERE status = 'REQUESTED';
CREATE TRIGGER trg_refund_completed_immutable BEFORE UPDATE OR DELETE ON refunds FOR EACH ROW EXECUTE FUNCTION refund_completed_immutable();
CREATE INDEX ix_paylogs_attempt ON payment_logs (attempt_id, id);
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON payment_logs FOR EACH ROW EXECUTE FUNCTION reject_modification();
CREATE INDEX ix_outbox_pending_aggregate ON outbox_events (aggregate_type, aggregate_id, aggregate_seq) WHERE status = 'PENDING';
CREATE INDEX ix_outbox_pending_due ON outbox_events (next_attempt_at) WHERE status = 'PENDING';
