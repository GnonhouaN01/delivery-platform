from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Delivery Fleet API"
    environment: str = "development"
    database_url: str
    secret_key: SecretStr
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    refresh_token_expire_days: int = 7
    login_rate_limit: str = "5/minute"
    rate_limit_enabled: bool = True

    proof_required: bool = True

    model_config = SettingsConfigDict(env_file=".env")

@lru_cache
def get_settings() ->Settings:
    return Settings()