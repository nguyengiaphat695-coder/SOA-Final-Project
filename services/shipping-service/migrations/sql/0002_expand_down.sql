-- downgrade of 0002_expand for shipping_db

ALTER TABLE tracking_events DROP COLUMN actor_id;
ALTER TABLE tracking_events DROP COLUMN actor_type;
ALTER TABLE tracking_events DROP COLUMN public_description;
ALTER TABLE tracking_events DROP COLUMN failure_reason;
ALTER TABLE tracking_events DROP COLUMN delivery_attempt_no;
ALTER TABLE shipments DROP COLUMN is_tombstone;
ALTER TABLE shipments DROP COLUMN cancelled_at;
ALTER TABLE shipments DROP COLUMN returned_at;
ALTER TABLE shipments DROP COLUMN picked_up_at;
ALTER TABLE shipments DROP COLUMN last_failure_reason;
ALTER TABLE shipments DROP COLUMN failed_attempt_count;
