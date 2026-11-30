from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.models import Address, User
from app.security import hash_password


async def seed_auth_data(db: AsyncSession) -> None:
    settings = get_settings()
    admin_result = await db.execute(select(User).where(User.email == "admin@bookstore3p.vn"))
    if admin_result.scalar_one_or_none() is None:
        admin_user = User(
            full_name="Quản trị viên BookStore3P",
            email="admin@bookstore3p.vn",
            phone="0901000001",
            password_hash=hash_password(settings.seed_admin_password),
            role="admin",
            is_active=True,
        )
        db.add(admin_user)

    customer_result = await db.execute(select(User).where(User.email == "khachhang@bookstore3p.vn"))
    customer_user = customer_result.scalar_one_or_none()
    if customer_user is None:
        customer_user = User(
            full_name="Nguyễn Minh Anh",
            email="khachhang@bookstore3p.vn",
            phone="0909123456",
            password_hash=hash_password(settings.seed_customer_password),
            role="customer",
            is_active=True,
        )
        db.add(customer_user)
        await db.flush()

        db.add_all(
            [
                Address(
                    user_id=customer_user.id,
                    recipient_name="Nguyễn Minh Anh",
                    recipient_phone="0909123456",
                    province="TP. Hồ Chí Minh",
                    district="Quận 7",
                    ward="Phường Tân Phong",
                    street_address="19 Nguyễn Hữu Thọ",
                    is_default=True,
                ),
                Address(
                    user_id=customer_user.id,
                    recipient_name="Trần Bảo Ngọc",
                    recipient_phone="0912888999",
                    province="Đà Nẵng",
                    district="Quận Hải Châu",
                    ward="Phường Thạch Thang",
                    street_address="120 Bạch Đằng",
                    is_default=False,
                ),
            ]
        )

    await db.commit()
