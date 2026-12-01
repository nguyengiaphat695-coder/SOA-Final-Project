-- BookStore3P target schema: catalog_db (PostgreSQL 16)
-- GENERATED from the ERD model behind docs/ERD_SPECIFICATION.md (P6-00). Do not edit by hand.
-- Verification only in P6-00: applied to EMPTY databases; legacy data is migrated by staged revisions (IMPLEMENTATION_PLAN.md).

CREATE FUNCTION is_valid_isbn13(s text) RETURNS boolean
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
  SELECT CASE WHEN s ~ '^97[89][0-9]{10}$' THEN
    (SELECT sum(substr(s, i, 1)::int * CASE WHEN i % 2 = 1 THEN 1 ELSE 3 END)
       FROM generate_series(1, 13) AS i) % 10 = 0
  ELSE false END
$$;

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

CREATE TABLE categories (
    id UUID DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(120) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_categories PRIMARY KEY (id),
    CONSTRAINT uq_categories_slug UNIQUE (slug)
);
COMMENT ON TABLE categories IS 'Thể loại sách (phẳng, không phân cấp).';

CREATE TABLE publishers (
    id UUID DEFAULT gen_random_uuid(),
    name VARCHAR(150) NOT NULL,
    slug VARCHAR(160) NOT NULL,
    country VARCHAR(80) NOT NULL DEFAULT 'Việt Nam',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_publishers PRIMARY KEY (id),
    CONSTRAINT uq_publishers_slug UNIQUE (slug)
);
COMMENT ON TABLE publishers IS 'Nhà xuất bản.';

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

CREATE TABLE books (
    id UUID DEFAULT gen_random_uuid(),
    isbn13 CHAR(13) NOT NULL,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(300) NOT NULL,
    category_id UUID NOT NULL,
    publisher_id UUID NOT NULL,
    publish_year SMALLINT NOT NULL,
    pages INTEGER NOT NULL,
    weight_grams INTEGER NOT NULL DEFAULT 300,
    original_price BIGINT NOT NULL,
    sale_price BIGINT NOT NULL,
    stock_quantity INTEGER NOT NULL DEFAULT 0,
    low_stock_threshold INTEGER NOT NULL DEFAULT 5,
    cover_url VARCHAR(500) NOT NULL,
    description TEXT,
    search_text TEXT NOT NULL DEFAULT '',
    is_featured BOOLEAN NOT NULL DEFAULT false,
    is_active BOOLEAN NOT NULL DEFAULT true,
    rating_count INTEGER NOT NULL DEFAULT 0,
    rating_sum INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_books PRIMARY KEY (id),
    CONSTRAINT uq_books_isbn13 UNIQUE (isbn13),
    CONSTRAINT uq_books_slug UNIQUE (slug),
    CONSTRAINT fk_books_category_id FOREIGN KEY (category_id) REFERENCES categories (id) ON DELETE RESTRICT,
    CONSTRAINT fk_books_publisher_id FOREIGN KEY (publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT,
    CONSTRAINT ck_books_isbn13 CHECK (is_valid_isbn13(isbn13)),
    CONSTRAINT ck_books_prices CHECK (original_price > 0 AND sale_price > 0 AND sale_price <= original_price),
    CONSTRAINT ck_books_stock CHECK (stock_quantity >= 0),
    CONSTRAINT ck_books_physical CHECK (pages >= 1 AND weight_grams >= 1 AND publish_year >= 1900),
    CONSTRAINT ck_books_threshold CHECK (low_stock_threshold >= 0),
    CONSTRAINT ck_books_rating CHECK (rating_count >= 0 AND rating_sum BETWEEN rating_count AND 5 * rating_count)
);
COMMENT ON TABLE books IS 'Một ấn bản bán được, định danh bằng ISBN-13 (BR-CAT-01).';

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

CREATE TABLE inventory_logs (
    id UUID DEFAULT gen_random_uuid(),
    book_id UUID NOT NULL,
    movement_type VARCHAR(20) NOT NULL,
    quantity INTEGER NOT NULL,
    available_change INTEGER NOT NULL,
    available_before INTEGER NOT NULL,
    available_after INTEGER NOT NULL,
    reason_code VARCHAR(20),
    document_no VARCHAR(50),
    order_id UUID,
    note VARCHAR(255),
    actor_type VARCHAR(10) NOT NULL,
    actor_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_inventory_logs PRIMARY KEY (id),
    CONSTRAINT fk_inventory_logs_book_id FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT,
    CONSTRAINT ck_inv_type CHECK (movement_type IN ('RECEIPT','ADJUSTMENT','RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF')),
    CONSTRAINT ck_inv_quantity CHECK (quantity > 0),
    CONSTRAINT ck_inv_balance CHECK (available_after = available_before + available_change AND available_after >= 0),
    CONSTRAINT ck_inv_sign CHECK (CASE movement_type WHEN 'RECEIPT' THEN available_change = quantity WHEN 'RELEASE' THEN available_change = quantity WHEN 'RETURN_RESTOCK' THEN available_change = quantity WHEN 'RESERVE' THEN available_change = -quantity WHEN 'CONSUME' THEN available_change = 0 WHEN 'RETURN_WRITE_OFF' THEN available_change = 0 ELSE available_change <> 0 AND abs(available_change) = quantity END),
    CONSTRAINT ck_inv_receipt_doc CHECK (movement_type <> 'RECEIPT' OR document_no IS NOT NULL),
    CONSTRAINT ck_inv_adjust_reason CHECK ((movement_type = 'ADJUSTMENT') = (reason_code IS NOT NULL) AND (reason_code IS NULL OR reason_code IN ('STOCKTAKE','DAMAGED','LOST','CORRECTION')) AND (movement_type <> 'ADJUSTMENT' OR note IS NOT NULL)),
    CONSTRAINT ck_inv_order_ref CHECK (movement_type IN ('RECEIPT','ADJUSTMENT') OR order_id IS NOT NULL),
    CONSTRAINT ck_inv_actor CHECK (actor_type IN ('ADMIN','SYSTEM') AND (actor_type <> 'ADMIN' OR actor_id IS NOT NULL))
);
COMMENT ON TABLE inventory_logs IS 'Sổ biến động kho (chỉ thêm).';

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

CREATE UNIQUE INDEX uq_categories_name_ci ON categories (lower(name));
CREATE UNIQUE INDEX uq_publishers_name_ci ON publishers (lower(name));
CREATE INDEX ix_authors_search_name ON authors (search_name);
CREATE INDEX ix_books_category ON books (category_id) WHERE is_active;
CREATE INDEX ix_books_publisher ON books (publisher_id) WHERE is_active;
CREATE INDEX ix_books_new ON books (created_at DESC) WHERE is_active;
CREATE INDEX ix_books_price ON books (sale_price) WHERE is_active;
CREATE UNIQUE INDEX uq_reviews_one_active ON reviews (user_id, book_id) WHERE status IN ('VISIBLE','HIDDEN');
CREATE INDEX ix_reviews_book_visible ON reviews (book_id, created_at DESC) WHERE status = 'VISIBLE';
CREATE INDEX ix_reviews_admin ON reviews (status, created_at DESC);
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON review_moderations FOR EACH ROW EXECUTE FUNCTION reject_modification();
CREATE UNIQUE INDEX uq_inv_once_per_order_line ON inventory_logs (order_id, book_id, movement_type) WHERE movement_type IN ('RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF');
CREATE INDEX ix_inv_book_time ON inventory_logs (book_id, created_at);
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON inventory_logs FOR EACH ROW EXECUTE FUNCTION reject_modification();
CREATE INDEX ix_resv_delivered ON stock_reservations (delivered_at) WHERE delivered_at IS NOT NULL;
CREATE TRIGGER trg_reservation_no_reopen BEFORE UPDATE ON stock_reservations FOR EACH ROW EXECUTE FUNCTION reservation_no_reopen();
