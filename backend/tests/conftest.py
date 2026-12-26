from __future__ import annotations

import os
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.config import PROJECT_ROOT, get_settings
from backend.app.db import configure_db, get_session_factory
from backend.app.main import create_app
from backend.app.seed import seed_catalogue


@pytest.fixture(scope="session")
def test_database_url() -> Generator[str, None, None]:
    """Spin up a real embedded PostgreSQL server via pgserver for authentic Postgres tests."""
    env_url = os.environ.get("TEST_DATABASE_URL")
    if env_url:
        yield env_url
        return

    try:
        import pgserver

        tmp_dir = tempfile.mkdtemp(prefix="twiggy_pgtest_")
        pg = pgserver.get_server(tmp_dir)
        uri = pg.get_uri()
        if uri.startswith("postgresql://"):
            uri = "postgresql+psycopg://" + uri[len("postgresql://") :]
        try:
            yield uri
        finally:
            pg.cleanup()
    except Exception:
        # Fallback to isolated SQLite file if pgserver unavailable
        tmp_db = Path(tempfile.mkdtemp(prefix="twiggy_sqlitetest_")) / "test.db"
        yield f"sqlite:///{tmp_db}"


@pytest.fixture(scope="session")
def migrated_seeded_db(test_database_url: str) -> str:
    os.environ["DATABASE_URL"] = test_database_url
    get_settings.cache_clear()
    configure_db(test_database_url)

    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_database_url)
    command.upgrade(alembic_cfg, "head")

    with get_session_factory()() as db:
        summary1 = seed_catalogue(db)
        summary2 = seed_catalogue(db)  # verify idempotency
        assert summary1["restaurants_total"] == 120
        assert summary1["dishes_total"] == 3000
        assert summary2["restaurants_total"] == 120
        assert summary2["dishes_total"] == 3000
        assert summary2["restaurants_inserted"] == 0
        assert summary2["dishes_inserted"] == 0

    return test_database_url


@pytest.fixture()
def db_session(migrated_seeded_db: str) -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(migrated_seeded_db: str) -> Generator[TestClient, None, None]:
    app = create_app()
    with TestClient(app) as tc:
        yield tc
