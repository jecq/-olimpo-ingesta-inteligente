from __future__ import annotations

import contextlib
import sqlite3
import threading
from collections.abc import AsyncGenerator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from v2.config import get_settings


class Base(DeclarativeBase):
    """Base declarativa SQLAlchemy 2.0 exclusiva de OLIMPO-INGESTA-V2."""


_DEFAULT_FACTORY_LOCK = threading.Lock()
_DEFAULT_SESSION_FACTORY: sessionmaker[Session] | None = None


def create_db_engine(database_url: str | None = None) -> Engine:
    url = (database_url or get_settings().normalized_database_url).strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]

    is_sqlite = url.startswith("sqlite")
    is_memory = is_sqlite and (":memory:" in url or url.rstrip("/") == "sqlite://")
    connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}
    engine_kwargs: dict = {
        "future": True,
        "pool_pre_ping": not is_sqlite,
        "connect_args": connect_args,
    }
    if not is_memory:
        engine_kwargs["pool_size"] = 20
        engine_kwargs["max_overflow"] = 30

    engine = create_engine(url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _connection_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

        if not is_memory:
            with (
                engine.connect() as init_conn,
                contextlib.suppress(sqlite3.OperationalError, sqlite3.DatabaseError),
            ):
                init_conn.exec_driver_sql("PRAGMA journal_mode=WAL")

    return engine


def make_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    target_engine = engine or create_db_engine()
    return sessionmaker(
        bind=target_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


async def get_db() -> AsyncGenerator[Session, None]:
    global _DEFAULT_SESSION_FACTORY
    if _DEFAULT_SESSION_FACTORY is None:
        with _DEFAULT_FACTORY_LOCK:
            if _DEFAULT_SESSION_FACTORY is None:
                _DEFAULT_SESSION_FACTORY = make_session_factory()
    db = _DEFAULT_SESSION_FACTORY()
    try:
        yield db
    finally:
        db.close()
