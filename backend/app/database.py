"""Database connection. One engine for the whole app, one session per request."""
import warnings

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config

# SQLite stores money as numbers; SQLAlchemy warns about it. PostgreSQL (the real target) does not.
warnings.filterwarnings("ignore", message=".*does \\*not\\* support Decimal.*")

_is_sqlite = config.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    config.DATABASE_URL,
    # SQLite needs this flag because FastAPI may use several threads
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table class in models.py inherits from this."""


def lock(query):
    """Add SELECT ... FOR UPDATE (row lock) on PostgreSQL. SQLite has no row locks, so skip there."""
    return query if _is_sqlite else query.with_for_update()
