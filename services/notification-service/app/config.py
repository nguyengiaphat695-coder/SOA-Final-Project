import re
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SEED_RECIPIENTS = frozenset({"admin@bookstore3p.vn", "khachhang@bookstore3p.vn"})
MAILBOX = re.compile(r"[^@\s,<>*]+@[^@\s,<>*]+\.[^@\s,<>*]+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "notification-service"
    service_port: int = 8006
    database_url: str
    internal_service_token: str = Field(min_length=32)
    jwt_secret_key: str = Field(min_length=32)          # admin endpoints (UC29)
    jwt_algorithm: str = "HS256"

    # SMTP (BR-NTF-11): Gmail = smtp.gmail.com:587 + STARTTLS + App Password. Mailpit only in automated tests.
    # SMTP_HOST empty -> mails are SKIPPED (BR-NTF-08).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_username: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_from: str = ""
    smtp_from_name: str = "BookStore3P"
    smtp_timeout_s: float = 15.0
    # Gmail defaults to concrete team mailboxes. The public Gmail demo explicitly opts in.
    smtp_allowed_recipients: str = ""
    smtp_allow_public_recipients: bool = False

    # BR-NTF-07: delays after attempts 1..5 (1, 5, 15, 30, 60 minutes); attempt 6 failing -> FAILED.
    notify_retry_schedule_s: str = "60,300,900,1800,3600"
    notify_max_attempts: int = 6
    notify_lease_s: float = 120.0               # an in-flight mail is re-claimable after this (worker crash)
    notify_idle_s: float = 2.0
    worker_enabled: bool = True

    @field_validator("notify_max_attempts")
    @classmethod
    def _max(cls, v: int) -> int:
        if not 1 <= v <= 6:                     # ck_ntf_attempts: attempt_count BETWEEN 0 AND 6
            raise ValueError("NOTIFY_MAX_ATTEMPTS must be 1..6")
        return v

    @model_validator(mode="after")
    def validate_gmail(self) -> "Settings":
        if self.smtp_host.strip().rstrip(".").lower() != "smtp.gmail.com":
            if self.smtp_allow_public_recipients:
                raise ValueError("SMTP_ALLOW_PUBLIC_RECIPIENTS requires Gmail SMTP")
            return self
        if self.smtp_port != 587 or not self.smtp_starttls or not all((self.smtp_username, self.smtp_password, self.smtp_from)):
            raise ValueError("Gmail requires port 587, STARTTLS and complete SMTP sender settings")
        entries = self.allowed_recipients
        if ((not entries and not self.smtp_allow_public_recipients)
                or not all(MAILBOX.fullmatch(entry) for entry in entries)
                or SEED_RECIPIENTS.intersection(entries)):
            raise ValueError("Gmail requires SMTP_ALLOWED_RECIPIENTS with exact team mailboxes and no seed addresses")
        return self

    @property
    def retry_schedule(self) -> list[float]:
        return [float(x) for x in self.notify_retry_schedule_s.split(",") if x.strip()]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def allowed_recipients(self) -> list[str]:
        return [entry.strip().lower() for entry in self.smtp_allowed_recipients.split(",") if entry.strip()]

    def recipient_allowed(self, email: str | None) -> bool:
        addr = (email or "").strip().lower()
        if self.smtp_allow_public_recipients:
            return bool(addr) and addr not in SEED_RECIPIENTS
        entries = self.allowed_recipients
        if not entries:
            return True
        return any(addr == e or (e.startswith("@") and addr.endswith(e)) for e in entries)


@lru_cache
def get_settings() -> Settings:
    return Settings()
