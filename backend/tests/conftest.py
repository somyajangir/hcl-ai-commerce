"""Test setup: every test starts from a freshly seeded database (a temporary SQLite file)."""
import os
import tempfile

# must be set BEFORE the app is imported
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_tmp, "test.db").replace("\\", "/")
os.environ["LLM_PROVIDER"] = "none"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import seed  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    seed.run(reset=True)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": "Demo@1234"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture()
def rohan(client):
    return login(client, "rohan.mehta@meridian-ind.example")


@pytest.fixture()
def anand(client):
    return login(client, "anand.kulkarni@zenith-tex.example")
