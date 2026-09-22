from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("APP_HOST", "127.0.0.1")
    port: int = int(os.getenv("APP_PORT", "8000"))
    db_path: str = os.getenv("APP_DB_PATH", "data/conference_rooms.db")
    api_key: str = os.getenv("APP_API_KEY", "dev-secret-key-change-me")
    rate_limit: int = int(os.getenv("APP_RATE_LIMIT", "120"))
