"""Database engine and session management.

Connection string is pulled from DATABASE_URL (Neon/Supabase serverless Postgres
in production, SQLite fallback for zero-config local development).
"""

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./flowcast.db")

# Neon/Supabase issue postgres:// URLs; SQLAlchemy 2.x requires postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

_engine_kwargs: dict = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # Free-tier serverless Postgres: keep the pool tiny and recycle aggressively
    # so idle connections do not exhaust the provider's connection cap.
    _engine_kwargs.update(pool_size=2, max_overflow=3, pool_recycle=300)

engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a scoped session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
