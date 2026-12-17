"""Shared helpers for phase integration tests.

Tests run against a real, isolated PostgreSQL database (ADR-07) that has been
migrated to head and seeded with app.seed + app.seed_demo. Never point them at
anything but a disposable synthetic database.
"""
import os
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)
os.environ.setdefault("IDENTITY_ADAPTER", "synthetic")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def login(subject, org="demo"):
    response = client.post("/api/v1/auth/synthetic-login", json={"subject": subject, "org": org})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def get(path, headers=None, **params):
    return client.get(path, headers=headers, params=params or None)


def post(path, headers=None, json=None, **kwargs):
    return client.post(path, headers=headers, json=json, **kwargs)


def put(path, headers=None, json=None):
    return client.put(path, headers=headers, json=json)
