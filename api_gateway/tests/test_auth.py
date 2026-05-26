"""Auth flow against an in-memory SQLite DB."""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def client(monkeypatch, tmp_path):
    # Switch DB to a local SQLite file before importing the app.
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("POSTGRES_HOST", "ignored")  # placeholder
    # Patch the engine after import.
    from app import db as db_mod
    from app import models  # noqa: F401

    engine = create_engine(f"sqlite:///{db_file}", future=True)
    db_mod.engine = engine
    db_mod.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    db_mod.Base.metadata.create_all(bind=engine)

    from app.main import app
    return TestClient(app)


def test_register_and_login(client):
    r = client.post("/api/v1/auth/register",
                    json={"username": "alice", "password": "secret1"})
    assert r.status_code == 201
    assert "access_token" in r.json()

    r = client.post("/api/v1/auth/login",
                    json={"username": "alice", "password": "secret1"})
    assert r.status_code == 200
    token = r.json()["access_token"]

    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["username"] == "alice"


def test_login_bad_password(client):
    client.post("/api/v1/auth/register",
                json={"username": "bob", "password": "secret1"})
    r = client.post("/api/v1/auth/login",
                    json={"username": "bob", "password": "wrong"})
    assert r.status_code == 401


def test_duplicate_register(client):
    client.post("/api/v1/auth/register",
                json={"username": "carol", "password": "secret1"})
    r = client.post("/api/v1/auth/register",
                    json={"username": "carol", "password": "secret2"})
    assert r.status_code == 409


def test_me_requires_token(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401
