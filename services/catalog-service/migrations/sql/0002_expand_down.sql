-- downgrade of 0002_expand for catalog_db

ALTER TABLE inventory_logs DROP COLUMN actor_id;
ALTER TABLE inventory_logs DROP COLUMN actor_type;
ALTER TABLE inventory_logs DROP COLUMN note;
ALTER TABLE inventory_logs DROP COLUMN order_id;
ALTER TABLE inventory_logs DROP COLUMN document_no;
ALTER TABLE inventory_logs DROP COLUMN reason_code;
ALTER TABLE inventory_logs DROP COLUMN available_after;
ALTER TABLE inventory_logs DROP COLUMN available_before;
ALTER TABLE inventory_logs DROP COLUMN available_change;
ALTER TABLE inventory_logs DROP COLUMN quantity;
ALTER TABLE inventory_logs DROP COLUMN movement_type;
ALTER TABLE books DROP COLUMN rating_sum;
ALTER TABLE books DROP COLUMN rating_count;
ALTER TABLE books DROP COLUMN search_text;
ALTER TABLE books DROP COLUMN low_stock_threshold;
ALTER TABLE books DROP COLUMN isbn13;
ALTER TABLE publishers DROP COLUMN updated_at;
ALTER TABLE categories DROP COLUMN updated_at;
DROP TABLE stock_reservation_items;
DROP TABLE stock_reservations;
DROP TABLE review_moderations;
DROP TABLE reviews;
DROP TABLE book_authors;
DROP TABLE authors;
DROP FUNCTION reject_modification();
DROP FUNCTION reservation_no_reopen();
