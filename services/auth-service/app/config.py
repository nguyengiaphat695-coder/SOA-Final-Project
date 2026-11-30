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
    jwt_expire_minutes: int = 120
    internal_service_token: str = Field(min_length=32)
    seed_admin_password: str = Field(min_length=12, max_length=72)
    seed_customer_password: str = Field(min_length=12, max_length=72)


@lru_cache
def get_settings() -> Settings:
    return Settings()
