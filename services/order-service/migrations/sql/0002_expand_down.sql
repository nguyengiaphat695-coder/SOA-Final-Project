-- downgrade of 0002_expand for order_db

ALTER TABLE carts DROP COLUMN checkout_locked_at;
ALTER TABLE carts DROP COLUMN checkout_order_id;
ALTER TABLE idempotency_keys DROP COLUMN updated_at;
ALTER TABLE order_items DROP COLUMN return_write_off_qty;
ALTER TABLE order_items DROP COLUMN return_restock_qty;
ALTER TABLE order_items DROP COLUMN cover_url_snapshot;
ALTER TABLE order_items DROP COLUMN authors_snapshot;
ALTER TABLE order_items DROP COLUMN isbn_snapshot;
ALTER TABLE order_items DROP COLUMN title_snapshot;
ALTER TABLE orders DROP COLUMN delivered_at;
ALTER TABLE orders DROP COLUMN cancel_note;
ALTER TABLE orders DROP COLUMN cancel_reason_code;
ALTER TABLE orders DROP COLUMN counted_attempt_amount;
ALTER TABLE orders DROP COLUMN counted_attempt_id;
ALTER TABLE orders DROP COLUMN payment_deadline_at;
ALTER TABLE orders DROP COLUMN legacy_district;
ALTER TABLE orders DROP COLUMN discount_amount;
ALTER TABLE orders DROP COLUMN customer_email;
DROP TABLE outbox_events;
DROP TABLE order_refund_requests;
DROP TABLE voucher_redemptions;
DROP TABLE vouchers;
DROP TABLE order_status_history;
DROP FUNCTION reject_modification();
