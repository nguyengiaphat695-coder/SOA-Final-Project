-- 0003_contract for catalog_db (P6-03): contract part, run by versions/0003_contract.py AFTER its pre-checks/backfill.
-- Same transaction as the backfill (Alembic transaction_per_migration).

CREATE FUNCTION is_valid_isbn13(s text) RETURNS boolean
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
  SELECT CASE WHEN s ~ '^97[89][0-9]{10}$' THEN
    (SELECT sum(substr(s, i, 1)::int * CASE WHEN i % 2 = 1 THEN 1 ELSE 3 END)
       FROM generate_series(1, 13) AS i) % 10 = 0
  ELSE false END
$$;

-- ---------------------------------------------------------------- categories
ALTER TABLE categories
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET NOT NULL;
ALTER TABLE categories RENAME CONSTRAINT categories_pkey TO pk_categories;
ALTER TABLE categories DROP CONSTRAINT categories_name_key;
DROP INDEX ix_categories_slug;
ALTER TABLE categories ADD CONSTRAINT uq_categories_slug UNIQUE (slug);
CREATE UNIQUE INDEX uq_categories_name_ci ON categories (lower(name));
COMMENT ON TABLE categories IS 'Thể loại sách (phẳng, không phân cấp).';

-- ---------------------------------------------------------------- publishers
ALTER TABLE publishers
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN country SET DEFAULT 'Việt Nam',
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET NOT NULL;
ALTER TABLE publishers RENAME CONSTRAINT publishers_pkey TO pk_publishers;
ALTER TABLE publishers DROP CONSTRAINT publishers_name_key;
DROP INDEX ix_publishers_slug;
ALTER TABLE publishers ADD CONSTRAINT uq_publishers_slug UNIQUE (slug);
CREATE UNIQUE INDEX uq_publishers_name_ci ON publishers (lower(name));
COMMENT ON TABLE publishers IS 'Nhà xuất bản.';

-- ---------------------------------------------------------------- books
ALTER TABLE books DROP CONSTRAINT ck_books_original_price;
ALTER TABLE books DROP CONSTRAINT ck_books_sale_price;
ALTER TABLE books DROP CONSTRAINT ck_books_stock_quantity;
DROP INDEX ix_books_isbn;
DROP INDEX ix_books_author;
DROP INDEX ix_books_title;
DROP INDEX ix_books_category_id;
DROP INDEX ix_books_publisher_id;
DROP INDEX ix_books_slug;
ALTER TABLE books
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN isbn13 SET NOT NULL,
    ALTER COLUMN slug TYPE VARCHAR(300),
    ALTER COLUMN publish_year TYPE SMALLINT,
    ALTER COLUMN weight_grams SET DEFAULT 300,
    ALTER COLUMN original_price TYPE BIGINT,
    ALTER COLUMN sale_price TYPE BIGINT,
    ALTER COLUMN stock_quantity SET DEFAULT 0,
    ALTER COLUMN low_stock_threshold SET DEFAULT 5,
    ALTER COLUMN low_stock_threshold SET NOT NULL,
    ALTER COLUMN search_text SET DEFAULT '',
    ALTER COLUMN search_text SET NOT NULL,
    ALTER COLUMN is_featured SET DEFAULT false,
    ALTER COLUMN is_active SET DEFAULT true,
    ALTER COLUMN rating_count SET DEFAULT 0,
    ALTER COLUMN rating_count SET NOT NULL,
    ALTER COLUMN rating_sum SET DEFAULT 0,
    ALTER COLUMN rating_sum SET NOT NULL,
    ALTER COLUMN created_at SET DEFAULT now(),
    ALTER COLUMN updated_at SET DEFAULT now(),
    ALTER COLUMN isbn DROP NOT NULL,
    ALTER COLUMN author DROP NOT NULL;
COMMENT ON COLUMN books.isbn IS 'DEPRECATED (P6-03): chuỗi ISBN cũ trước chuẩn hóa, chỉ để đối chiếu lịch sử; dùng isbn13.';
COMMENT ON COLUMN books.author IS 'DEPRECATED (P6-03): chuỗi tác giả cũ; dữ liệu đã chuyển sang authors/book_authors.';
ALTER TABLE books RENAME CONSTRAINT books_pkey TO pk_books;
ALTER TABLE books DROP CONSTRAINT books_category_id_fkey;
ALTER TABLE books DROP CONSTRAINT books_publisher_id_fkey;
ALTER TABLE books ADD CONSTRAINT fk_books_category_id FOREIGN KEY (category_id) REFERENCES categories (id) ON DELETE RESTRICT;
ALTER TABLE books ADD CONSTRAINT fk_books_publisher_id FOREIGN KEY (publisher_id) REFERENCES publishers (id) ON DELETE RESTRICT;
ALTER TABLE books ADD CONSTRAINT uq_books_isbn13 UNIQUE (isbn13);
ALTER TABLE books ADD CONSTRAINT uq_books_slug UNIQUE (slug);
ALTER TABLE books ADD CONSTRAINT ck_books_isbn13 CHECK (is_valid_isbn13(isbn13)) NOT VALID;
ALTER TABLE books VALIDATE CONSTRAINT ck_books_isbn13;
ALTER TABLE books ADD CONSTRAINT ck_books_prices CHECK (original_price > 0 AND sale_price > 0 AND sale_price <= original_price) NOT VALID;
ALTER TABLE books VALIDATE CONSTRAINT ck_books_prices;
ALTER TABLE books ADD CONSTRAINT ck_books_stock CHECK (stock_quantity >= 0);
ALTER TABLE books ADD CONSTRAINT ck_books_physical CHECK (pages >= 1 AND weight_grams >= 1 AND publish_year >= 1900) NOT VALID;
ALTER TABLE books VALIDATE CONSTRAINT ck_books_physical;
ALTER TABLE books ADD CONSTRAINT ck_books_threshold CHECK (low_stock_threshold >= 0);
ALTER TABLE books ADD CONSTRAINT ck_books_rating CHECK (rating_count >= 0 AND rating_sum BETWEEN rating_count AND 5 * rating_count);
CREATE INDEX ix_books_category ON books (category_id) WHERE is_active;
CREATE INDEX ix_books_publisher ON books (publisher_id) WHERE is_active;
CREATE INDEX ix_books_new ON books (created_at DESC) WHERE is_active;
CREATE INDEX ix_books_price ON books (sale_price) WHERE is_active;
COMMENT ON TABLE books IS 'Một ấn bản bán được, định danh bằng ISBN-13 (BR-CAT-01).';

-- ---------------------------------------------------------------- inventory_logs (no legacy row left: checked by the pre-check)
ALTER TABLE inventory_logs DROP CONSTRAINT ck_inv_logs_action_type;
DROP INDEX ix_inventory_logs_book_id;
ALTER TABLE inventory_logs
    DROP COLUMN reference_code,
    DROP COLUMN change_amount,
    DROP COLUMN action_type,
    DROP COLUMN stock_before,
    DROP COLUMN stock_after;
ALTER TABLE inventory_logs
    ALTER COLUMN id SET DEFAULT gen_random_uuid(),
    ALTER COLUMN movement_type SET NOT NULL,
    ALTER COLUMN quantity SET NOT NULL,
    ALTER COLUMN available_change SET NOT NULL,
    ALTER COLUMN available_before SET NOT NULL,
    ALTER COLUMN available_after SET NOT NULL,
    ALTER COLUMN actor_type SET NOT NULL,
    ALTER COLUMN created_at SET DEFAULT now();
ALTER TABLE inventory_logs RENAME CONSTRAINT inventory_logs_pkey TO pk_inventory_logs;
ALTER TABLE inventory_logs DROP CONSTRAINT inventory_logs_book_id_fkey;
ALTER TABLE inventory_logs ADD CONSTRAINT fk_inventory_logs_book_id FOREIGN KEY (book_id) REFERENCES books (id) ON DELETE RESTRICT;
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_type CHECK (movement_type IN ('RECEIPT','ADJUSTMENT','RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF'));
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_quantity CHECK (quantity > 0);
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_balance CHECK (available_after = available_before + available_change AND available_after >= 0);
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_sign CHECK (CASE movement_type WHEN 'RECEIPT' THEN available_change = quantity WHEN 'RELEASE' THEN available_change = quantity WHEN 'RETURN_RESTOCK' THEN available_change = quantity WHEN 'RESERVE' THEN available_change = -quantity WHEN 'CONSUME' THEN available_change = 0 WHEN 'RETURN_WRITE_OFF' THEN available_change = 0 ELSE available_change <> 0 AND abs(available_change) = quantity END);
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_receipt_doc CHECK (movement_type <> 'RECEIPT' OR document_no IS NOT NULL);
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_adjust_reason CHECK ((movement_type = 'ADJUSTMENT') = (reason_code IS NOT NULL) AND (reason_code IS NULL OR reason_code IN ('STOCKTAKE','DAMAGED','LOST','CORRECTION')) AND (movement_type <> 'ADJUSTMENT' OR note IS NOT NULL));
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_order_ref CHECK (movement_type IN ('RECEIPT','ADJUSTMENT') OR order_id IS NOT NULL);
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_actor CHECK (actor_type IN ('ADMIN','SYSTEM') AND (actor_type <> 'ADMIN' OR actor_id IS NOT NULL));
CREATE UNIQUE INDEX uq_inv_once_per_order_line ON inventory_logs (order_id, book_id, movement_type) WHERE movement_type IN ('RESERVE','RELEASE','CONSUME','RETURN_RESTOCK','RETURN_WRITE_OFF');
CREATE INDEX ix_inv_book_time ON inventory_logs (book_id, created_at);
CREATE TRIGGER trg_reject_modification BEFORE UPDATE OR DELETE ON inventory_logs FOR EACH ROW EXECUTE FUNCTION reject_modification();
COMMENT ON TABLE inventory_logs IS 'Sổ biến động kho (chỉ thêm).';
