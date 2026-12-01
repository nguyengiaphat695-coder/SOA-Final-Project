from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ORDER_CONSUMERS = frozenset({"catalog", "notification", "payment", "shipping"})
TRANSITIONAL_CONSUMERS = frozenset({"payment", "shipping"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "order-service"
    service_port: int = 8003
    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    internal_service_token: str = Field(min_length=32)
    auth_service_url: str = "http://auth-service:8001"
    catalog_service_url: str = "http://catalog-service:8002"
    shipping_service_url: str = "http://shipping-service:8004"
    payment_service_url: str = "http://payment-service:8005"
    notification_service_url: str = "http://notification-service:8006"
    public_base_url: str = "http://localhost:8080"

    # VNPay checkout opens with P6-05 (Payment S4/S5 + payment deadline worker). Until then only COD is offered
    # (BR-CHK-09: VNPay not available -> COD only, with the reason).
    vnpay_checkout_enabled: bool = False
    vnpay_min_total: int = 5000                       # BR-CHK-09, INV-M-07
    payment_window_minutes: int = 30                  # BR-PAY-03

    saga_deadline_s: float = 25.0                     # every call budget fits (ARCH 5.3), TX2 never runs after this
    recovery_threshold_s: float = 120.0               # REC-01 / BR-CHK-10: must stay > saga_deadline_s
    recovery_interval_s: float = 15.0

    # Outbox consumers deployed so far. payment (COD, refunds) opens in P6-05/P6-06, shipping in P6-06: their events are
    # written and kept PENDING (visible in metrics) instead of being sent to endpoints that do not exist yet.
    outbox_destinations: str = "catalog,notification"
    outbox_allow_disabled_consumers: bool = False    # D-47, restricted transition opt-in
    outbox_lease_s: float = 30.0
    outbox_batch: int = 5
    outbox_idle_s: float = 1.0

    # Fault injection for the TEST stack only (header X-Test-Fault). Never enabled in development/demo/production.
    test_faults_enabled: bool = False

    @property
    def enabled_destinations(self) -> list[str]:
        return [d.strip() for d in self.outbox_destinations.split(",") if d.strip()]

    @property
    def deferred_destinations(self) -> frozenset[str]:
        return TRANSITIONAL_CONSUMERS.difference(self.enabled_destinations) if self.outbox_allow_disabled_consumers else frozenset()


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.recovery_threshold_s <= s.saga_deadline_s:
        raise ValueError("RECOVERY_THRESHOLD_S must be greater than SAGA_DEADLINE_S (BR-CHK-10)")
    if not set(s.enabled_destinations) <= ORDER_CONSUMERS:
        raise ValueError("OUTBOX_DESTINATIONS contains an unknown Order consumer")
    return s
