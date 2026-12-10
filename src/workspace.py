from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from .analysis import CareerRequest


class Draft(BaseModel):
    bullets: list[Annotated[str, Field(max_length=4_000)]] = Field(max_length=100)
    cover_letter: str = Field(max_length=30_000)


class VersionInput(BaseModel):
    source: CareerRequest
    draft: Draft


def initialize(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS versions (
            workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (workspace_id, version)
        );
        """
    )


def _workspace(conn: sqlite3.Connection, workspace_id: int) -> dict:
    row = conn.execute(
        "SELECT id, company, role, created_at FROM workspaces WHERE id=?",
        (workspace_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return dict(zip(("id", "company", "role", "created_at"), row, strict=True))


def _append_version(
    conn: sqlite3.Connection, workspace_id: int, version: VersionInput
) -> dict:
    created_at = datetime.now(UTC).isoformat()
    row = conn.execute(
        """
        INSERT INTO versions (workspace_id, version, payload, created_at)
        SELECT ?, COALESCE(MAX(version), 0) + 1, ?, ? FROM versions WHERE workspace_id=?
        RETURNING version
        """,
        (workspace_id, version.model_dump_json(), created_at, workspace_id),
    ).fetchone()
    return {"id": workspace_id, "version": row[0], "created_at": created_at}


def create_router(
    connect: Callable[[], AbstractContextManager[sqlite3.Connection]],
) -> APIRouter:
    router = APIRouter(prefix="/api/workspaces", tags=["local workspace"])

    @router.get("")
    def list_workspaces() -> dict:
        with connect() as conn:
            rows = conn.execute(
                "SELECT id, company, role FROM workspaces ORDER BY id DESC"
            ).fetchall()
        return {
            "workspaces": [
                {"id": row[0], "company": row[1], "role": row[2]} for row in rows
            ]
        }

    @router.post("", status_code=201)
    def create_workspace(version: VersionInput) -> dict:
        with connect() as conn:
            cursor = conn.execute(
                "INSERT INTO workspaces (company, role, created_at) VALUES (?, ?, ?)",
                (
                    version.source.company,
                    version.source.role,
                    datetime.now(UTC).isoformat(),
                ),
            )
            return _append_version(conn, cursor.lastrowid, version)

    @router.get("/{workspace_id}")
    def get_workspace(workspace_id: int) -> dict:
        with connect() as conn:
            workspace = _workspace(conn, workspace_id)
            rows = conn.execute(
                "SELECT version, created_at FROM versions WHERE workspace_id=? ORDER BY version DESC",
                (workspace_id,),
            ).fetchall()
        return {
            **workspace,
            "versions": [{"version": row[0], "created_at": row[1]} for row in rows],
        }

    @router.post("/{workspace_id}/versions", status_code=201)
    def save_version(workspace_id: int, version: VersionInput) -> dict:
        with connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            workspace = _workspace(conn, workspace_id)
            if (version.source.company, version.source.role) != (
                workspace["company"],
                workspace["role"],
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Save the new company or role in a new workspace.",
                )
            return _append_version(conn, workspace_id, version)

    @router.get("/{workspace_id}/versions/{version_number}")
    def get_version(workspace_id: int, version_number: int) -> dict:
        with connect() as conn:
            row = conn.execute(
                "SELECT payload FROM versions WHERE workspace_id=? AND version=?",
                (workspace_id, version_number),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Version not found.")
        return json.loads(row[0])

    @router.get("/{workspace_id}/versions/{version_number}/export")
    def export_version(workspace_id: int, version_number: int) -> Response:
        version = get_version(workspace_id, version_number)
        source, draft = version["source"], version["draft"]
        bullets = "\n".join(
            f"- {bullet}" for bullet in draft["bullets"] if bullet.strip()
        )
        role, company = (
            " ".join(source["role"].split()),
            " ".join(source["company"].split()),
        )
        text = f"# {role} at {company}\n\n## Resume bullets\n\n{bullets}\n\n## Cover letter\n\n{draft['cover_letter']}\n"
        return Response(
            text,
            media_type="text/markdown",
            headers={
                "Content-Disposition": f'attachment; filename="career-draft-v{version_number}.md"'
            },
        )

    @router.delete("/{workspace_id}", status_code=204)
    def delete_workspace(workspace_id: int) -> Response:
        with connect() as conn:
            deleted = conn.execute(
                "DELETE FROM workspaces WHERE id=?", (workspace_id,)
            ).rowcount
        if not deleted:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        return Response(status_code=204)

    return router
