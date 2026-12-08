"""Database engine / session setup. SQLite for local dev, PostgreSQL (or Supabase) in production."""
import warnings
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

_is_sqlite = settings.database_url.startswith("sqlite")

if _is_sqlite:
    # SQLite has no native DECIMAL; SQLAlchemy stores it as a float-ish value and warns.
    # We always do money maths with Decimal in Python and round to 2 places, so this is safe here.
    warnings.filterwarnings("ignore", message="Dialect sqlite.*does \\*not\\* support Decimal")

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
