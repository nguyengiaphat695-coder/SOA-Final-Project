-- 0003_contract for order_db (P6-04, N-09, ERD 10.2 / 10.4). ONE transaction (Alembic transaction_per_migration).
-- Rules: preserve order ids, codes, amounts and snapshots; never infer a payment result without evidence; never touch
-- stock; data owned by other databases (customer e-mail, delivery time, VNPay evidence) is only taken from read-only
-- exports by a separate reviewed step — this revision STOPS if it is missing.

-- ---------------------------------------------------------------- pre-checks (stop, never "fix" silently)
DO $$
DECLARE
  n_email int; n_delivered int; n_vnpay int; n_cod int; n_amount int; n_items int; n_dup int; n_cart int; n_idem int;
BEGIN
  SELECT count(*) INTO n_email FROM orders WHERE customer_email IS NULL OR customer_email = '';
  SELECT count(*) INTO n_delivered FROM orders WHERE status = 'DELIVERED' AND delivered_at IS NULL;
  -- VNPay: only an unpaid order still waiting for payment can be contracted from order_db alone; every other VNPay
  -- state needs the payment evidence of payment_db (reconciled in P6-05), e.g. PAID with Return URL only -> UNCERTAIN.
  SELECT count(*) INTO n_vnpay FROM orders WHERE payment_method = 'VNPAY' AND NOT (status = 'PENDING_PAYMENT' AND payment_status = 'UNPAID');
  -- COD: payment_status must agree with the order state (collected only on delivery, BR-COD-02; REPRO-05 = PAID before delivery)
  SELECT count(*) INTO n_cod FROM orders WHERE payment_method = 'COD' AND NOT (
         (status = 'DELIVERED' AND payment_status = 'PAID')
      OR (status = 'CANCELLED' AND payment_status IN ('UNPAID', 'CANCELLED'))
      OR (status IN ('CONFIRMED', 'PROCESSING', 'SHIPPING') AND payment_status = 'UNPAID'));
  SELECT count(*) INTO n_amount FROM orders WHERE total_amount <> subtotal + shipping_fee OR total_amount <= 0 OR subtotal <= 0 OR shipping_fee < 0;
  SELECT count(*) INTO n_items FROM order_items WHERE line_total <> unit_price * quantity OR quantity NOT BETWEEN 1 AND 99 OR unit_price <= 0;
  SELECT count(*) INTO n_dup FROM (SELECT 1 FROM order_items GROUP BY order_id, book_id HAVING count(*) > 1) d;
  SELECT count(*) INTO n_cart FROM cart_items WHERE quantity NOT BETWEEN 1 AND 99;
  SELECT count(*) INTO n_idem FROM idempotency_keys WHERE status = 'COMPLETED' AND (order_id IS NULL OR response_status IS NULL);
  SELECT n_idem + count(*) INTO n_idem FROM idempotency_keys k WHERE k.order_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.id = k.order_id);
  IF n_email + n_delivered + n_vnpay + n_cod + n_amount + n_items + n_dup + n_cart + n_idem > 0 THEN
    RAISE EXCEPTION 'order_db contract stopped (no change made): % orders without customer e-mail (needs auth export), % DELIVERED orders without delivery time (needs shipping export), % VNPay orders needing payment reconciliation (P6-05), % COD orders whose payment status contradicts the order state, % orders with inconsistent amounts, % invalid order lines, % duplicate order lines, % cart lines outside 1..99, % completed idempotency keys without result. Resolve with the reviewed reconciliation list, never automatically.',
      n_email, n_delivered, n_vnpay, n_cod, n_amount, n_items, n_dup, n_cart, n_idem;
  END IF;
END $$;

-- ---------------------------------------------------------------- backfill (evidence available inside order_db only)
UPDATE orders SET discount_amount = 0 WHERE discount_amount IS NULL;
UPDATE orders SET legacy_district = district WHERE legacy_district IS NULL AND district IS NOT NULL;
UPDATE orders SET cancel_reason_code = 'LEGACY_UNKNOWN', cancel_note = left(cancel_reason, 500)
 WHERE status = 'CANCELLED' AND cancel_reason_code IS NULL;                -- actor unknown: never guess ADMIN/CUSTOMER
UPDATE orders SET payment_deadline_at = created_at + interval '30 minutes'
 WHERE payment_method = 'VNPAY' AND status = 'PENDING_PAYMENT' AND payment_deadline_at IS NULL;   -- ERD 10.4
UPDATE order_items SET title_snapshot = book_title_snapshot, isbn_snapshot = book_isbn_snapshot, cover_url_snapshot = book_cover_snapshot
 WHERE title_snapshot IS NULL;
UPDATE idempotency_keys SET updated_at = created_at WHERE updated_at IS NULL;
-- One history row per migrated order; history before the conversion is not reconstructed (ERD 10.4). This row is also
-- how Order recognises a baseline order (its stock reservation key is uuid5(order_code), bookstore_shared.contracts).
INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, reason, created_at)
SELECT id, NULL, status, 'SYSTEM', 'MIGRATION: trạng thái tại thời điểm chuyển đổi P6-04; lịch sử trước đó không tái tạo', now()
  FROM orders o WHERE NOT EXISTS (SELECT 1 FROM order_status_history h WHERE h.order_id = o.id);

-- ---------------------------------------------------------------- contract: orders
ALTER TABLE orders DROP CONSTRAINT ck_orders_payment_method;
ALTER TABLE orders DROP CONSTRAINT ck_orders_payment_status;
ALTER TABLE orders DROP CONSTRAINT ck_orders_status;
-- after the baseline CHECK is gone (it does not know VOID): a cancelled COD order collected nothing
UPDATE orders SET payment_status = 'VOID' WHERE payment_method = 'COD' AND status = 'CANCELLED';
DROP INDEX ix_orders_order_code;
DROP INDEX ix_orders_user_id;
ALTER TABLE orders
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN customer_email SET NOT NULL,
    ALTER COLUMN status TYPE VARCHAR(20),
    ALTER COLUMN status SET DEFAULT 'CREATING',
    ALTER COLUMN payment_method TYPE VARCHAR(10),
    ALTER COLUMN payment_status TYPE VARCHAR(16),
    ALTER COLUMN payment_status SET DEFAULT 'UNPAID',
    ALTER COLUMN subtotal TYPE BIGINT,
    ALTER COLUMN subtotal DROP NOT NULL,
    ALTER COLUMN discount_amount SET DEFAULT 0,
    ALTER COLUMN discount_amount SET NOT NULL,
    ALTER COLUMN shipping_fee TYPE BIGINT,
    ALTER COLUMN shipping_fee DROP NOT NULL,
    ALTER COLUMN total_amount TYPE BIGINT,
    ALTER COLUMN total_amount DROP NOT NULL,
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN district DROP NOT NULL,
    ALTER COLUMN inventory_released SET DEFAULT false;
COMMENT ON COLUMN orders.district IS 'DEPRECATED (P6-04): quận/huyện của địa chỉ 3 cấp cũ; dùng legacy_district.';
COMMENT ON COLUMN orders.cancel_reason IS 'DEPRECATED (P6-04): lý do hủy dạng tự do của baseline; dùng cancel_reason_code + cancel_note.';
COMMENT ON COLUMN orders.inventory_released IS 'DEPRECATED (P6-04): cờ của baseline; trạng thái giữ kho thuộc Catalog.';
ALTER TABLE orders RENAME CONSTRAINT orders_pkey TO pk_orders;
ALTER TABLE orders ADD CONSTRAINT uq_orders_order_code UNIQUE (order_code);
ALTER TABLE orders ADD CONSTRAINT uq_orders_counted_attempt_id UNIQUE (counted_attempt_id);
ALTER TABLE orders ADD CONSTRAINT ck_orders_status CHECK (status IN ('CREATING','FAILED','PENDING_PAYMENT','CONFIRMED','PROCESSING','SHIPPING','DELIVERED','RETURNING','RETURNED','CANCELLED')) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_status;
ALTER TABLE orders ADD CONSTRAINT ck_orders_method CHECK (payment_method IN ('COD','VNPAY')) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_method;
ALTER TABLE orders ADD CONSTRAINT ck_orders_payment_status CHECK (payment_status IN ('UNPAID','PAID','REFUND_PENDING','REFUNDED','VOID')) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_payment_status;
ALTER TABLE orders ADD CONSTRAINT ck_orders_amounts_present CHECK ((subtotal IS NULL) = (total_amount IS NULL) AND (shipping_fee IS NULL) = (total_amount IS NULL) AND (status IN ('CREATING','FAILED') OR total_amount IS NOT NULL)) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_amounts_present;
ALTER TABLE orders ADD CONSTRAINT ck_orders_total CHECK (total_amount IS NULL OR (subtotal IS NOT NULL AND shipping_fee IS NOT NULL AND discount_amount >= 0 AND discount_amount < subtotal AND shipping_fee >= 0 AND total_amount = subtotal - discount_amount + shipping_fee AND total_amount > 0)) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_total;
ALTER TABLE orders ADD CONSTRAINT ck_orders_vnpay_min CHECK (payment_method <> 'VNPAY' OR total_amount IS NULL OR total_amount >= 5000) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_vnpay_min;
ALTER TABLE orders ADD CONSTRAINT ck_orders_deadline CHECK (payment_method <> 'VNPAY' OR status IN ('CREATING','FAILED') OR payment_deadline_at IS NOT NULL) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_deadline;
ALTER TABLE orders ADD CONSTRAINT ck_orders_counted CHECK ((counted_attempt_id IS NULL) = (counted_attempt_amount IS NULL) AND (counted_attempt_id IS NULL OR (payment_method = 'VNPAY' AND total_amount IS NOT NULL AND counted_attempt_amount = total_amount))) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_counted;
ALTER TABLE orders ADD CONSTRAINT ck_orders_cancel CHECK ((status <> 'CANCELLED' OR cancel_reason_code IS NOT NULL) AND (cancel_reason_code IS NULL OR cancel_reason_code IN ('CUSTOMER_REQUEST','ADMIN_REQUEST','PAYMENT_EXPIRED','PAYMENT_UNCONFIRMED','LEGACY_UNKNOWN'))) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_cancel;
ALTER TABLE orders ADD CONSTRAINT ck_orders_delivered CHECK ((status = 'DELIVERED') = (delivered_at IS NOT NULL)) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_delivered;
CREATE INDEX ix_orders_user ON orders (user_id, created_at DESC) WHERE status <> 'FAILED';
CREATE INDEX ix_orders_expiry ON orders (payment_deadline_at) WHERE status = 'PENDING_PAYMENT';
CREATE INDEX ix_orders_creating ON orders (created_at) WHERE status = 'CREATING';
CREATE INDEX ix_orders_status ON orders (status, created_at);
COMMENT ON TABLE orders IS 'Đơn hàng và ảnh chụp tại thời điểm đặt.';

-- ---------------------------------------------------------------- contract: order_items
ALTER TABLE order_items DROP CONSTRAINT ck_order_items_quantity;
ALTER TABLE order_items DROP CONSTRAINT order_items_order_id_fkey;
DROP INDEX ix_order_items_order_id;
ALTER TABLE order_items
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN title_snapshot SET NOT NULL,
    ALTER COLUMN isbn_snapshot SET NOT NULL,
    ALTER COLUMN unit_price TYPE BIGINT,
    ALTER COLUMN line_total TYPE BIGINT,
    ALTER COLUMN book_title_snapshot DROP NOT NULL,
    ALTER COLUMN book_isbn_snapshot DROP NOT NULL;
COMMENT ON COLUMN order_items.book_title_snapshot IS 'DEPRECATED (P6-04): đã chép sang title_snapshot.';
COMMENT ON COLUMN order_items.book_isbn_snapshot IS 'DEPRECATED (P6-04): đã chép sang isbn_snapshot.';
COMMENT ON COLUMN order_items.book_cover_snapshot IS 'DEPRECATED (P6-04): đã chép sang cover_url_snapshot.';
ALTER TABLE order_items RENAME CONSTRAINT order_items_pkey TO pk_order_items;
ALTER TABLE order_items ADD CONSTRAINT fk_order_items_order_id FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT;
ALTER TABLE order_items ADD CONSTRAINT uq_order_items_order_book UNIQUE (order_id, book_id);
ALTER TABLE order_items ADD CONSTRAINT ck_order_items_qty CHECK (quantity BETWEEN 1 AND 99) NOT VALID;
ALTER TABLE order_items VALIDATE CONSTRAINT ck_order_items_qty;
ALTER TABLE order_items ADD CONSTRAINT ck_order_items_price CHECK (unit_price > 0 AND line_total = unit_price * quantity) NOT VALID;
ALTER TABLE order_items VALIDATE CONSTRAINT ck_order_items_price;
ALTER TABLE order_items ADD CONSTRAINT ck_order_items_return CHECK ((return_restock_qty IS NULL) = (return_write_off_qty IS NULL) AND (return_restock_qty IS NULL OR (return_restock_qty >= 0 AND return_write_off_qty >= 0 AND return_restock_qty + return_write_off_qty = quantity)));
COMMENT ON TABLE order_items IS 'Dòng đơn: ảnh chụp sách và giá lúc đặt; kết quả kiểm hàng hoàn.';

-- ---------------------------------------------------------------- contract: carts / cart_items
DROP INDEX ix_carts_user_id;
ALTER TABLE carts
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now();
ALTER TABLE carts RENAME CONSTRAINT carts_pkey TO pk_carts;
ALTER TABLE carts ADD CONSTRAINT uq_carts_user_id UNIQUE (user_id);
ALTER TABLE carts ADD CONSTRAINT uq_carts_checkout_order_id UNIQUE (checkout_order_id);
ALTER TABLE carts ADD CONSTRAINT fk_carts_checkout_order_id FOREIGN KEY (checkout_order_id) REFERENCES orders (id) ON DELETE RESTRICT;
ALTER TABLE carts ADD CONSTRAINT ck_carts_lock CHECK ((checkout_order_id IS NULL) = (checkout_locked_at IS NULL));
COMMENT ON TABLE carts IS 'Giỏ hàng; mỗi khách một giỏ, lưu bền, không giữ kho.';
ALTER TABLE cart_items DROP CONSTRAINT ck_cart_items_quantity;
ALTER TABLE cart_items DROP CONSTRAINT cart_items_cart_id_fkey;
DROP INDEX ix_cart_items_cart_id;
ALTER TABLE cart_items
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now();
ALTER TABLE cart_items RENAME CONSTRAINT cart_items_pkey TO pk_cart_items;
ALTER TABLE cart_items ADD CONSTRAINT fk_cart_items_cart_id FOREIGN KEY (cart_id) REFERENCES carts (id) ON DELETE CASCADE;
ALTER TABLE cart_items ADD CONSTRAINT ck_cart_items_qty CHECK (quantity BETWEEN 1 AND 99) NOT VALID;
ALTER TABLE cart_items VALIDATE CONSTRAINT ck_cart_items_qty;
COMMENT ON TABLE cart_items IS 'Dòng giỏ hàng.';

-- ---------------------------------------------------------------- contract: idempotency_keys
ALTER TABLE idempotency_keys DROP CONSTRAINT ck_idempotency_status;
DROP INDEX ix_idempotency_keys_user_id;
ALTER TABLE idempotency_keys
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN request_hash TYPE CHAR(64),
    ALTER COLUMN status TYPE VARCHAR(12),
    ALTER COLUMN status SET DEFAULT 'IN_PROGRESS',
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET NOT NULL,
    ALTER COLUMN expires_at SET DEFAULT now() + interval '24 hours';
ALTER TABLE idempotency_keys RENAME CONSTRAINT idempotency_keys_pkey TO pk_idempotency_keys;
ALTER TABLE idempotency_keys RENAME CONSTRAINT uq_idempotency_user_key TO uq_idem_user_key;
ALTER TABLE idempotency_keys ADD CONSTRAINT uq_idempotency_keys_order_id UNIQUE (order_id);
ALTER TABLE idempotency_keys ADD CONSTRAINT fk_idempotency_keys_order_id FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT NOT VALID;
ALTER TABLE idempotency_keys VALIDATE CONSTRAINT fk_idempotency_keys_order_id;
ALTER TABLE idempotency_keys ADD CONSTRAINT ck_idem_status CHECK (status IN ('IN_PROGRESS','COMPLETED','FAILED'));
ALTER TABLE idempotency_keys ADD CONSTRAINT ck_idem_completed CHECK (status <> 'COMPLETED' OR (order_id IS NOT NULL AND response_status IS NOT NULL));
COMMENT ON TABLE idempotency_keys IS 'Khóa idempotency của yêu cầu đặt hàng (BR-CHK-04), lưu 24 giờ.';
