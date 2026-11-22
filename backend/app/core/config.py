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

    storage_dir: str = "storage"
    signature_max_bytes: int = 512_000
    photo_max_bytes: int = 5_000_000
    image_max_pixels: int = 25_000_000
    max_photos_per_delivery: int = 5

    location_send_interval_seconds: int = 30
    location_stale_after_seconds: int = 120
    location_retention_days: int = 30
    track_outside_missions: bool = False  # RG-08
    location_future_tolerance_seconds: int = 120
    location_mission_grace_seconds: int = 60

    model_config = SettingsConfigDict(env_file=".env")

@lru_cache
def get_settings() ->Settings:
    return Settings()