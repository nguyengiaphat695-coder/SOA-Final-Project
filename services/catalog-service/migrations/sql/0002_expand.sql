-- 0002_expand for catalog_db: GENERATED from infra/db/target/catalog_db.sql and the baseline schema (P6-00).

CREATE FUNCTION reject_modification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
END $$;

CREATE FUNCTION reservation_no_reopen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status <> 'HELD' AND NEW.status IS DISTINCT FROM OLD.status THEN
    RAISE EXCEPTION 'reservation % is closed', OLD.order_id USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END $$;

CREATE TABLE authors (
    id UUID DEFAULT gen_random_uuid(),
    display_name VARCHAR(150) NOT NULL,
    search_name VARCHAR(150) NOT NULL,
    disambiguation VARCHAR(150),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_authors PRIMARY KEY (id)
);
COMMENT ON TABLE authors IS 'Tác giả và người dịch (một người có thể đóng cả hai vai trò ở các sách khác nhau). Không duy nhất theo tên: hai người trùng tên là hai bản ghi.';

CREATE TABLE book_authors (
    book_id UUID,
    role VARCHAR(12),
    position SMALLINT,
    author_id UUID NOT NULL,
    CONSTRAINT pk_book_authors PRIMARY KEY (book_id, role, position),
    CONSTRAINT fk_book_authors_book_id FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE CASCADE,
    CONSTRAINT fk_book_authors_author_id FOREIGN KEY (author_id) REFERENCES authors (id) ON DELETE RESTRICT,
    CONSTRAINT uq_book_authors_person UNIQUE (book_id, author_id, role),
    CONSTRAINT ck_book_authors_role CHECK (role IN ('AUTHOR','TRANSLATOR')),
    CONSTRAINT ck_book_authors_position CHECK (position BETWEEN 1 AND 10 AND (role = 'AUTHOR' OR position <= 5))
);
COMMENT ON TABLE book_authors IS 'Sách–Tác giả (nhiều-nhiều), có vai trò và thứ tự hiển thị (O-11).';

CREATE TABLE reviews (
    id UUID DEFAULT gen_random_uuid(),
    book_id UUID NOT NULL,
    user_id UUID NOT NULL,
    order_id UUID NOT NULL,
    reviewer_display_name VARCHAR(60) NOT NULL,
    rating SMALLINT NOT NULL,
    comment VARCHAR(1000),
    status VARCHAR(10) NOT NULL DEFAULT 'VISIBLE',
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_reviews PRIMARY KEY (id),
    CONSTRAINT fk_reviews_book_id FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT,
    CONSTRAINT ck_reviews_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT ck_reviews_status CHECK (status IN ('VISIBLE','HIDDEN','DELETED')),
    CONSTRAINT ck_reviews_deleted CHECK ((status = 'DELETED') = (deleted_at IS NOT NULL))
);
COMMENT ON TABLE reviews IS 'Đánh giá của khách đã nhận sách (Verified Purchase).';

CREATE TABLE review_moderations (
    id UUID DEFAULT gen_random_uuid(),
    review_id UUID NOT NULL,
    action VARCHAR(8) NOT NULL,
    reason VARCHAR(255),
    admin_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_review_moderations PRIMARY KEY (id),
    CONSTRAINT fk_review_moderations_review_id FOREIGN KEY (review_id) REFERENCES reviews (id) ON DELETE RESTRICT,
    CONSTRAINT ck_moderations_action CHECK (action IN ('HIDE','UNHIDE')),
    CONSTRAINT ck_moderations_reason CHECK (action <> 'HIDE' OR reason IS NOT NULL)
);
COMMENT ON TABLE review_moderations IS 'Lịch sử ẩn/hiện đánh giá của Admin (chỉ thêm).';

CREATE TABLE stock_reservations (
    order_id UUID,
    status VARCHAR(10) NOT NULL,
    request_hash CHAR(64),
    is_tombstone BOOLEAN NOT NULL DEFAULT false,
    release_reason VARCHAR(30),
    held_at TIMESTAMPTZ,
    released_at TIMESTAMPTZ,
    consumed_at TIMESTAMPTZ,
    delivered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_stock_reservations PRIMARY KEY (order_id),
    CONSTRAINT ck_resv_status CHECK (status IN ('HELD','RELEASED','CONSUMED')),
    CONSTRAINT ck_resv_times CHECK ((status = 'HELD' AND held_at IS NOT NULL AND released_at IS NULL AND consumed_at IS NULL) OR (status = 'RELEASED' AND released_at IS NOT NULL AND consumed_at IS NULL) OR (status = 'CONSUMED' AND held_at IS NOT NULL AND consumed_at IS NOT NULL AND released_at IS NULL)),
    CONSTRAINT ck_resv_tombstone CHECK (NOT is_tombstone OR (status = 'RELEASED' AND request_hash IS NULL AND held_at IS NULL)),
    CONSTRAINT ck_resv_hash CHECK (is_tombstone OR request_hash IS NOT NULL),
    CONSTRAINT ck_resv_delivered CHECK (delivered_at IS NULL OR status = 'CONSUMED')
);
COMMENT ON TABLE stock_reservations IS 'Đầu phiếu giữ kho theo mã đơn (BR-INV-07/08). Phiếu RELEASED không dòng là dấu đã hủy.';

CREATE TABLE stock_reservation_items (
    order_id UUID,
    book_id UUID,
    quantity INTEGER NOT NULL,
    unit_price BIGINT NOT NULL,
    return_restock_qty INTEGER,
    return_write_off_qty INTEGER,
    CONSTRAINT pk_stock_reservation_items PRIMARY KEY (order_id, book_id),
    CONSTRAINT fk_stock_reservation_items_order_id FOREIGN KEY (order_id) REFERENCES stock_reservations (order_id) ON DELETE RESTRICT,
    CONSTRAINT fk_stock_reservation_items_book_id FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT,
    CONSTRAINT ck_resv_items_qty CHECK (quantity BETWEEN 1 AND 99),
    CONSTRAINT ck_resv_items_price CHECK (unit_price > 0),
    CONSTRAINT ck_resv_items_return CHECK ((return_restock_qty IS NULL) = (return_write_off_qty IS NULL) AND (return_restock_qty IS NULL OR (return_restock_qty >= 0 AND return_write_off_qty >= 0 AND return_restock_qty + return_write_off_qty = quantity)))
);
COMMENT ON TABLE stock_reservation_items IS 'Dòng phiếu giữ kho: sách, số lượng, đơn giá tại thời điểm giữ.';

CREATE INDEX ix_authors_search_name ON authors (search_name);
CREATE UNIQUE INDEX uq_reviews_one_active ON reviews (user_id, book_id) WHERE status IN ('VISIBLE','HIDDEN');
CREATE INDEX ix_reviews_book_visible ON reviews (book_id, created_at DESC) WHERE status = 'VISIBLE';
CREATE INDEX ix_reviews_admin ON reviews (status, created_at DESC);
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON review_moderations FOR EACH ROW EXECUTE FUNCTION reject_modification();
CREATE INDEX ix_resv_delivered ON stock_reservations (delivered_at) WHERE delivered_at IS NOT NULL;
CREATE TRIGGER trg_reservation_no_reopen BEFORE UPDATE ON stock_reservations FOR EACH ROW EXECUTE FUNCTION reservation_no_reopen();

ALTER TABLE categories ADD COLUMN updated_at TIMESTAMPTZ;
ALTER TABLE publishers ADD COLUMN updated_at TIMESTAMPTZ;
ALTER TABLE books ADD COLUMN isbn13 CHAR(13);
ALTER TABLE books ADD COLUMN low_stock_threshold INTEGER;
ALTER TABLE books ADD COLUMN search_text TEXT;
ALTER TABLE books ADD COLUMN rating_count INTEGER;
ALTER TABLE books ADD COLUMN rating_sum INTEGER;
ALTER TABLE inventory_logs ADD COLUMN movement_type VARCHAR(20);
ALTER TABLE inventory_logs ADD COLUMN quantity INTEGER;
ALTER TABLE inventory_logs ADD COLUMN available_change INTEGER;
ALTER TABLE inventory_logs ADD COLUMN available_before INTEGER;
ALTER TABLE inventory_logs ADD COLUMN available_after INTEGER;
ALTER TABLE inventory_logs ADD COLUMN reason_code VARCHAR(20);
ALTER TABLE inventory_logs ADD COLUMN document_no VARCHAR(50);
ALTER TABLE inventory_logs ADD COLUMN order_id UUID;
ALTER TABLE inventory_logs ADD COLUMN note VARCHAR(255);
ALTER TABLE inventory_logs ADD COLUMN actor_type VARCHAR(10);
ALTER TABLE inventory_logs ADD COLUMN actor_id UUID;
