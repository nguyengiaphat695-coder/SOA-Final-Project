"""Backfill + Contract for catalog_db (P6-03, N-09, ERD 10.2-10.4).

One transaction. Pre-checks STOP the revision (nothing changes) when the data cannot be contracted with evidence:
  - ISBN that is not a valid ISBN-13 after normalisation (hyphens/spaces removed, ISBN-10 -> 978 ISBN-13), or a
    duplicate after normalisation (D-02: no invented ISBN; the mapping table is reviewed by a person first);
  - case-insensitive duplicate category / publisher names;
  - prices or physical attributes outside the target CHECKs;
  - legacy inventory movements (action_type RESERVE/RELEASE/ADMIN_ADJUST): they need order ids from order_db or a
    reason a person must supply (ERD 10.4, decisions of 01/12/2026) -> reconciled in P6-04, never guessed here.
Backfill (only when no blocker): isbn13; one author record per legacy (book, author) occurrence — people are never
merged because their names are equal; slug = name without accents + ISBN-13 (BR-CAT-04); search_text; defaults;
opening balance RECEIPT `MIGRATION-OPENING-BALANCE` for books that never had a movement (distinct from real receipts).
Contract: target types (BIGINT money), NOT NULL, names, CHECKs, partial indexes, append-only trigger. The legacy
columns books.isbn and books.author are kept nullable (deprecated) for history; empty legacy inventory columns are
dropped.

Revision ID: 0003_contract
Revises: 0002_expand
"""
import re
import unicodedata
from pathlib import Path

from alembic import context, op
from sqlalchemy import text

revision = "0003_contract"
down_revision = "0002_expand"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
OPENING_DOC = "MIGRATION-OPENING-BALANCE"


def _fold(s: str) -> str:
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def _slug(s: str) -> str:
    return _fold(s).replace(" ", "-")


def _isbn13_ok(s: str) -> bool:
    return bool(re.fullmatch(r"97[89]\d{10}", s)) and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s)) % 10 == 0


def normalize_isbn(raw: str | None) -> str | None:
    s = re.sub(r"[\s-]", "", raw or "").upper()
    if re.fullmatch(r"\d{9}[\dX]", s):
        if sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(s)) % 11 != 0:
            return None
        core = "978" + s[:9]
        check = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10
        s = core + str(check)
    return s if _isbn13_ok(s) else None


def _run_sql(sql: str) -> None:
    op.get_bind().connection.cursor().execute(sql)


def upgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("0003_contract needs a live database (data-dependent pre-checks)")
    conn = op.get_bind()
    books = conn.execute(text("""SELECT b.id, b.isbn, b.title, b.author, p.name FROM books b JOIN publishers p ON p.id = b.publisher_id""")).all()
    norm = {r[0]: normalize_isbn(r[1]) for r in books}
    invalid = [r for r in books if norm[r[0]] is None]
    seen, dup = {}, []
    for r in books:
        n = norm[r[0]]
        if n and n in seen:
            dup.append(n)
        seen[n] = r[0]
    q = lambda sql: conn.execute(text(sql)).scalar_one()  # noqa: E731
    blockers = {
        "ISBN không hợp lệ sau chuẩn hóa": len(invalid),
        "ISBN trùng sau chuẩn hóa": len(dup),
        "thể loại trùng tên (không phân biệt hoa thường)": q("SELECT count(*) - count(DISTINCT lower(name)) FROM categories"),
        "NXB trùng tên (không phân biệt hoa thường)": q("SELECT count(*) - count(DISTINCT lower(name)) FROM publishers"),
        "giá ngoài ràng buộc": q("SELECT count(*) FROM books WHERE original_price <= 0 OR sale_price <= 0 OR sale_price > original_price"),
        "thuộc tính vật lý ngoài ràng buộc": q("SELECT count(*) FROM books WHERE pages < 1 OR weight_grams < 1 OR publish_year < 1900"),
        "biến động kho cũ chưa đối chiếu (cần mã đơn hoặc lý do do người duyệt)": q("SELECT count(*) FROM inventory_logs"),
    }
    found = {k: v for k, v in blockers.items() if v}
    if found:
        detail = "; ".join(f"{k}: {v}" for k, v in found.items())
        raise RuntimeError(f"catalog_db contract stopped (no change made): {detail}. "
                           "Resolve with the reviewed mapping / reconciliation list, never automatically.")

    # ---------------------------------------------------------------- backfill
    for book_id, raw, title, author, publisher in books:
        isbn13 = norm[book_id]
        names = [author.strip()] if author and author.strip() else []
        for pos, name in enumerate(names, start=1):
            author_id = conn.execute(text("""INSERT INTO authors (display_name, search_name, disambiguation, created_at, updated_at)
                                              VALUES (:n, :s, :d, now(), now()) RETURNING id"""),
                                     {"n": name[:150], "s": _fold(name)[:150],
                                      "d": f"Chuyển từ dữ liệu cũ (sách {isbn13}); rà soát nếu trùng người"[:150]}).scalar_one()
            conn.execute(text("INSERT INTO book_authors (book_id, role, position, author_id) VALUES (:b, 'AUTHOR', :p, :a)"),
                         {"b": book_id, "p": pos, "a": author_id})
        conn.execute(text("""UPDATE books SET isbn13 = :i, slug = :slug, search_text = :st WHERE id = :id"""),
                     {"i": isbn13, "slug": f"{_slug(title)[:280]}-{isbn13}", "id": book_id,
                      "st": _fold(" ".join([title, *names, publisher or "", isbn13]))})
    conn.execute(text("UPDATE categories SET updated_at = created_at WHERE updated_at IS NULL"))
    conn.execute(text("UPDATE publishers SET updated_at = created_at WHERE updated_at IS NULL"))
    conn.execute(text("UPDATE books SET low_stock_threshold = 5 WHERE low_stock_threshold IS NULL"))
    conn.execute(text("UPDATE books SET rating_count = 0, rating_sum = 0 WHERE rating_count IS NULL"))
    _run_sql((SQL_DIR / "0003_contract.sql").read_text(encoding="utf-8"))
    # Opening balance AFTER the contract, so the row satisfies every new CHECK (books without any movement; ERD 10.4).
    conn.execute(text(f"""
        INSERT INTO inventory_logs (book_id, movement_type, quantity, available_change, available_before, available_after,
                                    document_no, note, actor_type)
        SELECT id, 'RECEIPT', stock_quantity, stock_quantity, 0, stock_quantity, '{OPENING_DOC}',
               'Tồn đầu kỳ khi chuyển đổi (P6-03): số tồn của hệ thống cũ, không phải chứng từ nhập hàng', 'SYSTEM'
          FROM books WHERE stock_quantity > 0"""))


def downgrade() -> None:
    _run_sql((SQL_DIR / "0003_contract_down.sql").read_text(encoding="utf-8"))
