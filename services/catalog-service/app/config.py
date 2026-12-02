from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    service_name: str = "catalog-service"
    service_port: int = 8002
    database_url: str
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    internal_service_token: str = Field(min_length=32)
    order_service_url: str = "http://order-service:8003"
    catalog_demo_profile: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
