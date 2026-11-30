from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "order-service"
    service_port: int = 8003
    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    internal_service_token: str = Field(min_length=32)
    catalog_service_url: str = "http://catalog-service:8002"
    shipping_service_url: str = "http://shipping-service:8004"
    payment_service_url: str = "http://payment-service:8005"


@lru_cache
def get_settings() -> Settings:
    return Settings()
