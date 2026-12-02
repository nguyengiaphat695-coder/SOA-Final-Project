"""Demo catalogue for NEW development/demo databases (P6-03). Idempotent (by ISBN-13).

Every edition below was checked against its Open Library ISBN record (https://openlibrary.org/isbn/<isbn13>):
title, publisher, year and page count come from that record; authors come from the record or, when the record lists
none, from the work's record. No ISBN was invented and no ISBN was attached to a book it does not belong to
(decision of 01/12/2026, BR-CAT-14). The legacy 60 demo books of the baseline are NOT reused: most of their ISBNs fail
the checksum and none has a source (docs/P6_03_ISBN_MAPPING.md). Covers are illustrative artwork, not the real covers.
Prices and stock are demo business data. Opening stock is written as RECEIPT with document `SEED-OPENING-BALANCE`
so it can never be mistaken for a real goods receipt.
"""
import json
import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.books import refresh_search_text
from app.inventory import move
from app.utils import book_slug, fold, isbn13_valid, slugify_vi

log = logging.getLogger("bookstore.catalog.seed")
SEED_DOC = "SEED-OPENING-BALANCE"
CURATED_SEED_DOC = "P608-DEMO-OPENING"

CATEGORIES = [
    ("Văn học", "Tiểu thuyết, truyện, văn học Việt Nam và thế giới."),
    ("Kinh tế", "Kinh doanh, quản trị, tài chính và đầu tư."),
    ("Kỹ năng sống", "Phát triển bản thân, thói quen, giao tiếp."),
    ("Thiếu nhi", "Sách cho thiếu nhi."),
    ("Công nghệ thông tin", "Kỹ thuật phần mềm, kiến trúc hệ thống, thuật toán."),
]
PUBLISHERS = [
    ("NXB Trẻ", "Việt Nam"), ("NXB Văn Học", "Việt Nam"), ("First News - Trí Việt", "Việt Nam"),
    ("Prentice Hall", "Hoa Kỳ"), ("O'Reilly Media", "Hoa Kỳ"), ("Pearson", "Hoa Kỳ"), ("Addison-Wesley", "Hoa Kỳ"),
    ("Manning", "Hoa Kỳ"), ("Avery", "Hoa Kỳ"), ("Farrar, Straus and Giroux", "Hoa Kỳ"), ("Crown Business", "Hoa Kỳ"),
    ("HarperBusiness", "Hoa Kỳ"), ("Pocket Books", "Hoa Kỳ"), ("HarperCollins Publishers", "Hoa Kỳ"), ("Harcourt", "Hoa Kỳ"),
    ("Free Press", "Hoa Kỳ"), ("Signet", "Hoa Kỳ"), ("Collins", "Hoa Kỳ"), ("Atria Books", "Hoa Kỳ"), ("Twelve", "Hoa Kỳ"),
    ("Harvard Business Review Press", "Hoa Kỳ"), ("Jeremy P. Tarcher/Penguin", "Hoa Kỳ"),
]
# (isbn13, title, [authors], category, publisher, year, pages, original, sale, stock, featured, cover, description)
BOOKS = [
    ("9786041005143", "Mắt biếc", ["Nguyễn Nhật Ánh"], "Văn học", "NXB Trẻ", 2013, 234, 110000, 88000, 40, True, "mat-biec",
     "Câu chuyện tình cảm của Ngạn và Hà Lan nơi làng Đo Đo."),
    ("9786041158023", "Tôi thấy hoa vàng trên cỏ xanh", ["Nguyễn Nhật Ánh"], "Văn học", "NXB Trẻ", 2018, 376, 125000, 100000, 35, True,
     "toi-thay-hoa-vang-tren-co-xanh", "Tuổi thơ ở một làng quê nghèo qua mắt cậu bé Thiều."),
    ("9786046948506", "Nhà giả kim", ["Paulo Coelho"], "Văn học", "NXB Văn Học", 2016, 225, 79000, 63000, 50, True, "nha-gia-kim",
     "Hành trình của chàng chăn cừu Santiago đi tìm kho báu."),
    ("9786045855287", "Hiểu về trái tim", ["Minh Niệm"], "Kỹ năng sống", "First News - Trí Việt", 2017, 480, 158000, 126000, 25, False,
     "hieu-ve-trai-tim", "Những bài viết về cảm xúc và đời sống nội tâm."),
    ("9786041076945", "Trên đường băng", ["Tony Buổi Sáng"], "Kỹ năng sống", "NXB Trẻ", 2015, 301, 90000, 72000, 30, False,
     "tren-duong-bang", "Những câu chuyện và lời khuyên cho người trẻ bắt đầu sự nghiệp."),
    ("9780132350884", "Clean Code", ["Robert C. Martin"], "Công nghệ thông tin", "Prentice Hall", 2008, 431, 980000, 850000, 12, True,
     "clean-code", "Sách ngoại văn: nguyên tắc viết mã dễ đọc, dễ bảo trì."),
    ("9781449373320", "Designing Data-Intensive Applications", ["Martin Kleppmann"], "Công nghệ thông tin", "O'Reilly Media", 2017, 624,
     1350000, 1150000, 10, True, "ddia", "Sách ngoại văn: nền tảng của hệ thống dữ liệu tin cậy, mở rộng được."),
    ("9780134494166", "Clean Architecture", ["Robert C. Martin"], "Công nghệ thông tin", "Pearson", 2017, 432, 950000, 820000, 8, False,
     "kien-truc-sach-clean-architecture", "Sách ngoại văn: kiến trúc phần mềm và nguyên tắc thiết kế."),
    ("9780201633610", "Design Patterns", ["Erich Gamma", "Richard Helm", "Ralph Johnson"], "Công nghệ thông tin", "Addison-Wesley",
     1995, 395, 1200000, 1050000, 6, False, "mau-thiet-ke-huong-doi-tuong-design-patterns",
     "Sách ngoại văn: các mẫu thiết kế hướng đối tượng kinh điển."),
    ("9780134757599", "Refactoring", ["Martin Fowler"], "Công nghệ thông tin", "Addison-Wesley", 2018, 448, 1100000, 960000, 7, False,
     "tai-cau-truc-ma-nguon-refactoring", "Sách ngoại văn: cải tiến thiết kế mã nguồn hiện có."),
    ("9781617292231", "Grokking Algorithms", ["Aditya Y. Bhargava"], "Công nghệ thông tin", "Manning", 2016, 256, 890000, 760000, 9,
     False, "nhap-mon-thuat-toan-grokking-algorithms", "Sách ngoại văn: thuật toán qua hình minh họa."),
    ("9780735211292", "Atomic Habits", ["James Clear"], "Kỹ năng sống", "Avery", 2018, 320, 690000, 590000, 15, True, "atomic-habits",
     "Sách ngoại văn: xây dựng thói quen tốt bằng những thay đổi nhỏ."),
    ("9780374275631", "Thinking, Fast and Slow", ["Daniel Kahneman"], "Kinh tế", "Farrar, Straus and Giroux", 2011, 499, 720000, 640000,
     8, False, "tu-duy-nhanh-va-cham", "Sách ngoại văn: hai hệ thống tư duy và các thiên kiến."),
    ("9780804139298", "Zero to One", ["Peter Thiel", "Blake Masters"], "Kinh tế", "Crown Business", 2014, 195, 620000, 540000, 10, False,
     "tu-0-den-1", "Sách ngoại văn: ghi chép về khởi nghiệp và xây dựng tương lai."),
    ("9780307887894", "The Lean Startup", ["Eric Ries"], "Kinh tế", "Crown Business", 2011, 336, 650000, 560000, 10, False,
     "khoi-nghiep-tinh-gon", "Sách ngoại văn: phương pháp khởi nghiệp tinh gọn."),
    ("9780066620992", "Good to Great", ["Jim Collins"], "Kinh tế", "HarperBusiness", 2001, 300, 680000, 590000, 6, False,
     "tu-tot-den-vi-dai", "Sách ngoại văn: vì sao một số công ty tạo bước nhảy vọt."),
    ("9780671027032", "How to Win Friends and Influence People", ["Dale Carnegie"], "Kỹ năng sống", "Pocket Books", 1998, 320, 420000,
     360000, 20, False, "dac-nhan-tam", "Sách ngoại văn: nghệ thuật giao tiếp và ứng xử."),
    ("9780062315007", "The Alchemist", ["Paulo Coelho"], "Văn học", "HarperCollins Publishers", 2014, 208, 390000, 330000, 12, False,
     "nha-gia-kim", "Sách ngoại văn: bản tiếng Anh của Nhà giả kim."),
    ("9780156012195", "The Little Prince", ["Antoine de Saint-Exupéry"], "Thiếu nhi", "Harcourt", 2000, 96, 320000, 280000, 14, True,
     "hoang-tu-be", "Sách ngoại văn: câu chuyện về hoàng tử bé và những hành tinh."),
    ("9780743269513", "The 7 Habits of Highly Effective People", ["Stephen R. Covey"], "Kỹ năng sống", "Free Press", 2004, 384, 560000,
     480000, 9, False, "7-thoi-quen-hieu-qua", "Sách ngoại văn: bảy thói quen của người thành đạt."),
    ("9780451205360", "The Richest Man in Babylon", ["George S. Clason"], "Kinh tế", "Signet", 2004, 144, 280000, 240000, 16, False,
     "nguoi-giau-co-nhat-thanh-babylon", "Sách ngoại văn: bài học tài chính qua các câu chuyện cổ."),
    ("9780060763282", "Secrets of the Millionaire Mind", ["T. Harv Eker"], "Kinh tế", "Collins", 2005, 224, 450000, 390000, 7, False,
     "bi-mat-tu-duy-trieu-phu", "Sách ngoại văn: tư duy về tiền bạc."),
    ("9781501197277", "The Courage to Be Disliked", ["Ichirō Kishimi"], "Kỹ năng sống", "Atria Books", 2018, 288, 520000, 450000, 11,
     False, "dam-bi-ghet", "Sách ngoại văn: đối thoại về tâm lý học Adler."),
    ("9780446541466", "Start-up Nation", ["Dan Senor"], "Kinh tế", "Twelve", 2009, 320, 480000, 410000, 5, False, "quoc-gia-khoi-nghiep",
     "Sách ngoại văn: câu chuyện kinh tế khởi nghiệp của Israel."),
    ("9781625274496", "Blue Ocean Strategy, Expanded Edition", ["W. Chan Kim", "Renée Mauborgne"], "Kinh tế",
     "Harvard Business Review Press", 2015, 320, 790000, 690000, 4, False, "chien-luoc-dai-duong-xanh",
     "Sách ngoại văn: tạo khoảng trống thị trường không cạnh tranh."),
    ("9781585424337", "Think and Grow Rich", ["Napoleon Hill"], "Kinh tế", "Jeremy P. Tarcher/Penguin", 2005, 302, 360000, 300000, 3,
     False, "nghi-giau-lam-giau", "Sách ngoại văn: các nguyên tắc làm giàu kinh điển."),
]
SEED_ISBNS = [b[0] for b in BOOKS]
assert all(isbn13_valid(b[0]) for b in BOOKS) and len(set(SEED_ISBNS)) == len(SEED_ISBNS)


async def _id_by_slug(db, table: str, name: str, extra_col: str, extra_val) -> str:
    slug = slugify_vi(name)
    row = (await db.execute(text(f"SELECT id FROM {table} WHERE slug = :s OR lower(name) = lower(:n)"), {"s": slug, "n": name})).first()
    if row:
        return str(row[0])
    return str((await db.execute(text(f"INSERT INTO {table} (name, slug, {extra_col}) VALUES (:n, :s, :x) RETURNING id"),
                                 {"n": name, "s": slug, "x": extra_val})).scalar_one())


async def _seed_author(db, name: str, cache: dict, isbns: list[str]) -> str:
    """Reuse a person only among authors already linked to seed books (never merge with someone else of the same name)."""
    if name in cache:
        return cache[name]
    row = (await db.execute(text("""SELECT a.id FROM authors a JOIN book_authors ba ON ba.author_id = a.id JOIN books b ON b.id = ba.book_id
                                     WHERE a.display_name = :n AND b.isbn13 = ANY(:isbns) LIMIT 1"""), {"n": name, "isbns": isbns})).first()
    aid = str(row[0]) if row else str((await db.execute(text("INSERT INTO authors (display_name, search_name) VALUES (:n, :s) RETURNING id"),
                                                       {"n": name, "s": fold(name)})).scalar_one())
    cache[name] = aid
    return aid


def curated_rows():
    records = json.loads(Path(__file__).with_name("demo_catalog.json").read_text(encoding="utf-8"))["editions"]
    rows = []
    for book in records:
        rows.append((
            book["isbn13"], book["title"], book["authors"], book["category"], book["publisher"], book["year"], book["pages"],
            book["original_price"], book["sale_price"], book["opening_stock"], book["featured"], book["cover"]["url"] or "",
            book["description"],
        ))
    categories = CATEGORIES + [
        ("Lịch sử & Văn hóa", "Lịch sử, văn hóa và các câu chuyện theo dòng thời gian."),
        ("Khoa học", "Sách phổ thông về khoa học tự nhiên và cách vận dụng khoa học."),
    ]
    publishers = sorted({(record["publisher"], record["publisher_country"]) for record in records})
    isbns = [row[0] for row in rows]
    if len(set(isbns)) != len(rows) or not all(isbn13_valid(isbn) for isbn in isbns):
        raise ValueError("P6-08 catalogue contains duplicate or invalid ISBNs")
    return categories, publishers, rows


async def seed_catalog_data(db: AsyncSession, *, curated: bool = False) -> None:
    if curated:
        categories, publishers, books = curated_rows()
    else:
        categories, publishers = CATEGORIES, PUBLISHERS
        books = [(*row[:11], f"/assets/covers/{row[11]}.svg", row[12]) for row in BOOKS]
    isbns = [row[0] for row in books]
    document = CURATED_SEED_DOC if curated else SEED_DOC
    async with db.begin():
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('catalog-seed', 0))"))
        if curated:
            allowed = (await db.execute(text("""
                SELECT NOT EXISTS (SELECT 1 FROM books)
                    OR EXISTS (SELECT 1 FROM inventory_logs WHERE document_no=:doc AND actor_type='SYSTEM')
            """), {"doc": CURATED_SEED_DOC})).scalar_one()
            if not allowed:
                raise RuntimeError("P6-08 demo seed requires a new or previously seeded demo catalogue")
        cats = {n: await _id_by_slug(db, "categories", n, "description", d) for n, d in categories}
        pubs = {n: await _id_by_slug(db, "publishers", n, "country", c) for n, c in publishers}
        existing = {r[0] for r in (await db.execute(text("SELECT isbn13 FROM books WHERE isbn13 = ANY(:i)"), {"i": isbns})).all()}
        cache: dict[str, str] = {}
        created = []
        for (isbn, title, authors, cat, pub, year, pages, original, sale, stock, featured, cover, desc) in books:
            if isbn in existing:
                continue
            book_id = (await db.execute(text("""
                INSERT INTO books (isbn13, title, slug, category_id, publisher_id, publish_year, pages, original_price, sale_price,
                                   stock_quantity, cover_url, description, is_featured)
                VALUES (:isbn, :t, :slug, :c, :p, :y, :pg, :op, :sp, 0, :cover, :d, :f)
                ON CONFLICT (isbn13) DO NOTHING RETURNING id"""),
                {"isbn": isbn, "t": title, "slug": book_slug(title, isbn), "c": cats[cat], "p": pubs[pub], "y": year, "pg": pages,
                 "op": original, "sp": sale, "cover": cover, "d": desc, "f": featured})).scalar_one_or_none()
            if book_id is None:
                continue
            for pos, name in enumerate(authors, start=1):
                await db.execute(text("INSERT INTO book_authors (book_id, role, position, author_id) VALUES (:b, 'AUTHOR', :p, :a)"),
                                 {"b": book_id, "p": pos, "a": await _seed_author(db, name, cache, isbns)})
            if stock:
                await move(db, {"id": book_id, "stock_quantity": 0}, "RECEIPT", stock, stock, doc=document,
                           note="Tồn mở đầu cho bộ dữ liệu demo")
            created.append(book_id)
        await refresh_search_text(db, created)
    if created:
        log.info("catalog seed: %s demo books created", len(created))
