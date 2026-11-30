import hashlib
import json
import math
import secrets
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.clients import (
    calculate_shipping_fee,
    cancel_payment_by_order,
    cancel_shipment_by_order,
    create_payment,
    create_shipment,
    release_inventory,
    reserve_inventory,
    try_get_tracking_code,
)
from app.database import get_db
from app.exceptions import AppException
from app.models import Cart, CartItem, IdempotencyKey, Order, OrderItem
from app.schemas import (
    CancelOrderBody,
    OrderCreateBody,
    OrderDetailView,
    OrderItemView,
    OrderListView,
    ShippingAddressInput,
)
from app.security import TokenUser, get_current_user

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])


def to_order_detail_view(
    order: Order,
    payment_url: str | None = None,
    tracking_code: str | None = None,
) -> OrderDetailView:
    return OrderDetailView(
        id=order.id,
        order_code=order.order_code,
        user_id=order.user_id,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        subtotal=order.subtotal,
        shipping_fee=order.shipping_fee,
        total_amount=order.total_amount,
        shipping_address=ShippingAddressInput(
            recipient_name=order.recipient_name,
            recipient_phone=order.recipient_phone,
            province=order.province,
            district=order.district,
            ward=order.ward,
            street_address=order.street_address,
        ),
        items=[OrderItemView.model_validate(item) for item in order.items],
        payment_url=payment_url,
        tracking_code=tracking_code,
        cancel_reason=order.cancel_reason,
        created_at=order.created_at,
    )


def build_request_hash(payload: OrderCreateBody) -> str:
    canonical = json.dumps(payload.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def safe_release_inventory(order_code: str, items: list[dict]) -> None:
    try:
        await release_inventory(order_code, items)
    except Exception:
        pass


async def safe_cancel_payment(order_id: uuid.UUID) -> None:
    try:
        await cancel_payment_by_order(order_id)
    except Exception:
        pass


async def safe_cancel_shipment(order_id: uuid.UUID) -> None:
    try:
        await cancel_shipment_by_order(order_id)
    except Exception:
        pass


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(
    request: Request,
    payload: OrderCreateBody,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    if not idempotency_key or len(idempotency_key.strip()) < 8 or len(idempotency_key.strip()) > 128:
        raise AppException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "INVALID_IDEMPOTENCY_KEY",
            "Header Idempotency-Key là bắt buộc và có độ dài từ 8 đến 128 ký tự",
        )

    clean_key = idempotency_key.strip()
    req_hash = build_request_hash(payload)

    existing_res = await db.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == current_user.id,
            IdempotencyKey.idempotency_key == clean_key,
        )
    )
    idem = existing_res.scalar_one_or_none()
    if idem is not None:
        if idem.status == "COMPLETED":
            if idem.request_hash != req_hash:
                raise AppException(
                    status.HTTP_409_CONFLICT,
                    "IDEMPOTENCY_CONFLICT",
                    "Idempotency-Key đã được sử dụng với dữ liệu đặt hàng khác",
                )
            return JSONResponse(status_code=status.HTTP_200_OK, content=idem.response_body)
        if idem.status == "IN_PROGRESS":
            raise AppException(
                status.HTTP_409_CONFLICT,
                "ORDER_IN_PROGRESS",
                "Yêu cầu đặt hàng với Idempotency-Key này đang được xử lý",
            )
        idem.status = "IN_PROGRESS"
        idem.request_hash = req_hash
        await db.commit()
        idem_id = idem.id
    else:
        idem_id = uuid.uuid4()
        idem = IdempotencyKey(
            id=idem_id,
            user_id=current_user.id,
            idempotency_key=clean_key,
            request_hash=req_hash,
            status="IN_PROGRESS",
        )
        db.add(idem)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise AppException(
                status.HTTP_409_CONFLICT,
                "ORDER_IN_PROGRESS",
                "Yêu cầu đặt hàng trùng lặp đang được xử lý",
            )

    reserved_payload_items: list[dict] = []
    inventory_reserved = False
    payment_created = False
    shipment_created = False
    order_code = f"BK3P-{datetime.now(timezone.utc).strftime('%y%m%d')}-{secrets.token_hex(3).upper()}"
    order_id = uuid.uuid4()

    try:
        cart_res = await db.execute(
            select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == current_user.id)
        )
        cart = cart_res.scalar_one_or_none()
        if cart is None or not cart.items:
            raise AppException(status.HTTP_400_BAD_REQUEST, "EMPTY_CART", "Giỏ hàng đang trống")

        reserved_payload_items = [
            {"book_id": str(item.book_id), "quantity": item.quantity}
            for item in cart.items
        ]

        reserve_data = await reserve_inventory(order_code, reserved_payload_items)
        inventory_reserved = True

        subtotal = int(reserve_data["subtotal"])
        total_quantity = int(reserve_data["total_quantity"])

        shipping_quote = await calculate_shipping_fee(
            payload.shipping_address.province,
            total_quantity,
            subtotal,
        )
        shipping_fee = int(shipping_quote["shipping_fee"])
        total_amount = subtotal + shipping_fee

        initial_status = "PENDING_PAYMENT" if payload.payment_method == "VNPAY" else "CONFIRMED"
        order = Order(
            id=order_id,
            order_code=order_code,
            user_id=current_user.id,
            status=initial_status,
            payment_method=payload.payment_method,
            payment_status="UNPAID",
            subtotal=subtotal,
            shipping_fee=shipping_fee,
            total_amount=total_amount,
            recipient_name=payload.shipping_address.recipient_name.strip(),
            recipient_phone=payload.shipping_address.recipient_phone.strip(),
            province=payload.shipping_address.province.strip(),
            district=payload.shipping_address.district.strip(),
            ward=payload.shipping_address.ward.strip(),
            street_address=payload.shipping_address.street_address.strip(),
            inventory_released=False,
        )
        db.add(order)

        for r_item in reserve_data["items"]:
            db.add(
                OrderItem(
                    order_id=order_id,
                    book_id=uuid.UUID(r_item["book_id"]),
                    book_title_snapshot=r_item["title"],
                    book_isbn_snapshot=r_item["isbn"],
                    book_cover_snapshot=r_item["cover_url"],
                    unit_price=int(r_item["unit_price"]),
                    quantity=int(r_item["quantity"]),
                    line_total=int(r_item["line_total"]),
                )
            )
        await db.flush()

        client_ip = request.headers.get("X-Real-IP") or (request.client.host if request.client else "127.0.0.1")
        payment_idem_key = f"{clean_key}:{order_id}"
        if len(payment_idem_key) > 128:
            payment_idem_key = hashlib.sha256(payment_idem_key.encode("utf-8")).hexdigest()

        payment_res = await create_payment(
            {
                "order_id": str(order_id),
                "order_code": order_code,
                "user_id": str(current_user.id),
                "method": payload.payment_method,
                "amount": total_amount,
                "idempotency_key": payment_idem_key,
                "client_ip": client_ip,
            }
        )
        payment_created = True
        payment_url = payment_res.get("payment_url")
        tracking_code = None

        if payload.payment_method == "COD":
            full_addr = (
                f"{order.street_address}, {order.ward}, "
                f"{order.district}, {order.province}"
            )
            shipment_res = await create_shipment(
                {
                    "order_id": str(order_id),
                    "order_code": order_code,
                    "user_id": str(current_user.id),
                    "recipient_name": order.recipient_name,
                    "recipient_phone": order.recipient_phone,
                    "province": order.province,
                    "full_address": full_addr,
                    "item_count": total_quantity,
                    "subtotal": subtotal,
                    "shipping_fee": shipping_fee,
                }
            )
            shipment_created = True
            tracking_code = shipment_res.get("tracking_code")

        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        await db.flush()

        order_loaded_res = await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .execution_options(populate_existing=True)
        )
        order_loaded = order_loaded_res.scalar_one()
        view_obj = to_order_detail_view(order_loaded, payment_url=payment_url, tracking_code=tracking_code)
        response_payload = view_obj.model_dump(mode="json")

        idem_row = (await db.execute(select(IdempotencyKey).where(IdempotencyKey.id == idem_id))).scalar_one()
        idem_row.status = "COMPLETED"
        idem_row.order_id = order_id
        idem_row.response_status = status.HTTP_201_CREATED
        idem_row.response_body = response_payload

        await db.commit()
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=response_payload)
    except Exception:
        await db.rollback()
        if shipment_created:
            await safe_cancel_shipment(order_id)
        if payment_created:
            await safe_cancel_payment(order_id)
        if inventory_reserved and reserved_payload_items:
            await safe_release_inventory(order_code, reserved_payload_items)
        idem_fail = (await db.execute(select(IdempotencyKey).where(IdempotencyKey.id == idem_id))).scalar_one_or_none()
        if idem_fail is not None and idem_fail.status == "IN_PROGRESS":
            idem_fail.status = "FAILED"
            await db.commit()
        raise


@router.get("", response_model=OrderListView)
async def list_my_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderListView:
    stmt = select(Order).options(selectinload(Order.items)).where(Order.user_id == current_user.id)
    count_stmt = select(func.count(Order.id)).where(Order.user_id == current_user.id)

    if status_filter:
        normalized_status = status_filter.strip().upper()
        stmt = stmt.where(Order.status == normalized_status)
        count_stmt = count_stmt.where(Order.status == normalized_status)

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    stmt = stmt.order_by(Order.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    orders = list((await db.execute(stmt)).scalars().all())
    return OrderListView(
        items=[to_order_detail_view(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{order_id}", response_model=OrderDetailView)
async def get_order_detail(
    order_id: uuid.UUID,
    request: Request,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderDetailView:
    res = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
    )
    order = res.scalar_one_or_none()
    if order is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")
    if current_user.role != "admin" and order.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền xem đơn hàng này")

    tracking_code = await try_get_tracking_code(order.id, request.headers.get("Authorization"))
    return to_order_detail_view(order, tracking_code=tracking_code)


@router.post("/{order_id}/cancel", response_model=OrderDetailView)
async def cancel_order(
    order_id: uuid.UUID,
    payload: CancelOrderBody,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderDetailView:
    res = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id).with_for_update()
    )
    order = res.scalar_one_or_none()
    if order is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")
    if current_user.role != "admin" and order.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền hủy đơn hàng này")

    if order.status == "CANCELLED":
        raise AppException(status.HTTP_409_CONFLICT, "ALREADY_CANCELLED", "Đơn hàng đã được hủy trước đó")
    if order.status in {"PROCESSING", "SHIPPING", "DELIVERED"}:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "CANNOT_CANCEL_ORDER",
            f"Không thể hủy đơn hàng đang ở trạng thái '{order.status}'",
        )
    if order.payment_method == "VNPAY" and order.payment_status == "PAID":
        raise AppException(
            status.HTTP_409_CONFLICT,
            "CANNOT_CANCEL_PAID_VNPAY",
            "Đơn hàng VNPay đã thanh toán không hỗ trợ tự hủy trực tuyến",
        )

    if not order.inventory_released:
        release_items = [
            {"book_id": str(item.book_id), "quantity": item.quantity}
            for item in order.items
        ]
        await release_inventory(order.order_code, release_items)

    order.status = "CANCELLED"
    order.inventory_released = True
    order.cancel_reason = payload.reason.strip()
    if order.payment_status == "UNPAID":
        order.payment_status = "CANCELLED"

    await db.commit()
    order_reloaded = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()

    await safe_cancel_shipment(order_reloaded.id)
    await safe_cancel_payment(order_reloaded.id)
    return to_order_detail_view(order_reloaded)
