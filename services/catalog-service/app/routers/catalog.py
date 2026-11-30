import math
import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.exceptions import AppException
from app.models import Book, Category, InventoryLog, Publisher
from app.schemas import (
    BookCreateBody,
    BookListView,
    BookUpdateBody,
    BookView,
    CategoryBody,
    CategoryView,
    InventoryAdjustBody,
    MessageView,
    PublisherBody,
    PublisherView,
)
from app.security import TokenUser, require_admin
from app.utils import slugify_vi

router = APIRouter(prefix="/api/v1", tags=["Catalog & Inventory"])


def to_book_view(book: Book) -> BookView:
    discount = 0
    if book.original_price > 0 and book.sale_price < book.original_price:
        discount = round((book.original_price - book.sale_price) * 100 / book.original_price)
    return BookView(
        id=book.id,
        isbn=book.isbn,
        title=book.title,
        slug=book.slug,
        author=book.author,
        category_id=book.category_id,
        category_name=book.category.name if book.category else "",
        publisher_id=book.publisher_id,
        publisher_name=book.publisher.name if book.publisher else "",
        publish_year=book.publish_year,
        pages=book.pages,
        weight_grams=book.weight_grams,
        original_price=book.original_price,
        sale_price=book.sale_price,
        discount_percent=discount,
        stock_quantity=book.stock_quantity,
        cover_url=book.cover_url,
        description=book.description,
        is_featured=book.is_featured,
        is_active=book.is_active,
        created_at=book.created_at,
    )


@router.get("/categories", response_model=list[CategoryView])
async def list_categories(db: AsyncSession = Depends(get_db)) -> list[Category]:
    res = await db.execute(select(Category).order_by(Category.name.asc()))
    return list(res.scalars().all())


@router.post("/categories", response_model=CategoryView, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Category:
    slug = slugify_vi(payload.name)
    exists = await db.execute(select(Category).where(or_(Category.name == payload.name.strip(), Category.slug == slug)))
    if exists.scalar_one_or_none() is not None:
        raise AppException(status.HTTP_409_CONFLICT, "CATEGORY_EXISTS", "Thể loại đã tồn tại")
    category = Category(name=payload.name.strip(), slug=slug, description=payload.description)
    db.add(category)
    await db.commit()
    await db.refresh(category)
    return category


@router.get("/publishers", response_model=list[PublisherView])
async def list_publishers(db: AsyncSession = Depends(get_db)) -> list[Publisher]:
    res = await db.execute(select(Publisher).order_by(Publisher.name.asc()))
    return list(res.scalars().all())


@router.post("/publishers", response_model=PublisherView, status_code=status.HTTP_201_CREATED)
async def create_publisher(
    payload: PublisherBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Publisher:
    slug = slugify_vi(payload.name)
    exists = await db.execute(select(Publisher).where(or_(Publisher.name == payload.name.strip(), Publisher.slug == slug)))
    if exists.scalar_one_or_none() is not None:
        raise AppException(status.HTTP_409_CONFLICT, "PUBLISHER_EXISTS", "Nhà xuất bản đã tồn tại")
    publisher = Publisher(name=payload.name.strip(), slug=slug, country=payload.country.strip())
    db.add(publisher)
    await db.commit()
    await db.refresh(publisher)
    return publisher


@router.get("/books", response_model=BookListView)
async def list_books(
    q: str | None = Query(default=None),
    category_id: uuid.UUID | None = Query(default=None),
    publisher_id: uuid.UUID | None = Query(default=None),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    featured: bool | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> BookListView:
    stmt = select(Book).options(selectinload(Book.category), selectinload(Book.publisher))
    count_stmt = select(func.count(Book.id))

    filters = []
    if not include_inactive:
        filters.append(Book.is_active.is_(True))
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(Book.title.ilike(pattern), Book.author.ilike(pattern), Book.isbn.ilike(pattern)))
    if category_id is not None:
        filters.append(Book.category_id == category_id)
    if publisher_id is not None:
        filters.append(Book.publisher_id == publisher_id)
    if min_price is not None:
        filters.append(Book.sale_price >= min_price)
    if max_price is not None:
        filters.append(Book.sale_price <= max_price)
    if featured is not None:
        filters.append(Book.is_featured == featured)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    if sort == "price_asc":
        stmt = stmt.order_by(Book.sale_price.asc(), Book.created_at.desc())
    elif sort == "price_desc":
        stmt = stmt.order_by(Book.sale_price.desc(), Book.created_at.desc())
    elif sort == "discount_desc":
        stmt = stmt.order_by((Book.original_price - Book.sale_price).desc(), Book.created_at.desc())
    else:
        stmt = stmt.order_by(Book.is_featured.desc(), Book.created_at.desc())

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    books = list((await db.execute(stmt)).scalars().all())
    return BookListView(
        items=[to_book_view(b) for b in books],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/books/{book_id}", response_model=BookView)
async def get_book(book_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> BookView:
    res = await db.execute(
        select(Book)
        .options(selectinload(Book.category), selectinload(Book.publisher))
        .where(Book.id == book_id)
    )
    book = res.scalar_one_or_none()
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy đầu sách")
    return to_book_view(book)


@router.post("/books", response_model=BookView, status_code=status.HTTP_201_CREATED)
async def create_book(
    payload: BookCreateBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> BookView:
    cat = (await db.execute(select(Category).where(Category.id == payload.category_id))).scalar_one_or_none()
    if cat is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "CATEGORY_NOT_FOUND", "Thể loại không tồn tại")

    pub = (await db.execute(select(Publisher).where(Publisher.id == payload.publisher_id))).scalar_one_or_none()
    if pub is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PUBLISHER_NOT_FOUND", "Nhà xuất bản không tồn tại")

    slug = slugify_vi(payload.title)
    dup = (
        await db.execute(
            select(Book).where(or_(Book.isbn == payload.isbn.strip(), Book.slug == slug))
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise AppException(status.HTTP_409_CONFLICT, "BOOK_CONFLICT", "Mã ISBN hoặc tên sách (slug) đã tồn tại")

    book = Book(
        isbn=payload.isbn.strip(),
        title=payload.title.strip(),
        slug=slug,
        author=payload.author.strip(),
        category_id=payload.category_id,
        publisher_id=payload.publisher_id,
        publish_year=payload.publish_year,
        pages=payload.pages,
        weight_grams=payload.weight_grams,
        original_price=payload.original_price,
        sale_price=payload.sale_price,
        stock_quantity=payload.stock_quantity,
        cover_url=payload.cover_url.strip(),
        description=payload.description,
        is_featured=payload.is_featured,
        is_active=True,
    )
    db.add(book)
    await db.flush()

    if payload.stock_quantity > 0:
        db.add(
            InventoryLog(
                book_id=book.id,
                reference_code="INIT_BOOK",
                change_amount=payload.stock_quantity,
                action_type="ADMIN_ADJUST",
                stock_before=0,
                stock_after=payload.stock_quantity,
            )
        )

    await db.commit()
    return await get_book(book.id, db)


@router.put("/books/{book_id}", response_model=BookView)
async def update_book(
    book_id: uuid.UUID,
    payload: BookUpdateBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> BookView:
    res = await db.execute(select(Book).where(Book.id == book_id))
    book = res.scalar_one_or_none()
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy đầu sách")

    data = payload.model_dump(exclude_unset=True)
    new_original = data.get("original_price", book.original_price)
    new_sale = data.get("sale_price", book.sale_price)
    if new_sale > new_original:
        raise AppException(status.HTTP_422_UNPROCESSABLE_ENTITY, "INVALID_PRICE", "Giá bán không được lớn hơn giá gốc")

    if "category_id" in data:
        cat = (await db.execute(select(Category).where(Category.id == data["category_id"]))).scalar_one_or_none()
        if cat is None:
            raise AppException(status.HTTP_404_NOT_FOUND, "CATEGORY_NOT_FOUND", "Thể loại không tồn tại")

    if "publisher_id" in data:
        pub = (await db.execute(select(Publisher).where(Publisher.id == data["publisher_id"]))).scalar_one_or_none()
        if pub is None:
            raise AppException(status.HTTP_404_NOT_FOUND, "PUBLISHER_NOT_FOUND", "Nhà xuất bản không tồn tại")

    if "isbn" in data:
        dup_isbn = (
            await db.execute(select(Book).where(Book.isbn == data["isbn"].strip(), Book.id != book_id))
        ).scalar_one_or_none()
        if dup_isbn is not None:
            raise AppException(status.HTTP_409_CONFLICT, "ISBN_EXISTS", "Mã ISBN đã được sử dụng cho sách khác")
        book.isbn = data["isbn"].strip()
        del data["isbn"]

    if "title" in data:
        new_title = data["title"].strip()
        new_slug = slugify_vi(new_title)
        dup_slug = (
            await db.execute(select(Book).where(Book.slug == new_slug, Book.id != book_id))
        ).scalar_one_or_none()
        if dup_slug is not None:
            raise AppException(status.HTTP_409_CONFLICT, "TITLE_CONFLICT", "Tên sách tạo slug bị trùng với sách khác")
        book.title = new_title
        book.slug = new_slug
        del data["title"]

    if "stock_quantity" in data and data["stock_quantity"] != book.stock_quantity:
        before = book.stock_quantity
        after = data["stock_quantity"]
        db.add(
            InventoryLog(
                book_id=book.id,
                reference_code="ADMIN_UPDATE",
                change_amount=after - before,
                action_type="ADMIN_ADJUST",
                stock_before=before,
                stock_after=after,
            )
        )

    for field, value in data.items():
        setattr(book, field, value)

    await db.commit()
    return await get_book(book_id, db)


@router.patch("/books/{book_id}/inventory", response_model=BookView)
async def adjust_inventory(
    book_id: uuid.UUID,
    payload: InventoryAdjustBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> BookView:
    res = await db.execute(select(Book).where(Book.id == book_id).with_for_update())
    book = res.scalar_one_or_none()
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy đầu sách")

    before = book.stock_quantity
    after = payload.stock_quantity if payload.stock_quantity is not None else before + int(payload.delta or 0)
    if after < 0:
        raise AppException(status.HTTP_422_UNPROCESSABLE_ENTITY, "INVALID_STOCK", "Tồn kho sau điều chỉnh không thể âm")

    book.stock_quantity = after
    db.add(
        InventoryLog(
            book_id=book.id,
            reference_code=payload.reason or "ADMIN_ADJUST",
            change_amount=after - before,
            action_type="ADMIN_ADJUST",
            stock_before=before,
            stock_after=after,
        )
    )
    await db.commit()
    return await get_book(book_id, db)


@router.delete("/books/{book_id}", response_model=MessageView)
async def delete_book(
    book_id: uuid.UUID,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageView:
    res = await db.execute(select(Book).where(Book.id == book_id))
    book = res.scalar_one_or_none()
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy đầu sách")
    book.is_active = False
    await db.commit()
    return MessageView(message="Đã ngừng kinh doanh đầu sách")
