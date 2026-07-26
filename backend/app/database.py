"""SQLAlchemy engine/session setup for SQLite with sane concurrency settings.

WAL mode + a busy timeout let multiple writers (many zones ingesting at once,
TC18a / TC6e) proceed without "database is locked" errors, and foreign-key
enforcement is turned ON so ON DELETE RESTRICT actually protects zones with open
incidents (TC18b).
"""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 15},
    future=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, _record):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL;")      # concurrent readers + one writer
    cur.execute("PRAGMA foreign_keys=ON;")       # enforce referential integrity
    cur.execute("PRAGMA busy_timeout=8000;")     # wait instead of failing on lock
    cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
