from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "auth-service"
    service_port: int = 8001
    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    # BR-AUTH-06: access token lives 15 minutes (the baseline JWT_EXPIRE_MINUTES variable is no longer used)
    access_token_minutes: int = 15
    refresh_token_days: int = 7                    # BR-AUTH-07
    verify_token_hours: int = 24                   # BR-AUTH-03
    reset_token_minutes: int = 30                  # BR-AUTH-08
    internal_service_token: str = Field(min_length=32)
    seed_admin_password: str = Field(min_length=12, max_length=72)
    seed_customer_password: str = Field(min_length=12, max_length=72)
    public_base_url: str = "http://localhost:8080"     # links in e-mails: <public_base_url>/verify-email.html#token=...
    notification_service_url: str = "http://notification-service:8006"
    outbox_enabled: bool = True
    outbox_lease_s: float = 30.0
    outbox_batch: int = 5
    outbox_send_timeout_s: float = 5.0
    outbox_idle_s: float = 1.0
    login_max_failures: int = 5                    # BR-AUTH-05 (SHOULD): per e-mail + IP
    login_window_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
