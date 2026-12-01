import re
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from bookstore_shared.provinces import canonical

PHONE = re.compile(r"^0[0-9]{9}$")


def check_password_policy(value: str) -> str:
    """BR-AUTH-01: at least 8 characters with letters and digits; bcrypt uses at most 72 bytes."""
    if len(value) < 8 or not re.search(r"[A-Za-z]", value) or not re.search(r"[0-9]", value) or len(value.encode("utf-8")) > 72:
        raise ValueError("Mật khẩu cần ít nhất 8 ký tự, gồm cả chữ và số (tối đa 72 byte)")
    return value


def check_phone(value: str) -> str:
    value = value.strip()
    if not PHONE.match(value):
        raise ValueError("Số điện thoại Việt Nam gồm 10 chữ số, bắt đầu bằng 0")
    return value


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class RegisterBody(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str
    password: str

    _phone = field_validator("phone")(check_phone)
    _password = field_validator("password")(check_password_policy)


class RegisterView(BaseModel):
    user_id: uuid.UUID
    email: str
    email_verified: bool


class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenBody(BaseModel):
    token: str = Field(min_length=16, max_length=200)


class ForgotBody(BaseModel):
    email: EmailStr


class ResetBody(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    new_password: str = Field(min_length=1, max_length=128)


class ChangePasswordBody(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UpdateProfileBody(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str

    _phone = field_validator("phone")(check_phone)


class UserView(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    role: str
    is_active: bool
    email_verified: bool
    created_at: datetime


class LoginView(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserView


class AccessView(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AddressBody(BaseModel):
    """Two-level address (BR-AUTH-12). Unknown fields such as the old `district` are ignored."""
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str
    province: str = Field(min_length=2, max_length=100)
    ward: str = Field(min_length=2, max_length=100)
    street_address: str = Field(min_length=3, max_length=255)
    is_default: bool = False

    _phone = field_validator("recipient_phone")(check_phone)

    @field_validator("province")
    @classmethod
    def _province(cls, v: str) -> str:
        c = canonical(v)
        if c is None:
            raise ValueError("Tỉnh/thành phải thuộc danh sách 34 đơn vị hành chính hiện hành")
        return c


class AddressView(BaseModel):
    id: uuid.UUID
    recipient_name: str
    recipient_phone: str
    province: str
    ward: str
    street_address: str
    legacy_district: str | None
    is_default: bool
    address_version: str
    created_at: datetime


class CheckoutProfileBody(BaseModel):
    address_id: uuid.UUID


class CheckoutAddress(BaseModel):
    address_id: uuid.UUID
    recipient_name: str
    recipient_phone: str
    province: str
    ward: str
    street_address: str
    legacy_district: str | None
    address_version: str


class CheckoutProfileView(BaseModel):
    user_id: uuid.UUID
    is_active: bool
    email_verified: bool
    email: str
    full_name: str
    address: CheckoutAddress
