-- Reverse of 0003_contract (back to the 0002_expand shape). Refused as soon as data of the target model exists
-- (orders created by the Saga, vouchers, redemptions, refund requests, outbox events): restore the backup instead.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM orders WHERE district IS NULL OR status IN ('CREATING','FAILED','RETURNING','RETURNED') OR total_amount IS NULL)
     OR EXISTS (SELECT 1 FROM order_items WHERE book_title_snapshot IS NULL)
     OR EXISTS (SELECT 1 FROM voucher_redemptions) OR EXISTS (SELECT 1 FROM order_refund_requests) OR EXISTS (SELECT 1 FROM outbox_events)
     OR EXISTS (SELECT 1 FROM carts WHERE checkout_order_id IS NOT NULL) THEN
    RAISE EXCEPTION 'order_db 0003 downgrade refused: data created after the contract exists (restore the backup instead)';
  END IF;
END $$;

-- idempotency_keys
ALTER TABLE idempotency_keys DROP CONSTRAINT ck_idem_completed, DROP CONSTRAINT ck_idem_status, DROP CONSTRAINT fk_idempotency_keys_order_id,
    DROP CONSTRAINT uq_idempotency_keys_order_id;
ALTER TABLE idempotency_keys RENAME CONSTRAINT uq_idem_user_key TO uq_idempotency_user_key;
ALTER TABLE idempotency_keys RENAME CONSTRAINT pk_idempotency_keys TO idempotency_keys_pkey;
ALTER TABLE idempotency_keys
    ALTER COLUMN id DROP DEFAULT, ALTER COLUMN request_hash TYPE VARCHAR(64), ALTER COLUMN status TYPE VARCHAR(20),
    ALTER COLUMN status DROP DEFAULT, ALTER COLUMN created_at DROP DEFAULT, ALTER COLUMN updated_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP NOT NULL, ALTER COLUMN expires_at DROP DEFAULT;
ALTER TABLE idempotency_keys ADD CONSTRAINT ck_idempotency_status CHECK (((status)::text = ANY ((ARRAY['IN_PROGRESS'::character varying, 'COMPLETED'::character varying, 'FAILED'::character varying])::text[])));
CREATE INDEX ix_idempotency_keys_user_id ON idempotency_keys USING btree (user_id);
COMMENT ON TABLE idempotency_keys IS NULL;

-- cart_items / carts
ALTER TABLE cart_items DROP CONSTRAINT ck_cart_items_qty, DROP CONSTRAINT fk_cart_items_cart_id;
ALTER TABLE cart_items RENAME CONSTRAINT pk_cart_items TO cart_items_pkey;
ALTER TABLE cart_items ALTER COLUMN id DROP DEFAULT, ALTER COLUMN created_at DROP DEFAULT, ALTER COLUMN updated_at DROP DEFAULT;
ALTER TABLE cart_items ADD CONSTRAINT cart_items_cart_id_fkey FOREIGN KEY (cart_id) REFERENCES carts (id) ON DELETE CASCADE;
ALTER TABLE cart_items ADD CONSTRAINT ck_cart_items_quantity CHECK ((quantity > 0));
CREATE INDEX ix_cart_items_cart_id ON cart_items USING btree (cart_id);
COMMENT ON TABLE cart_items IS NULL;
ALTER TABLE carts DROP CONSTRAINT ck_carts_lock, DROP CONSTRAINT fk_carts_checkout_order_id, DROP CONSTRAINT uq_carts_checkout_order_id,
    DROP CONSTRAINT uq_carts_user_id;
ALTER TABLE carts RENAME CONSTRAINT pk_carts TO carts_pkey;
ALTER TABLE carts ALTER COLUMN id DROP DEFAULT, ALTER COLUMN created_at DROP DEFAULT, ALTER COLUMN updated_at DROP DEFAULT;
CREATE UNIQUE INDEX ix_carts_user_id ON carts USING btree (user_id);
COMMENT ON TABLE carts IS NULL;

-- order_items
ALTER TABLE order_items DROP CONSTRAINT ck_order_items_return, DROP CONSTRAINT ck_order_items_price, DROP CONSTRAINT ck_order_items_qty,
    DROP CONSTRAINT uq_order_items_order_book, DROP CONSTRAINT fk_order_items_order_id;
ALTER TABLE order_items RENAME CONSTRAINT pk_order_items TO order_items_pkey;
ALTER TABLE order_items
    ALTER COLUMN id DROP DEFAULT, ALTER COLUMN title_snapshot DROP NOT NULL, ALTER COLUMN isbn_snapshot DROP NOT NULL,
    ALTER COLUMN unit_price TYPE INTEGER, ALTER COLUMN line_total TYPE INTEGER,
    ALTER COLUMN book_title_snapshot SET NOT NULL, ALTER COLUMN book_isbn_snapshot SET NOT NULL;
ALTER TABLE order_items ADD CONSTRAINT order_items_order_id_fkey FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE;
ALTER TABLE order_items ADD CONSTRAINT ck_order_items_quantity CHECK ((quantity > 0));
CREATE INDEX ix_order_items_order_id ON order_items USING btree (order_id);
COMMENT ON COLUMN order_items.book_title_snapshot IS NULL;
COMMENT ON COLUMN order_items.book_isbn_snapshot IS NULL;
COMMENT ON COLUMN order_items.book_cover_snapshot IS NULL;
COMMENT ON TABLE order_items IS NULL;

-- orders
DROP INDEX ix_orders_status;
DROP INDEX ix_orders_creating;
DROP INDEX ix_orders_expiry;
DROP INDEX ix_orders_user;
ALTER TABLE orders DROP CONSTRAINT ck_orders_delivered, DROP CONSTRAINT ck_orders_cancel, DROP CONSTRAINT ck_orders_counted,
    DROP CONSTRAINT ck_orders_deadline, DROP CONSTRAINT ck_orders_vnpay_min, DROP CONSTRAINT ck_orders_total,
    DROP CONSTRAINT ck_orders_amounts_present, DROP CONSTRAINT ck_orders_payment_status, DROP CONSTRAINT ck_orders_method,
    DROP CONSTRAINT ck_orders_status, DROP CONSTRAINT uq_orders_counted_attempt_id, DROP CONSTRAINT uq_orders_order_code;
ALTER TABLE orders RENAME CONSTRAINT pk_orders TO orders_pkey;
UPDATE orders SET payment_status = 'CANCELLED' WHERE payment_status = 'VOID';
ALTER TABLE orders
    ALTER COLUMN id DROP DEFAULT, ALTER COLUMN customer_email DROP NOT NULL, ALTER COLUMN status TYPE VARCHAR(30),
    ALTER COLUMN status DROP DEFAULT, ALTER COLUMN payment_method TYPE VARCHAR(20), ALTER COLUMN payment_status TYPE VARCHAR(20),
    ALTER COLUMN payment_status DROP DEFAULT, ALTER COLUMN subtotal TYPE INTEGER, ALTER COLUMN subtotal SET NOT NULL,
    ALTER COLUMN discount_amount DROP DEFAULT, ALTER COLUMN discount_amount DROP NOT NULL, ALTER COLUMN shipping_fee TYPE INTEGER,
    ALTER COLUMN shipping_fee SET NOT NULL, ALTER COLUMN total_amount TYPE INTEGER, ALTER COLUMN total_amount SET NOT NULL,
    ALTER COLUMN created_at DROP DEFAULT, ALTER COLUMN updated_at DROP DEFAULT, ALTER COLUMN district SET NOT NULL,
    ALTER COLUMN inventory_released DROP DEFAULT;
ALTER TABLE orders ADD CONSTRAINT ck_orders_payment_method CHECK (((payment_method)::text = ANY ((ARRAY['VNPAY'::character varying, 'COD'::character varying])::text[])));
ALTER TABLE orders ADD CONSTRAINT ck_orders_payment_status CHECK (((payment_status)::text = ANY ((ARRAY['UNPAID'::character varying, 'PAID'::character varying, 'FAILED'::character varying, 'CANCELLED'::character varying])::text[])));
ALTER TABLE orders ADD CONSTRAINT ck_orders_status CHECK (((status)::text = ANY ((ARRAY['PENDING_PAYMENT'::character varying, 'CONFIRMED'::character varying, 'PROCESSING'::character varying, 'SHIPPING'::character varying, 'DELIVERED'::character varying, 'CANCELLED'::character varying])::text[])));
CREATE UNIQUE INDEX ix_orders_order_code ON orders USING btree (order_code);
CREATE INDEX ix_orders_user_id ON orders USING btree (user_id);
COMMENT ON COLUMN orders.district IS NULL;
COMMENT ON COLUMN orders.cancel_reason IS NULL;
COMMENT ON COLUMN orders.inventory_released IS NULL;
COMMENT ON TABLE orders IS NULL;
-- backfilled facts of the expand columns are kept (they are copies or evidence); migration history rows are append-only
-- and stay in order_status_history (the table belongs to 0002_expand).
