from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .analysis import CareerRequest, analyze_career
from .workspace import create_router, initialize

APP_NAME = "AI Career Copilot"
DB_FILE = Path(__file__).resolve().parent.parent / "data" / "app.sqlite"
STATIC = Path(__file__).resolve().parent / "static"


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(DB_FILE, timeout=5)) as conn, conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA secure_delete=ON")
        yield conn


@asynccontextmanager
async def lifespan(_: FastAPI):
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS records (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        initialize(conn)
    yield


app = FastAPI(title=APP_NAME, version="0.1.0", lifespan=lifespan)
app.include_router(create_router(_connect))
app.mount("/static", StaticFiles(directory=STATIC, check_dir=False), name="static")


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health():
    with _connect() as conn:
        (record_count,) = conn.execute("SELECT count(*) FROM records").fetchone()
    return {"ok": True, "app": APP_NAME, "records": record_count}


@app.get("/", response_class=FileResponse)
def home():
    return FileResponse(STATIC / "index.html")


@app.post("/api/analyze")
def analyze(request: CareerRequest, persist: bool = True):
    result = analyze_career(request)
    if persist:
        summary = {
            key: result[key]
            for key in ("match_score", "matched_keywords", "keyword_gaps")
        }
        with _connect() as conn:
            conn.execute(
                "INSERT INTO records (kind, title, payload, created_at) VALUES (?, ?, ?, ?)",
                (
                    "analysis",
                    request.role,
                    json.dumps(summary),
                    datetime.now(UTC).isoformat(),
                ),
            )
    return result
