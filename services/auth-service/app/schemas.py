import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class MessageView(BaseModel):
    message: str


class RegisterBody(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=9, max_length=20)
    password: str = Field(min_length=6, max_length=128)


class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UpdateProfileBody(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=9, max_length=20)


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    phone: str | None
    role: str
    is_active: bool
    created_at: datetime


class LoginView(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserView


class AddressBody(BaseModel):
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=9, max_length=20)
    province: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    ward: str = Field(min_length=2, max_length=100)
    street_address: str = Field(min_length=3, max_length=255)
    is_default: bool = False


class AddressView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_name: str
    recipient_phone: str
    province: str
    district: str
    ward: str
    street_address: str
    is_default: bool
