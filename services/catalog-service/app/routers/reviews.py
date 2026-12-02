"""UC15 and UC20. All review writes serialize on the corresponding book row."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import text
from typing_extensions import Annotated

from app.books import get_book_row
from app.config import get_settings
from app.database import get_db
from app.security import require_admin, require_customer
from bookstore_shared.contracts import S6_REVIEW_ELIGIBILITY
from bookstore_shared.errors import ApiError
from bookstore_shared.http_client import InternalClient

router = APIRouter(prefix="/api/v1", tags=["Reviews"])
admin_router = APIRouter(prefix="/api/v1/admin/reviews", tags=["Review moderation"],
                        dependencies=[Depends(require_admin)])
settings = get_settings()
order_client = InternalClient(settings.service_name, settings.internal_service_token)
PAGE_SIZE = 20
PUBLIC_COLUMNS = "reviewer_display_name,rating,comment,created_at,edited_at,true AS verified_purchase"
OWNER_COLUMNS = "id,rating,comment,status,created_at,edited_at"
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: int = Field(ge=1, le=5, strict=True)
    comment: str | None = Field(default=None, max_length=1000)


class HideBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason


class UnhideBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason | None = None


def short_name(name):
    parts = [part for part in name.split() if part.isalpha()]
    if not parts:
        return "Khách hàng"
    if len(parts) == 1:
        return f"{parts[0][0]}."
    short = " ".join([parts[0], *(f"{part[0]}." for part in parts[1:])])
    return short if len(short) <= 60 else f"{parts[0][0]}."


async def purchase_id(user_id, book_id):
    url = f"{settings.order_service_url.rstrip('/')}/internal/orders/review-eligibility?user_id={user_id}&book_id={book_id}"
    try:
        answer = await order_client.call(S6_REVIEW_ELIGIBILITY, "GET", url, upstream="Order")
        if answer.status_code == 200 and isinstance(answer.body, dict):
            if answer.body.get("eligible") is False:
                raise ApiError(403, "REVIEW_NOT_ELIGIBLE", "Bạn cần nhận sách trước khi đánh giá")
            if answer.body.get("eligible") is True:
                return UUID(answer.body["order_id"])
    except ApiError as exc:
        if exc.code == "REVIEW_NOT_ELIGIBLE":
            raise
    except (KeyError, ValueError, TypeError, AttributeError):
        pass
    raise ApiError(503, "ORDER_UNAVAILABLE", "Chưa kiểm tra được đơn hàng. Vui lòng thử lại")


async def lock_book(db, book_id):
    found = (await db.execute(text("SELECT id FROM books WHERE id=:id FOR UPDATE"), {"id": book_id})).scalar_one_or_none()
    if found is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")


async def refresh_book(db, book_id):
    await db.execute(text("""
        UPDATE books SET rating_count=s.n,rating_sum=s.total
        FROM (SELECT count(*) AS n,coalesce(sum(rating),0) AS total FROM reviews
              WHERE book_id=:book AND status='VISIBLE') s WHERE books.id=:book
    """), {"book": book_id})


async def locked_review(db, review_id, owner=None):
    args = {"id": review_id, "owner": owner}
    visible_to_caller = """id=:id AND status IN ('VISIBLE','HIDDEN')
                           AND (CAST(:owner AS uuid) IS NULL OR user_id=:owner)"""
    book_id = (await db.execute(text(f"SELECT book_id FROM reviews WHERE {visible_to_caller}"), args)).scalar_one_or_none()
    if book_id is not None:
        await lock_book(db, book_id)
        row = (await db.execute(text(f"SELECT book_id,status FROM reviews WHERE {visible_to_caller}"), args)).mappings().first()
        if row is not None:
            return row
    raise ApiError(404, "REVIEW_NOT_FOUND", "Đánh giá không tồn tại")


@router.get("/books/{book_id}/reviews")
async def public_reviews(book_id: str, page: int = Query(1, ge=1, le=100_000), db=Depends(get_db)):
    book = await get_book_row(db, book_id)
    if book is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
    rows = (await db.execute(text(f"""
        SELECT {PUBLIC_COLUMNS} FROM reviews WHERE book_id=:book AND status='VISIBLE'
        ORDER BY created_at DESC,id DESC LIMIT 21 OFFSET :offset
    """), {"book": book["id"], "offset": (page - 1) * PAGE_SIZE})).mappings().all()
    return {"items": [dict(row) for row in rows[:PAGE_SIZE]], "page": page, "has_more": len(rows) > PAGE_SIZE}


@router.get("/books/{book_id}/reviews/me")
async def my_review(book_id: UUID, customer=Depends(require_customer), db=Depends(get_db)):
    row = (await db.execute(text(f"""
        SELECT {OWNER_COLUMNS} FROM reviews WHERE book_id=:book AND user_id=:user AND status IN ('VISIBLE','HIDDEN')
    """), {"book": book_id, "user": customer.user_id})).mappings().first()
    return {"review": dict(row) if row else None}


@router.post("/books/{book_id}/reviews", status_code=201)
async def create(book_id: UUID, body: ReviewBody, customer=Depends(require_customer), db=Depends(get_db)):
    if not customer.email_verified:
        raise ApiError(403, "EMAIL_NOT_VERIFIED", "Vui lòng xác minh email để đánh giá")
    # Hold no Catalog rows while asking Order. A fresh S6 result is required for each creation.
    order_id = await purchase_id(customer.user_id, book_id)
    async with db.begin():
        await lock_book(db, book_id)
        row = (await db.execute(text(f"""
            INSERT INTO reviews (book_id,user_id,order_id,reviewer_display_name,rating,comment)
            VALUES (:book,:user,:order,:name,:rating,:comment)
            ON CONFLICT (user_id,book_id) WHERE status IN ('VISIBLE','HIDDEN') DO NOTHING
            RETURNING {OWNER_COLUMNS}
        """), {"book": book_id, "user": customer.user_id, "order": order_id,
               "name": short_name(customer.display_name), **body.model_dump()})).mappings().first()
        if row is None:
            raise ApiError(409, "REVIEW_EXISTS", "Bạn đã đánh giá sách này. Hãy sửa đánh giá hiện có")
        await refresh_book(db, book_id)
        return dict(row)


@router.put("/reviews/{review_id}")
async def edit(review_id: UUID, body: ReviewBody, customer=Depends(require_customer), db=Depends(get_db)):
    async with db.begin():
        before = await locked_review(db, review_id, customer.user_id)
        row = (await db.execute(text(f"""
            UPDATE reviews SET rating=:rating,comment=:comment,edited_at=clock_timestamp(),updated_at=clock_timestamp()
            WHERE id=:id RETURNING {OWNER_COLUMNS}
        """), {"id": review_id, **body.model_dump()})).mappings().one()
        if before["status"] == "VISIBLE":
            await refresh_book(db, before["book_id"])
        return dict(row)


@router.delete("/reviews/{review_id}", status_code=204)
async def remove(review_id: UUID, customer=Depends(require_customer), db=Depends(get_db)):
    async with db.begin():
        row = await locked_review(db, review_id, customer.user_id)
        if row["status"] == "HIDDEN":
            raise ApiError(409, "REVIEW_HIDDEN", "Đánh giá bị ẩn không thể xóa")
        await db.execute(text("""
            UPDATE reviews SET status='DELETED',deleted_at=clock_timestamp(),updated_at=clock_timestamp() WHERE id=:id
        """), {"id": review_id})
        await refresh_book(db, row["book_id"])
    return Response(status_code=204)


@admin_router.get("")
async def admin_reviews(book_id: UUID | None = None, rating: int | None = Query(None, ge=1, le=5),
                        status: Literal["VISIBLE", "HIDDEN", "DELETED"] | None = None,
                        page: int = Query(1, ge=1, le=100_000), db=Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT r.id,r.book_id,b.title AS book_title,r.reviewer_display_name,r.rating,r.comment,r.status,
               r.created_at,r.edited_at
        FROM reviews r JOIN books b ON b.id=r.book_id
        WHERE (CAST(:book AS uuid) IS NULL OR r.book_id=:book)
          AND (CAST(:rating AS integer) IS NULL OR r.rating=:rating)
          AND (CAST(:status AS text) IS NULL OR r.status=:status)
        ORDER BY r.created_at DESC,r.id DESC LIMIT 21 OFFSET :offset
    """), {"book": book_id, "rating": rating, "status": status, "offset": (page - 1) * PAGE_SIZE})).mappings().all()
    return {"items": [dict(row) for row in rows[:PAGE_SIZE]], "page": page, "has_more": len(rows) > PAGE_SIZE}


@admin_router.get("/{review_id}/moderations")
async def history(review_id: UUID, db=Depends(get_db)):
    if (await db.execute(text("SELECT id FROM reviews WHERE id=:id"), {"id": review_id})).scalar_one_or_none() is None:
        raise ApiError(404, "REVIEW_NOT_FOUND", "Đánh giá không tồn tại")
    rows = (await db.execute(text("""
        SELECT action,reason,admin_id,created_at FROM review_moderations
        WHERE review_id=:id ORDER BY created_at,id
    """), {"id": review_id})).mappings().all()
    return {"items": [dict(row) for row in rows]}


async def moderate(db, review_id, actor, reason, *, hide):
    previous, target, action = ("VISIBLE", "HIDDEN", "HIDE") if hide else ("HIDDEN", "VISIBLE", "UNHIDE")
    async with db.begin():
        row = await locked_review(db, review_id)
        if row["status"] != previous:
            raise ApiError(409, "INVALID_REVIEW_STATE", "Trạng thái đánh giá đã thay đổi")
        await db.execute(text("UPDATE reviews SET status=:target,updated_at=clock_timestamp() WHERE id=:id"),
                         {"id": review_id, "target": target})
        await db.execute(text("""
            INSERT INTO review_moderations (review_id,action,reason,admin_id,created_at)
            VALUES (:id,:action,:reason,:actor,clock_timestamp())
        """), {"id": review_id, "action": action, "reason": reason, "actor": actor})
        await refresh_book(db, row["book_id"])
    return {"id": review_id, "status": target}


@admin_router.post("/{review_id}/hide")
async def hide_review(review_id: UUID, body: HideBody, admin=Depends(require_admin), db=Depends(get_db)):
    return await moderate(db, review_id, admin.user_id, body.reason, hide=True)


@admin_router.post("/{review_id}/unhide")
async def unhide_review(review_id: UUID, body: UnhideBody | None = None, admin=Depends(require_admin), db=Depends(get_db)):
    return await moderate(db, review_id, admin.user_id, body.reason if body else None, hide=False)
