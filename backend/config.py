import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Local runs (alembic, backend.manage, uvicorn) read .env; real environment variables take precedence.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def _database_url():
    url = os.getenv("DATABASE_URL", "")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str = _database_url()
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    session_hours: int = int(os.getenv("SESSION_HOURS", "8"))
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "true").lower() != "false"
    use_supabase_storage: bool = os.getenv("USE_SUPABASE_STORAGE", "false").lower() == "true"
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_secret_key: str = os.getenv("SUPABASE_SECRET_KEY", "")
    supabase_storage_bucket: str = os.getenv("SUPABASE_STORAGE_BUCKET", "uploads")
    local_storage_dir: str = os.getenv("LOCAL_STORAGE_DIR", "storage/uploads")
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_MB", "50")) * 1024 * 1024


settings = Settings()
