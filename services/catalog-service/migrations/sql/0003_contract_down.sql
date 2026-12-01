-- Reverse of 0003_contract (back to the 0002_expand shape). Only possible while no data depends on the contracted
-- shape: no inventory movement exists and every book still has its legacy isbn/author. Otherwise restore the backup.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM inventory_logs) OR EXISTS (SELECT 1 FROM books WHERE isbn IS NULL OR author IS NULL) THEN
    RAISE EXCEPTION 'catalog_db 0003 downgrade refused: data created after the contract exists (restore the backup instead)';
  END IF;
END $$;

-- inventory_logs
DROP TRIGGER trg_reject_modification ON inventory_logs;
DROP INDEX ix_inv_book_time;
DROP INDEX uq_inv_once_per_order_line;
ALTER TABLE inventory_logs
    DROP CONSTRAINT ck_inv_type, DROP CONSTRAINT ck_inv_quantity, DROP CONSTRAINT ck_inv_balance, DROP CONSTRAINT ck_inv_sign,
    DROP CONSTRAINT ck_inv_receipt_doc, DROP CONSTRAINT ck_inv_adjust_reason, DROP CONSTRAINT ck_inv_order_ref, DROP CONSTRAINT ck_inv_actor,
    DROP CONSTRAINT fk_inventory_logs_book_id;
ALTER TABLE inventory_logs ADD CONSTRAINT inventory_logs_book_id_fkey FOREIGN KEY (book_id) REFERENCES books (id);
ALTER TABLE inventory_logs RENAME CONSTRAINT pk_inventory_logs TO inventory_logs_pkey;
ALTER TABLE inventory_logs
    ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN movement_type DROP NOT NULL,
    ALTER COLUMN quantity DROP NOT NULL,
    ALTER COLUMN available_change DROP NOT NULL,
    ALTER COLUMN available_before DROP NOT NULL,
    ALTER COLUMN available_after DROP NOT NULL,
    ALTER COLUMN actor_type DROP NOT NULL,
    ALTER COLUMN created_at DROP DEFAULT,
    ADD COLUMN reference_code VARCHAR(80),
    ADD COLUMN change_amount INTEGER NOT NULL,
    ADD COLUMN action_type VARCHAR(30) NOT NULL,
    ADD COLUMN stock_before INTEGER NOT NULL,
    ADD COLUMN stock_after INTEGER NOT NULL;
ALTER TABLE inventory_logs ADD CONSTRAINT ck_inv_logs_action_type CHECK (((action_type)::text = ANY ((ARRAY['RESERVE'::character varying, 'RELEASE'::character varying, 'ADMIN_ADJUST'::character varying])::text[])));
CREATE INDEX ix_inventory_logs_book_id ON inventory_logs USING btree (book_id);
COMMENT ON TABLE inventory_logs IS NULL;

-- books
DROP INDEX ix_books_price;
DROP INDEX ix_books_new;
DROP INDEX ix_books_publisher;
DROP INDEX ix_books_category;
ALTER TABLE books
    DROP CONSTRAINT ck_books_rating, DROP CONSTRAINT ck_books_threshold, DROP CONSTRAINT ck_books_physical, DROP CONSTRAINT ck_books_stock,
    DROP CONSTRAINT ck_books_prices, DROP CONSTRAINT ck_books_isbn13, DROP CONSTRAINT uq_books_slug, DROP CONSTRAINT uq_books_isbn13,
    DROP CONSTRAINT fk_books_category_id, DROP CONSTRAINT fk_books_publisher_id;
ALTER TABLE books ADD CONSTRAINT books_category_id_fkey FOREIGN KEY (category_id) REFERENCES categories (id);
ALTER TABLE books ADD CONSTRAINT books_publisher_id_fkey FOREIGN KEY (publisher_id) REFERENCES publishers (id);
ALTER TABLE books RENAME CONSTRAINT pk_books TO books_pkey;
COMMENT ON COLUMN books.isbn IS NULL;
COMMENT ON COLUMN books.author IS NULL;
COMMENT ON TABLE books IS NULL;
ALTER TABLE books
    ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN isbn13 DROP NOT NULL,
    ALTER COLUMN slug TYPE VARCHAR(280),
    ALTER COLUMN publish_year TYPE INTEGER,
    ALTER COLUMN weight_grams DROP DEFAULT,
    ALTER COLUMN original_price TYPE INTEGER,
    ALTER COLUMN sale_price TYPE INTEGER,
    ALTER COLUMN stock_quantity DROP DEFAULT,
    ALTER COLUMN low_stock_threshold DROP DEFAULT,
    ALTER COLUMN low_stock_threshold DROP NOT NULL,
    ALTER COLUMN search_text DROP DEFAULT,
    ALTER COLUMN search_text DROP NOT NULL,
    ALTER COLUMN is_featured DROP DEFAULT,
    ALTER COLUMN is_active DROP DEFAULT,
    ALTER COLUMN rating_count DROP DEFAULT,
    ALTER COLUMN rating_count DROP NOT NULL,
    ALTER COLUMN rating_sum DROP DEFAULT,
    ALTER COLUMN rating_sum DROP NOT NULL,
    ALTER COLUMN created_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP DEFAULT,
    ALTER COLUMN isbn SET NOT NULL,
    ALTER COLUMN author SET NOT NULL;
ALTER TABLE books ADD CONSTRAINT ck_books_original_price CHECK ((original_price >= 0));
ALTER TABLE books ADD CONSTRAINT ck_books_sale_price CHECK (((sale_price >= 0) AND (sale_price <= original_price)));
ALTER TABLE books ADD CONSTRAINT ck_books_stock_quantity CHECK ((stock_quantity >= 0));
CREATE INDEX ix_books_author ON books USING btree (author);
CREATE INDEX ix_books_category_id ON books USING btree (category_id);
CREATE UNIQUE INDEX ix_books_isbn ON books USING btree (isbn);
CREATE INDEX ix_books_publisher_id ON books USING btree (publisher_id);
CREATE UNIQUE INDEX ix_books_slug ON books USING btree (slug);
CREATE INDEX ix_books_title ON books USING btree (title);

-- publishers
DROP INDEX uq_publishers_name_ci;
ALTER TABLE publishers DROP CONSTRAINT uq_publishers_slug;
CREATE UNIQUE INDEX ix_publishers_slug ON publishers USING btree (slug);
ALTER TABLE publishers ADD CONSTRAINT publishers_name_key UNIQUE (name);
ALTER TABLE publishers RENAME CONSTRAINT pk_publishers TO publishers_pkey;
COMMENT ON TABLE publishers IS NULL;
ALTER TABLE publishers ALTER COLUMN id DROP DEFAULT, ALTER COLUMN country DROP DEFAULT, ALTER COLUMN created_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP DEFAULT, ALTER COLUMN updated_at DROP NOT NULL;

-- categories
DROP INDEX uq_categories_name_ci;
ALTER TABLE categories DROP CONSTRAINT uq_categories_slug;
CREATE UNIQUE INDEX ix_categories_slug ON categories USING btree (slug);
ALTER TABLE categories ADD CONSTRAINT categories_name_key UNIQUE (name);
ALTER TABLE categories RENAME CONSTRAINT pk_categories TO categories_pkey;
COMMENT ON TABLE categories IS NULL;
ALTER TABLE categories ALTER COLUMN id DROP DEFAULT, ALTER COLUMN created_at DROP DEFAULT,
    ALTER COLUMN updated_at DROP DEFAULT, ALTER COLUMN updated_at DROP NOT NULL;

DROP FUNCTION is_valid_isbn13(text);
DELETE FROM book_authors;
DELETE FROM authors;
