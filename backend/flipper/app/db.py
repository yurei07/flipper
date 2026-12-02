"""Движок БД, сессии и инициализация схемы."""
from __future__ import annotations

from collections.abc import Generator

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from flipper.app.models import Base

# Ленивый singleton — engine создаётся при первом обращении (по конфигу)
_engine = None
_db_url: str | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _migrate_sqlite(engine) -> None:
    """Мини-миграции для sqlite без alembic (create_all новых колонок не делает)."""
    with engine.begin() as conn:
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(listings)"))}
        if "last_notified_price_cents" not in cols:
            conn.execute(
                text("ALTER TABLE listings ADD COLUMN last_notified_price_cents INTEGER")
            )
        if "source" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE listings ADD COLUMN source VARCHAR(20) "
                    "NOT NULL DEFAULT 'kleinanzeigen'"
                )
            )
        acols = {r[1] for r in conn.execute(text("PRAGMA table_info(analyses)"))}
        if "market_estimated" not in acols:
            conn.execute(
                text("ALTER TABLE analyses ADD COLUMN market_estimated BOOLEAN DEFAULT 0")
            )
        scol = {r[1] for r in conn.execute(text("PRAGMA table_info(searches)"))}
        if "source" not in scol:
            conn.execute(
                text(
                    "ALTER TABLE searches ADD COLUMN source VARCHAR(20) "
                    "NOT NULL DEFAULT 'kleinanzeigen'"
                )
            )


def init_db(url: str) -> None:
    """Создаёт engine и таблицы (для старта без alembic — достаточно)."""
    global _engine, _db_url, _SessionLocal
    if _SessionLocal is not None and _db_url == url and url != "sqlite:///:memory:":
        return
    if _engine is not None:
        _engine.dispose()
    kwargs = (
        {"connect_args": {"check_same_thread": False}}
        if url.startswith("sqlite")
        else {}
    )
    if url == "sqlite:///:memory:":
        # In-memory SQLite: каждый connect даёт свежую пустую БД. StaticPool
        # держит одно соединение — иначе тестовые таблицы «пропадают» в потоках.
        from sqlalchemy.pool import StaticPool

        kwargs["poolclass"] = StaticPool
        kwargs.setdefault("connect_args", {})["check_same_thread"] = False
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        db_path = url.removeprefix("sqlite:///")
        if db_path.startswith("/"):
            try:
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
    _engine = create_engine(url, **kwargs)
    Base.metadata.create_all(_engine)
    if url.startswith("sqlite"):
        _migrate_sqlite(_engine)
    _db_url = url
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)


class _SessionCM:
    """Контекст-менеджер сессии; закрывает её по выходу."""

    def __init__(self) -> None:
        if _SessionLocal is None:
            raise RuntimeError("init_db() не вызывался")
        self.session = _SessionLocal()

    def __enter__(self) -> Session:
        return self.session

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self.session.rollback()
        self.session.close()


def get_session() -> _SessionCM:
    """Короткоживущая сессия для скриптов/фоновых задач."""
    return _SessionCM()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: выдаёт сессию и гарантированно закрывает её."""
    if _SessionLocal is None:
        raise RuntimeError("init_db() не вызывался")
    session = _SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()