-- 0002_expand for shipping_db: GENERATED from infra/db/target/shipping_db.sql and the baseline schema (P6-00).


ALTER TABLE shipments ADD COLUMN failed_attempt_count SMALLINT;
ALTER TABLE shipments ADD COLUMN last_failure_reason VARCHAR(20);
ALTER TABLE shipments ADD COLUMN picked_up_at TIMESTAMPTZ;
ALTER TABLE shipments ADD COLUMN returned_at TIMESTAMPTZ;
ALTER TABLE shipments ADD COLUMN cancelled_at TIMESTAMPTZ;
ALTER TABLE shipments ADD COLUMN is_tombstone BOOLEAN;
ALTER TABLE tracking_events ADD COLUMN delivery_attempt_no SMALLINT;
ALTER TABLE tracking_events ADD COLUMN failure_reason VARCHAR(20);
ALTER TABLE tracking_events ADD COLUMN public_description VARCHAR(255);
ALTER TABLE tracking_events ADD COLUMN actor_type VARCHAR(10);
ALTER TABLE tracking_events ADD COLUMN actor_id UUID;
