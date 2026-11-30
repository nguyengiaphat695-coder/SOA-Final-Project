from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.exceptions import AppException
from app.models import User
from app.schemas import LoginBody, LoginView, MessageView, RegisterBody, UserView
from app.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=UserView, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterBody, db: AsyncSession = Depends(get_db)) -> User:
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise AppException(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "Email này đã được sử dụng")

    user = User(
        full_name=payload.full_name.strip(),
        email=normalized_email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role="customer",
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=LoginView)
async def login(payload: LoginBody, db: AsyncSession = Depends(get_db)) -> LoginView:
    normalized_email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == normalized_email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng")
    if not user.is_active:
        raise AppException(status.HTTP_403_FORBIDDEN, "ACCOUNT_INACTIVE", "Tài khoản đã bị khóa")

    access_token, expires_in = create_access_token(user)
    return LoginView(
        access_token=access_token,
        expires_in=expires_in,
        user=UserView.model_validate(user),
    )


@router.post("/logout", response_model=MessageView)
async def logout(_: User = Depends(get_current_user)) -> MessageView:
    return MessageView(message="Đăng xuất thành công")
