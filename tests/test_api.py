import pytest
from fastapi.testclient import TestClient

from src import main
from src.main import app


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_FILE", tmp_path / "data" / "app.sqlite")


def test_health():
    # TestClient must be entered as a context manager so the app lifespan
    # (schema init) actually runs — without it the records table never exists.
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["ok"] is True
        assert r.json()["records"] == 0


def test_resume_analysis():
    payload = {
        "company": "Acme",
        "role": "Developer",
        "resume": "Python FastAPI React automation OCR data projects",
        "job_description": "Need Python FastAPI React SQL automation engineer",
    }
    with TestClient(app) as client:
        response = client.post("/api/analyze", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert client.get("/api/health").json()["records"] == 1
    assert data["match_score"] > 20
    assert "python" in data["matched_keywords"]


def test_no_wildcard_cors():
    """No CORS middleware: responses must not carry permissive CORS headers."""
    with TestClient(app) as client:
        r = client.get("/api/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in r.headers


def test_analyze_rejects_oversized_inputs():
    with TestClient(app) as client:
        big = "x" * 100_001
        r = client.post(
            "/api/analyze",
            json={"resume": big, "job_description": big, "company": "x", "role": "y"},
        )
        assert r.status_code == 422


def test_analyze_rejects_short_inputs():
    with TestClient(app) as client:
        r = client.post(
            "/api/analyze",
            json={"resume": "too short", "job_description": "too short"},
        )
        assert r.status_code == 422


def test_analyze_rejects_whitespace_only_inputs():
    with TestClient(app) as client:
        response = client.post(
            "/api/analyze",
            json={"resume": " " * 50, "job_description": "\n" * 50},
        )

    assert response.status_code == 422


def test_analysis_matches_technical_terms_across_sentence_punctuation():
    with TestClient(app) as client:
        response = client.post(
            "/api/analyze",
            json={
                "resume": "Built C#, Go, .NET, Node.js and Kubernetes.",
                "job_description": "Seeking Kubernetes and Node.js development in Go, C# and .NET.",
            },
        )

    assert response.status_code == 200
    result = response.json()
    assert {"kubernetes", "node.js", "go", "c#", ".net"} <= set(
        result["matched_keywords"]
    )
    assert "[Your Name]" in result["cover_letter"]
