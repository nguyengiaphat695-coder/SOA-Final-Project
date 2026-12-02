"""UC06: profile and address book (BR-AUTH-12).

Every mutation of the address book locks the owner's users row first, so the limit of 10 and "exactly one default"
are decided by one transaction at a time; the partial unique index uq_addresses_one_default is the database backstop.
Another user's address answers 404 (INV-A-02: do not reveal that it exists).
`address_version` is updated_at, which every change sets with clock_timestamp() (used by the checkout snapshot S9).
"""
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import AddressBody, AddressView, UpdateProfileBody, UserView
from app.security import UserRow, get_current_user, load_user
from bookstore_shared.administrative_units import canonical_pair
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1/users", tags=["Users"])
MAX_ADDRESSES = 10
ADDRESS_COLUMNS = ("id, recipient_name, recipient_phone, province, ward, street_address, legacy_district, is_default, "
                   "updated_at, created_at")


def address_view(row) -> dict:
    (id_, name, phone, province, ward, street, legacy_district, is_default, updated_at, created_at) = row
    return {"id": id_, "recipient_name": name, "recipient_phone": phone, "province": province, "ward": ward,
            "street_address": street, "legacy_district": legacy_district, "is_default": is_default,
            "address_version": updated_at.isoformat(), "created_at": created_at}


async def _get_address(db: AsyncSession, user_id, address_id):
    row = (await db.execute(text(f"SELECT {ADDRESS_COLUMNS} FROM addresses WHERE id = :a AND user_id = :u"),
                            {"a": str(address_id), "u": str(user_id)})).first()
    if row is None:
        raise ApiError(404, "ADDRESS_NOT_FOUND", "Địa chỉ không tồn tại")
    return row


async def _clear_default(db: AsyncSession, user_id, except_id=None) -> None:
    await db.execute(text("""UPDATE addresses SET is_default = false, updated_at = clock_timestamp()
                              WHERE user_id = :u AND is_default AND id IS DISTINCT FROM CAST(:a AS uuid)"""),
                     {"u": str(user_id), "a": str(except_id) if except_id else None})


@router.get("/me", response_model=UserView)
async def get_me(current: UserRow = Depends(get_current_user)) -> dict:
    return current.view()


@router.put("/me", response_model=UserView)
async def update_me(body: UpdateProfileBody, current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    """Full name and phone only; an `email` field in the body is ignored (BR-AUTH-11, AC-AUTH-08)."""
    async with db.begin():
        await db.execute(text("""UPDATE users SET full_name = :n, phone = :p, updated_at = clock_timestamp() WHERE id = :u"""),
                         {"n": body.full_name.strip(), "p": body.phone, "u": str(current.id)})
        user = await load_user(db, current.id)
    return user.view()


@router.get("/me/addresses", response_model=list[AddressView])
async def list_addresses(current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(text(f"""SELECT {ADDRESS_COLUMNS} FROM addresses WHERE user_id = :u
                                      ORDER BY is_default DESC, created_at DESC, id"""), {"u": str(current.id)})).all()
    return [address_view(r) for r in rows]


def address_units(body: AddressBody) -> tuple[str, str]:
    units = canonical_pair(body.province, body.ward)
    if units is None:
        raise ApiError(422, "ADDRESS_UNIT_MISMATCH", "Hãy chọn phường, xã hoặc đặc khu thuộc tỉnh/thành phố đã chọn")
    return units


@router.post("/me/addresses", response_model=AddressView, status_code=status.HTTP_201_CREATED)
async def create_address(body: AddressBody, current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    province, ward = address_units(body)
    async with db.begin():
        await load_user(db, current.id, lock=True)
        count, has_default = (await db.execute(text("SELECT count(*), bool_or(is_default) FROM addresses WHERE user_id = :u"),
                                               {"u": str(current.id)})).one()
        if count >= MAX_ADDRESSES:
            raise ApiError(409, "ADDRESS_LIMIT", f"Sổ địa chỉ tối đa {MAX_ADDRESSES} địa chỉ")
        make_default = body.is_default or not has_default         # the first address is the default
        if make_default and has_default:
            await _clear_default(db, current.id)
        row = (await db.execute(text(f"""
            INSERT INTO addresses (user_id, recipient_name, recipient_phone, province, ward, street_address, is_default,
                                   created_at, updated_at)
            VALUES (:u, :n, :ph, :pr, :w, :s, :d, clock_timestamp(), clock_timestamp()) RETURNING {ADDRESS_COLUMNS}"""),
            {"u": str(current.id), "n": body.recipient_name.strip(), "ph": body.recipient_phone, "pr": province,
             "w": ward, "s": body.street_address.strip(), "d": make_default})).one()
    return address_view(row)


@router.put("/me/addresses/{address_id}", response_model=AddressView)
async def update_address(address_id: str, body: AddressBody, current: UserRow = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)) -> dict:
    address_id = _uuid(address_id)
    async with db.begin():
        await load_user(db, current.id, lock=True)
        existing = await _get_address(db, current.id, address_id)
        street = body.street_address.strip()
        # Allow contact and default updates on an existing location without rewriting its legacy labels.
        if (body.province, body.ward, street) == (existing[3], existing[4], existing[5].strip()):
            province, ward, street = existing[3:6]
        else:
            province, ward = address_units(body)
        # The default can be moved to this address, never removed from it (exactly one default while any exists).
        make_default = existing[7] or body.is_default
        if make_default and not existing[7]:
            await _clear_default(db, current.id, except_id=address_id)
        row = (await db.execute(text(f"""
            UPDATE addresses SET recipient_name = :n, recipient_phone = :ph, province = :pr, ward = :w, street_address = :s,
                                 is_default = :d, updated_at = clock_timestamp()
             WHERE id = :a AND user_id = :u RETURNING {ADDRESS_COLUMNS}"""),
            {"a": str(address_id), "u": str(current.id), "n": body.recipient_name.strip(), "ph": body.recipient_phone,
             "pr": province, "w": ward, "s": street, "d": make_default})).one()
    return address_view(row)


@router.delete("/me/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_address(address_id: str, current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Response:
    address_id = _uuid(address_id)
    async with db.begin():
        await load_user(db, current.id, lock=True)
        deleted = (await db.execute(text("DELETE FROM addresses WHERE id = :a AND user_id = :u RETURNING is_default"),
                                    {"a": str(address_id), "u": str(current.id)})).first()
        if deleted is None:
            raise ApiError(404, "ADDRESS_NOT_FOUND", "Địa chỉ không tồn tại")
        if deleted[0]:       # the newest remaining address becomes the default (BR-AUTH-12)
            await db.execute(text("""
                UPDATE addresses SET is_default = true, updated_at = clock_timestamp()
                 WHERE id = (SELECT id FROM addresses WHERE user_id = :u ORDER BY created_at DESC, id DESC LIMIT 1)"""),
                {"u": str(current.id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/addresses/{address_id}/default", response_model=AddressView)
async def set_default_address(address_id: str, current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    address_id = _uuid(address_id)
    async with db.begin():
        await load_user(db, current.id, lock=True)
        existing = await _get_address(db, current.id, address_id)
        if existing[7]:
            return address_view(existing)
        await _clear_default(db, current.id, except_id=address_id)
        row = (await db.execute(text(f"""UPDATE addresses SET is_default = true, updated_at = clock_timestamp()
                                          WHERE id = :a RETURNING {ADDRESS_COLUMNS}"""), {"a": str(address_id)})).one()
    return address_view(row)


def _uuid(value: str):
    import uuid
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ApiError(404, "ADDRESS_NOT_FOUND", "Địa chỉ không tồn tại")
