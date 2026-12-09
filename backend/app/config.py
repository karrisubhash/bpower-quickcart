"""Application settings, read from environment variables (and an optional .env file)."""
import os
from decimal import Decimal
from pathlib import Path


def _load_dotenv() -> None:
    """Tiny .env loader so we don't need an extra dependency. Real env vars always win."""
    for path in (Path(".env"), Path(__file__).resolve().parents[1] / ".env"):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

DEV_SECRET = "dev-only-secret-change-me-before-deploying"  # >= 32 bytes as HS256 expects


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def normalize_database_url(url: str) -> str:
    """Hosts like Render/Heroku hand out `postgres://` or `postgresql://` URLs without a driver. Newer SQLAlchemy
    reads a driver-less postgresql:// as psycopg 3, but this project ships psycopg2, so name the driver explicitly."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


class Settings:
    def __init__(self) -> None:
        self.database_url: str = normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./quickcart.db"))
        # Folder with the built React app; set only in the single-container image (see Dockerfile, app/spa.py).
        self.static_dir: str = os.getenv("STATIC_DIR", "")
        self.secret_key: str = os.getenv("SECRET_KEY", DEV_SECRET)
        self.access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
        self.admin_email: str = os.getenv("ADMIN_EMAIL", "admin@quickcart.dev")
        self.admin_password: str = os.getenv("ADMIN_PASSWORD", "Admin@123")
        self.auto_seed: bool = _bool("AUTO_SEED", True)
        self.default_commission_rate: Decimal = Decimal(os.getenv("DEFAULT_COMMISSION_RATE", "10"))
        self.cors_origins: list[str] = [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        ]
        # --- price comparison pipeline ---
        self.mock_platform_base_url: str = os.getenv(
            "MOCK_PLATFORM_BASE_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mock"  # the API calling itself
        )
        self.refresh_interval_minutes: int = int(os.getenv("REFRESH_INTERVAL_MINUTES", "0"))
        self.mock_price_jitter: bool = _bool("MOCK_PRICE_JITTER", False)
        self.collector_min_interval: float = float(os.getenv("COLLECTOR_MIN_INTERVAL", "0.05"))


settings = Settings()
