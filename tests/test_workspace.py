import pytest
from fastapi.testclient import TestClient

from src import main

SOURCE = {
    "company": "Northwind Transit",
    "role": "Platform Engineer",
    "resume": "\n  Built Python jobs for transit alerts.\nNo professional Kubernetes experience.\n",
    "job_description": "  Automate services with Python.\nOperate Kubernetes clusters and manage AWS.",
}
DRAFT = {
    "bullets": ["Built Python jobs for transit alerts."],
    "cover_letter": "Draft letter.",
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_FILE", tmp_path / "data" / "app.sqlite")
    with TestClient(main.app) as test_client:
        yield test_client


def test_analysis_explains_evidence_and_keeps_preview_private(client):
    response = client.post("/api/analyze?persist=false", json=SOURCE)
    assert response.status_code == 200
    data = response.json()
    assert data["matched_keywords"] == ["python"]
    assert {"kubernetes", "aws"} <= set(data["keyword_gaps"])
    assert data["scoring"]["matched"] == 1
    assert data["scoring"]["considered"] == 3
    evidence = data["suggestions"][0]
    assert evidence["draft"] == "Built Python jobs for transit alerts."
    for field, citation in (
        ("resume", evidence["resume_evidence"]),
        ("job_description", evidence["requirement"]),
    ):
        assert SOURCE[field][citation["start"] : citation["end"]] == citation["text"]
    assert client.get("/api/health").json()["records"] == 0


def test_workspace_versions_export_and_delete(client):
    created = client.post("/api/workspaces", json={"source": SOURCE, "draft": DRAFT})
    assert created.status_code == 201
    project = f"/api/workspaces/{created.json()['id']}"
    updated = client.post(
        f"{project}/versions",
        json={"source": SOURCE, "draft": {**DRAFT, "cover_letter": "Edited draft."}},
    )
    assert updated.status_code == 201
    assert [item["version"] for item in client.get(project).json()["versions"]] == [
        2,
        1,
    ]
    assert client.get(f"{project}/versions/1").json()["draft"] == DRAFT
    export = client.get(f"{project}/versions/2/export")
    assert export.status_code == 200 and "Edited draft." in export.text
    assert "No professional Kubernetes experience." not in export.text
    assert client.delete(project).status_code == 204
    assert client.get(f"{project}/versions/1").status_code == 404
    assert client.get("/api/workspaces").json() == {"workspaces": []}
