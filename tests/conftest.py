"""
Test harness for Module 1 (Platform Foundation: Authentication & RBAC).

Runs the real FastAPI app against a throw-away SQLite database, so the development
data in database/travelspere.db is never touched.

    pip install -r requirements.txt
    pytest tests/ -v
"""
import os
import sys
import tempfile

import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Must be set BEFORE the app is imported.
_TMP_DIR = tempfile.mkdtemp(prefix="travelsphere_test_")
os.environ["TRAVELSPHERE_DB_PATH"] = os.path.join(_TMP_DIR, "test.db")
os.environ["JWT_SECRET_KEY"] = "pytest-only-secret-" + "x" * 40
os.environ.setdefault("LOGIN_MAX_ATTEMPTS", "5")

DEMO = {
    "Super Admin": ("admin@travelsphere.demo", "Admin@123"),
    "Franchise Owner": ("owner@travelsphere.demo", "Owner@123"),
    "Branch Manager": ("manager@travelsphere.demo", "Manager@123"),
    "Staff": ("staff@travelsphere.demo", "Staff@123"),
}


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from backend.server import app
    with TestClient(app) as c:  # entering the context runs the startup migrations
        yield c


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    # Other suites opt in to unsigned demo tokens; Module 1 tests must run with them OFF.
    monkeypatch.delenv("ALLOW_DEMO_TOKENS", raising=False)
    from backend import security
    security.login_limiter.clear_all()
    security.registration_limiter.clear_all()
    yield
    security.login_limiter.clear_all()


def login(client, email, password):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def token_for(client, role):
    email, password = DEMO[role]
    res = login(client, email, password)
    assert res.status_code == 200, res.text
    return res.json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def tokens(client):
    return {role: token_for(client, role) for role in DEMO}
