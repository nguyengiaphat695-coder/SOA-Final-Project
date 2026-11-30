from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def is_real_vnpay_value(value: str, min_length: int) -> bool:
    clean = value.strip()
    if len(clean) < min_length:
        return False
    if clean.upper().startswith("YOUR_") or "<" in clean or ">" in clean:
        return False
    return True


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "payment-service"
    service_port: int = 8005
    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    internal_service_token: str = Field(min_length=32)
    order_service_url: str = "http://order-service:8003"
    public_base_url: str = "http://localhost:8080"
    vnpay_tmn_code: str = ""
    vnpay_hash_secret: str = ""
    vnpay_payment_url: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    vnpay_return_url: str = ""
    vnpay_ipn_url: str = ""

    @property
    def vnpay_configured(self) -> bool:
        return is_real_vnpay_value(self.vnpay_tmn_code, 4) and is_real_vnpay_value(self.vnpay_hash_secret, 16)

    @model_validator(mode="after")
    def resolve_vnpay_urls(self) -> "Settings":
        base = self.public_base_url.rstrip("/")
        if not self.vnpay_return_url or "${PUBLIC_BASE_URL}" in self.vnpay_return_url:
            self.vnpay_return_url = f"{base}/payment-result.html"
        if not self.vnpay_ipn_url or "${PUBLIC_BASE_URL}" in self.vnpay_ipn_url:
            self.vnpay_ipn_url = f"{base}/api/v1/payments/vnpay/ipn"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
