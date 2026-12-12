"""Test harness: real PostgreSQL (schema built by the Alembic migration), one rolled-back
transaction per test, and a frozen clock injected into the app."""

import os
from collections.abc import Iterator
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-" + "x" * 40)
os.environ.setdefault("OTP_PEPPER", "test-only-otp-pepper-" + "y" * 40)
# Scenario tests span several days; keep the dashboard session alive for 30 days.
os.environ["USER_TOKEN_TTL_MINUTES"] = str(30 * 24 * 60)
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://focuslock:focuslock@localhost:5433/focuslock_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL  # never let tests touch the dev database

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.cli import create_user  # noqa: E402
from app.clock import get_clock  # noqa: E402
from app.db import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers import Api, FrozenClock, ist  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    eng = create_engine(TEST_DATABASE_URL)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")  # the migration itself is under test
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    conn = engine.connect()
    outer = conn.begin()
    # Route-level commit() only releases a savepoint; everything is rolled back after the test.
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        conn.close()


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(ist(2026, 3, 2, 6, 0))  # Monday 06:00 IST, one hour after day reset


@pytest.fixture
def client(db: Session, clock: FrozenClock) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_clock] = lambda: clock
    with TestClient(app) as c:
        yield c


@pytest.fixture
def user(db: Session):
    u = create_user(db, "jay", PASSWORD)
    db.commit()
    return u


@pytest.fixture
def user_headers(client: TestClient, user) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": "jay", "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def pair(client: TestClient, user_headers):
    def _pair(kind: str, name: str = "device") -> dict[str, str]:
        r = client.post("/api/v1/pairing/codes", json={"device_kind": kind}, headers=user_headers)
        assert r.status_code == 201, r.text
        r = client.post("/api/v1/pairing/claim",
                        json={"code": r.json()["code"], "device_name": name})
        assert r.status_code == 201, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return _pair


@pytest.fixture
def api(client, clock, user_headers, pair) -> Api:
    return Api(client, clock, user_headers, pair("MAC_AGENT", "MacBook"),
               pair("ANDROID", "Pixel"))
