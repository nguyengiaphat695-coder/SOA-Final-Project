from functools import lru_cache
from ipaddress import IPv4Address
from pydantic import Field, IPvAnyAddress, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.vnpay import PAY_URL, PAY_URLS, QUERY_URL, TEST_QUERY_URL


def is_real_vnpay_value(value: str, min_length: int) -> bool:
    clean = value.strip()
    if len(clean) < min_length:
        return False
    if clean.upper().startswith("YOUR_") or "<" in clean or ">" in clean:
        return False
    return True


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)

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
    vnpay_payment_url: str = PAY_URL
    vnpay_query_url: str = QUERY_URL
    vnpay_querydr_ip_addr: IPvAnyAddress = IPv4Address("127.0.0.1")
    vnpay_querydr_trusted: bool = False
    payment_test_profile: bool = False
    vnpay_return_url: str = ""
    vnpay_ipn_url: str = ""

    @property
    def vnpay_configured(self) -> bool:
        return is_real_vnpay_value(self.vnpay_tmn_code, 4) and is_real_vnpay_value(self.vnpay_hash_secret, 16)

    @model_validator(mode="after")
    def resolve_vnpay_urls(self) -> "Settings":
        if self.vnpay_payment_url not in PAY_URLS:
            raise ValueError("VNPay PAY must use one of the approved Sandbox URLs")
        if getattr(self.vnpay_querydr_ip_addr, "scope_id", None) is not None:
            raise ValueError("VNPay QueryDR server IP must be an address without a zone identifier")
        test_secret = self.vnpay_hash_secret.startswith("TESTONLY")
        if self.payment_test_profile:
            if self.vnpay_query_url != TEST_QUERY_URL or not test_secret or not self.vnpay_tmn_code.startswith("TEST"):
                raise ValueError("The test profile requires the test merchant, test secret and mock QueryDR URL")
        elif self.vnpay_query_url != QUERY_URL or test_secret:
            raise ValueError("VNPay QueryDR must use the approved Sandbox URL outside the test profile")
        base = self.public_base_url.rstrip("/")
        if not self.vnpay_return_url or "${PUBLIC_BASE_URL}" in self.vnpay_return_url:
            self.vnpay_return_url = f"{base}/payment-result.html"
        if not self.vnpay_ipn_url or "${PUBLIC_BASE_URL}" in self.vnpay_ipn_url:
            self.vnpay_ipn_url = f"{base}/api/v1/payments/vnpay/ipn"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
