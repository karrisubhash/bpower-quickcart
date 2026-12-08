"""Test setup.

The environment is configured BEFORE the app is imported (settings are read at import time).
A pre-seeded SQLite file is built once; every test gets a fresh copy so tests never affect each other.
"""
import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="quickcart-tests-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_TMP}/test.db",
    AUTO_SEED="false",
    SECRET_KEY="test-secret-key-that-is-long-enough-for-hs256",
    MOCK_PRICE_JITTER="false",
    COLLECTOR_MIN_INTERVAL="0",
    ADMIN_EMAIL="admin@quickcart.dev",
    ADMIN_PASSWORD="Admin@123",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import mock_platforms  # noqa: E402
from app.seed import seed_all  # noqa: E402

TEMPLATE = os.path.join(_TMP, "template.db")
LIVE = os.path.join(_TMP, "test.db")

ADMIN = ("admin@quickcart.dev", "Admin@123")
VENDOR1 = ("vendor1@quickcart.dev", "Vendor@123")  # TechNest, approved, 10 %
VENDOR2 = ("vendor2@quickcart.dev", "Vendor@123")  # HomeHaven, approved, 12 %
VENDOR3 = ("vendor3@quickcart.dev", "Vendor@123")  # PageTurner, pending
CUSTOMER = ("customer@quickcart.dev", "Customer@123")


@pytest.fixture(scope="session", autouse=True)
def _build_template():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_all(db)
    engine.dispose()
    shutil.copyfile(LIVE, TEMPLATE)
    yield


@pytest.fixture()
def client():
    engine.dispose()  # release the file before overwriting it
    shutil.copyfile(TEMPLATE, LIVE)
    mock_platforms.reset_rate_limits()
    with TestClient(app) as c:
        yield c
    engine.dispose()


@pytest.fixture()
def db(client):
    with SessionLocal() as session:
        yield session


def login(client: TestClient, creds: tuple[str, str]) -> dict:
    r = client.post("/api/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin(client):
    return login(client, ADMIN)


@pytest.fixture()
def vendor1(client):
    return login(client, VENDOR1)


@pytest.fixture()
def vendor2(client):
    return login(client, VENDOR2)


@pytest.fixture()
def customer(client):
    return login(client, CUSTOMER)


def product_id(client: TestClient, name: str) -> int:
    """Look a seeded product up by (part of) its name."""
    r = client.get("/api/products", params={"q": name, "page_size": 50})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items, f"no product matching {name!r}"
    return items[0]["id"]
