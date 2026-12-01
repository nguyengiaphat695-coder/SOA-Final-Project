-- downgrade of 0002_expand for payment_db

ALTER TABLE payment_logs DROP COLUMN note;
ALTER TABLE payment_logs DROP COLUMN actor_id;
ALTER TABLE payment_logs DROP COLUMN result_status;
ALTER TABLE payment_logs DROP COLUMN response_code;
ALTER TABLE payment_logs DROP COLUMN signature_valid;
ALTER TABLE payment_logs DROP COLUMN refund_id;
ALTER TABLE payment_logs DROP COLUMN cod_record_id;
ALTER TABLE payment_logs DROP COLUMN attempt_id;
DROP TABLE outbox_events;
DROP TABLE refunds;
DROP TABLE cod_records;
DROP TABLE payment_attempts;
DROP FUNCTION refund_completed_immutable();
