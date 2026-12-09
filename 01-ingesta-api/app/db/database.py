from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base declarativa SQLAlchemy 2.0 (PostgreSQL/Supabase en producción, SQLite en pruebas).

    Row-Level Security (RLS) recomendada en PostgreSQL / Supabase:
        ALTER TABLE card_ingestions ENABLE ROW LEVEL SECURITY;
        CREATE POLICY tenant_isolation ON card_ingestions
          USING (tenant_id = current_setting('app.current_tenant', true));
    """


def _build_engine():
    settings = get_settings()
    db_url = settings.normalized_database_url
    connect_args = {}
    engine_kwargs = {"future": True}

    if db_url.startswith("sqlite"):
        raw_path = db_url.replace("sqlite:///", "", 1)
        if raw_path and raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False}
    else:
        # Pool resiliente para Railway / Supabase PostgreSQL 24/7
        engine_kwargs.update(
            {
                "pool_pre_ping": True,
                "pool_recycle": 300,
                "pool_size": 5,
                "max_overflow": 10,
            }
        )

    return create_engine(db_url, connect_args=connect_args, **engine_kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
