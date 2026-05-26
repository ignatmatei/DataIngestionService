import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_redirect():
    response = client.get("/")
    assert response.status_code == 200
    assert "service" in response.json()


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_list_jobs_returns_list():
    response = client.get("/api/v1/jobs")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_list_datasets_returns_list():
    response = client.get("/api/v1/datasets")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_nonexistent_job():
    response = client.get("/api/v1/ingest/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_ingest_request_validation_bad_month():
    response = client.post("/api/v1/ingest", json={"year": 2024, "month": 13})
    assert response.status_code == 422


def test_ingest_request_validation_elo_range():
    response = client.post(
        "/api/v1/ingest",
        json={"year": 2024, "month": 1, "min_elo": 2000, "max_elo": 1000},
    )
    assert response.status_code == 422


def test_ingest_returns_job_id(monkeypatch):
    """Posting a valid ingest request returns a job with PENDING status."""

    async def _fake_run(job_id, req):
        pass  # don't actually download

    monkeypatch.setattr("app.api.routes._run_ingestion", _fake_run)

    response = client.post(
        "/api/v1/ingest",
        json={"year": 2024, "month": 1, "min_elo": 1500, "max_elo": 2000, "max_games": 100},
    )
    assert response.status_code == 202
    data = response.json()
    assert "job_id" in data
    assert data["status"] == "pending"
    assert data["games_processed"] == 0
