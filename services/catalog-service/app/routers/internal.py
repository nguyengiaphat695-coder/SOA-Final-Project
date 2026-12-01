import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.exceptions import AppException
from app.models import Book, InventoryLog
from app.schemas import (
    BookBatchBody,
    BookSnapshotView,
    InventoryOrderBody,
    InventoryReserveView,
    MessageView,
    ReservedBookItem,
)
from app.security import internal_caller, verify_internal_token

router = APIRouter(prefix="/internal", tags=["Internal Catalog & Inventory"], dependencies=[Depends(verify_internal_token)])


@router.post("/books/batch", response_model=list[BookSnapshotView], dependencies=[Depends(internal_caller("order-service"))])
async def get_books_batch(payload: BookBatchBody, db: AsyncSession = Depends(get_db)) -> list[BookSnapshotView]:
    res = await db.execute(select(Book).where(Book.id.in_(payload.book_ids)))
    books = list(res.scalars().all())
    return [
        BookSnapshotView(
            id=b.id,
            isbn=b.isbn,
            title=b.title,
            slug=b.slug,
            author=b.author,
            original_price=b.original_price,
            sale_price=b.sale_price,
            stock_quantity=b.stock_quantity,
            cover_url=b.cover_url,
            is_active=b.is_active,
        )
        for b in books
    ]


@router.post("/inventory/reserve", response_model=InventoryReserveView, dependencies=[Depends(internal_caller("order-service"))])
async def reserve_inventory(payload: InventoryOrderBody, db: AsyncSession = Depends(get_db)) -> InventoryReserveView:
    grouped: dict[uuid.UUID, int] = {}
    for item in payload.items:
        grouped[item.book_id] = grouped.get(item.book_id, 0) + item.quantity

    sorted_ids = sorted(grouped.keys(), key=lambda x: str(x))
    res = await db.execute(
        select(Book).where(Book.id.in_(sorted_ids)).order_by(Book.id.asc()).with_for_update()
    )
    books_by_id = {b.id: b for b in res.scalars().all()}

    reserved_items: list[ReservedBookItem] = []
    subtotal = 0
    total_quantity = 0

    for book_id in sorted_ids:
        requested_qty = grouped[book_id]
        book = books_by_id.get(book_id)
        if book is None:
            raise AppException(
                status.HTTP_404_NOT_FOUND,
                "BOOK_NOT_FOUND",
                f"Không tìm thấy sách với mã {book_id}",
                {"book_id": str(book_id)},
            )
        if not book.is_active:
            raise AppException(
                status.HTTP_409_CONFLICT,
                "BOOK_INACTIVE",
                f"Sách '{book.title}' hiện đã ngừng kinh doanh",
                {"book_id": str(book.id)},
            )
        if book.stock_quantity < requested_qty:
            raise AppException(
                status.HTTP_409_CONFLICT,
                "INSUFFICIENT_STOCK",
                f"Sách '{book.title}' chỉ còn {book.stock_quantity} cuốn trong kho",
                {
                    "book_id": str(book.id),
                    "title": book.title,
                    "available": book.stock_quantity,
                    "requested": requested_qty,
                },
            )

    for book_id in sorted_ids:
        requested_qty = grouped[book_id]
        book = books_by_id[book_id]
        before = book.stock_quantity
        after = before - requested_qty
        book.stock_quantity = after
        db.add(
            InventoryLog(
                book_id=book.id,
                reference_code=payload.order_code,
                change_amount=-requested_qty,
                action_type="RESERVE",
                stock_before=before,
                stock_after=after,
            )
        )
        line_total = book.sale_price * requested_qty
        subtotal += line_total
        total_quantity += requested_qty
        reserved_items.append(
            ReservedBookItem(
                book_id=book.id,
                title=book.title,
                isbn=book.isbn,
                cover_url=book.cover_url,
                unit_price=book.sale_price,
                quantity=requested_qty,
                line_total=line_total,
            )
        )

    await db.commit()
    return InventoryReserveView(
        order_code=payload.order_code,
        subtotal=subtotal,
        total_quantity=total_quantity,
        items=reserved_items,
    )


@router.post("/inventory/release", response_model=MessageView, dependencies=[Depends(internal_caller("order-service"))])
async def release_inventory(payload: InventoryOrderBody, db: AsyncSession = Depends(get_db)) -> MessageView:
    grouped: dict[uuid.UUID, int] = {}
    for item in payload.items:
        grouped[item.book_id] = grouped.get(item.book_id, 0) + item.quantity

    sorted_ids = sorted(grouped.keys(), key=lambda x: str(x))
    res = await db.execute(
        select(Book).where(Book.id.in_(sorted_ids)).order_by(Book.id.asc()).with_for_update()
    )
    books_by_id = {b.id: b for b in res.scalars().all()}

    already_released = (
        await db.execute(
            select(InventoryLog.id)
            .where(
                InventoryLog.reference_code == payload.order_code,
                InventoryLog.action_type == "RELEASE",
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if already_released is not None:
        return MessageView(message="Tồn kho của đơn hàng này đã được hoàn trả trước đó")

    for book_id in sorted_ids:
        book = books_by_id.get(book_id)
        if book is None:
            continue
        qty = grouped[book_id]
        before = book.stock_quantity
        after = before + qty
        book.stock_quantity = after
        db.add(
            InventoryLog(
                book_id=book.id,
                reference_code=payload.order_code,
                change_amount=qty,
                action_type="RELEASE",
                stock_before=before,
                stock_after=after,
            )
        )

    await db.commit()
    return MessageView(message="Đã hoàn trả tồn kho thành công")
