import uuid
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("method IN ('VNPAY', 'COD')", name="ck_payments_method"),
        CheckConstraint(
            "status IN ('PENDING', 'COD_PENDING', 'PAID', 'FAILED', 'CANCELLED')",
            name="ck_payments_status",
        ),
        CheckConstraint("amount > 0", name="ck_payments_amount"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    txn_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    order_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    vnp_transaction_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    vnp_bank_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    vnp_response_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    payment_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    logs: Mapped[list["PaymentLog"]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
        order_by="asc(PaymentLog.created_at)",
    )


class PaymentLog(Base):
    __tablename__ = "payment_logs"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CREATE_URL', 'RETURN_CALLBACK', 'IPN_CALLBACK', 'COD_CONFIRM', 'CANCEL', 'SIGNATURE_INVALID')",
            name="ck_payment_logs_event_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_valid_signature: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    payment: Mapped["Payment"] = relationship(back_populates="logs")
