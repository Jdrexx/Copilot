from fastapi.testclient import TestClient
from src.main import app


def _clean_db():
    from src.main import _connect

    with _connect() as conn:
        conn.execute("delete from records")


def test_health():
    # TestClient must be entered as a context manager so the app lifespan
    # (schema init) actually runs — without it the records table never exists.
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["ok"] is True


def test_resume_analysis():
    _clean_db()
    payload = {
        "company": "Acme",
        "role": "Developer",
        "resume": "Python FastAPI React automation OCR data projects",
        "job_description": "Need Python FastAPI React SQL automation engineer",
    }
    with TestClient(app) as client:
        data = client.post("/api/analyze", json=payload).json()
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
