import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.clients import fetch_books_batch
from app.database import get_db
from app.exceptions import AppException
from app.models import Cart, CartItem
from app.schemas import CartAddItemBody, CartItemView, CartUpdateItemBody, CartView, MessageView
from app.security import TokenUser, get_current_user

router = APIRouter(prefix="/api/v1/cart", tags=["Cart"])


async def get_or_create_cart(user_id: uuid.UUID, db: AsyncSession) -> Cart:
    res = await db.execute(
        select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user_id)
    )
    cart = res.scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        await db.flush()
        res = await db.execute(
            select(Cart).options(selectinload(Cart.items)).where(Cart.id == cart.id)
        )
        cart = res.scalar_one()
    return cart


async def build_cart_view(cart: Cart) -> CartView:
    if not cart.items:
        return CartView(items=[], total_items=0, subtotal=0)

    books_map = await fetch_books_batch([item.book_id for item in cart.items])
    view_items: list[CartItemView] = []
    total_items = 0
    subtotal = 0

    for item in cart.items:
        book = books_map.get(item.book_id)
        if book is None or not book.get("is_active", False):
            continue
        unit_price = int(book["sale_price"])
        line_total = unit_price * item.quantity
        total_items += item.quantity
        subtotal += line_total
        view_items.append(
            CartItemView(
                book_id=item.book_id,
                title=book["title"],
                cover_url=book["cover_url"],
                unit_price=unit_price,
                stock_quantity=int(book["stock_quantity"]),
                quantity=item.quantity,
                line_total=line_total,
            )
        )

    return CartView(items=view_items, total_items=total_items, subtotal=subtotal)


@router.get("", response_model=CartView)
async def get_cart(
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    cart = await get_or_create_cart(current_user.id, db)
    await db.commit()
    return await build_cart_view(cart)


@router.post("/items", response_model=CartView)
async def add_cart_item(
    payload: CartAddItemBody,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    books_map = await fetch_books_batch([payload.book_id])
    book = books_map.get(payload.book_id)
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy sách")
    if not book.get("is_active", False):
        raise AppException(status.HTTP_409_CONFLICT, "BOOK_INACTIVE", "Sách này hiện đã ngừng kinh doanh")

    cart = await get_or_create_cart(current_user.id, db)
    existing_item = next((i for i in cart.items if i.book_id == payload.book_id), None)
    new_qty = payload.quantity + (existing_item.quantity if existing_item else 0)
    stock = int(book["stock_quantity"])

    if new_qty > stock:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_STOCK",
            f"Sách '{book['title']}' chỉ còn {stock} cuốn trong kho",
            {"available": stock, "requested": new_qty},
        )

    if existing_item is not None:
        existing_item.quantity = new_qty
    else:
        db.add(CartItem(cart_id=cart.id, book_id=payload.book_id, quantity=payload.quantity))

    await db.commit()
    db.expire_all()
    refreshed = await get_or_create_cart(current_user.id, db)
    return await build_cart_view(refreshed)


@router.put("/items/{book_id}", response_model=CartView)
async def update_cart_item(
    book_id: uuid.UUID,
    payload: CartUpdateItemBody,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    books_map = await fetch_books_batch([book_id])
    book = books_map.get(book_id)
    if book is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "BOOK_NOT_FOUND", "Không tìm thấy sách")
    if not book.get("is_active", False):
        raise AppException(status.HTTP_409_CONFLICT, "BOOK_INACTIVE", "Sách này hiện đã ngừng kinh doanh")

    stock = int(book["stock_quantity"])
    if payload.quantity > stock:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_STOCK",
            f"Sách '{book['title']}' chỉ còn {stock} cuốn trong kho",
            {"available": stock, "requested": payload.quantity},
        )

    cart = await get_or_create_cart(current_user.id, db)
    target_item = next((i for i in cart.items if i.book_id == book_id), None)
    if target_item is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "CART_ITEM_NOT_FOUND", "Sách chưa có trong giỏ hàng")

    target_item.quantity = payload.quantity
    await db.commit()
    db.expire_all()
    refreshed = await get_or_create_cart(current_user.id, db)
    return await build_cart_view(refreshed)


@router.delete("/items/{book_id}", response_model=CartView)
async def delete_cart_item(
    book_id: uuid.UUID,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    cart = await get_or_create_cart(current_user.id, db)
    target_item = next((i for i in cart.items if i.book_id == book_id), None)
    if target_item is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "CART_ITEM_NOT_FOUND", "Sách chưa có trong giỏ hàng")

    await db.delete(target_item)
    await db.commit()
    db.expire_all()
    refreshed = await get_or_create_cart(current_user.id, db)
    return await build_cart_view(refreshed)


@router.delete("", response_model=MessageView)
async def clear_cart(
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageView:
    cart = await get_or_create_cart(current_user.id, db)
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    await db.commit()
    return MessageView(message="Đã làm trống giỏ hàng")
