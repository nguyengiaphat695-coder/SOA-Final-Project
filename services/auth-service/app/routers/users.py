import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.exceptions import AppException
from app.models import Address, User
from app.schemas import AddressBody, AddressView, MessageView, UpdateProfileBody, UserView
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/users", tags=["User Profile & Addresses"])


@router.get("/me", response_model=UserView)
async def get_profile(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.put("/me", response_model=UserView)
async def update_profile(
    payload: UpdateProfileBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    current_user.full_name = payload.full_name.strip()
    current_user.phone = payload.phone.strip()
    await db.commit()
    await db.refresh(current_user)
    return current_user


@router.get("/me/addresses", response_model=list[AddressView])
async def list_addresses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Address]:
    result = await db.execute(
        select(Address)
        .where(Address.user_id == current_user.id)
        .order_by(Address.is_default.desc(), Address.created_at.desc())
    )
    return list(result.scalars().all())


@router.post("/me/addresses", response_model=AddressView, status_code=status.HTTP_201_CREATED)
async def create_address(
    payload: AddressBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Address:
    existing_result = await db.execute(select(Address.id).where(Address.user_id == current_user.id).limit(1))
    has_any_address = existing_result.scalar_one_or_none() is not None
    should_be_default = payload.is_default or (not has_any_address)

    if should_be_default:
        await db.execute(
            update(Address).where(Address.user_id == current_user.id).values(is_default=False)
        )

    address = Address(
        user_id=current_user.id,
        recipient_name=payload.recipient_name.strip(),
        recipient_phone=payload.recipient_phone.strip(),
        province=payload.province.strip(),
        district=payload.district.strip(),
        ward=payload.ward.strip(),
        street_address=payload.street_address.strip(),
        is_default=should_be_default,
    )
    db.add(address)
    await db.commit()
    await db.refresh(address)
    return address


@router.put("/me/addresses/{address_id}", response_model=AddressView)
async def update_address(
    address_id: uuid.UUID,
    payload: AddressBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Address:
    result = await db.execute(select(Address).where(Address.id == address_id))
    address = result.scalar_one_or_none()
    if address is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ")
    if address.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền sửa địa chỉ này")

    if payload.is_default:
        await db.execute(
            update(Address)
            .where(Address.user_id == current_user.id, Address.id != address_id)
            .values(is_default=False)
        )

    address.recipient_name = payload.recipient_name.strip()
    address.recipient_phone = payload.recipient_phone.strip()
    address.province = payload.province.strip()
    address.district = payload.district.strip()
    address.ward = payload.ward.strip()
    address.street_address = payload.street_address.strip()
    address.is_default = payload.is_default
    await db.commit()
    await db.refresh(address)
    return address


@router.delete("/me/addresses/{address_id}", response_model=MessageView)
async def delete_address(
    address_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageView:
    result = await db.execute(select(Address).where(Address.id == address_id))
    address = result.scalar_one_or_none()
    if address is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ")
    if address.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền xóa địa chỉ này")

    was_default = address.is_default
    await db.delete(address)
    await db.flush()

    if was_default:
        next_result = await db.execute(
            select(Address)
            .where(Address.user_id == current_user.id)
            .order_by(Address.created_at.desc())
            .limit(1)
        )
        next_address = next_result.scalar_one_or_none()
        if next_address is not None:
            next_address.is_default = True

    await db.commit()
    return MessageView(message="Đã xóa địa chỉ giao hàng")
