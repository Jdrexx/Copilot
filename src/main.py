from __future__ import annotations
import json, re, sqlite3
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

APP_NAME = "AI Career Copilot"
DB_FILE = Path(__file__).resolve().parent.parent / "data" / "app.sqlite"
DB_FILE.parent.mkdir(exist_ok=True)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("pragma journal_mode=wal")
    # A concurrent writer surfaces "database is locked" instantly without this.
    conn.execute("pragma busy_timeout=5000")
    return conn


@asynccontextmanager
async def lifespan(_: FastAPI):
    with _connect() as conn:
        conn.execute(
            "create table if not exists records (id integer primary key autoincrement, kind text not null, title text not null, payload text not null, created_at text not null)"
        )
    yield


app = FastAPI(title=APP_NAME, version="0.1.0", lifespan=lifespan)


def save_record(kind: str, title: str, payload: str) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "insert into records(kind,title,payload,created_at) values (?,?,?,?)",
            (kind, title, payload, datetime.now(timezone.utc).isoformat()),
        )
        return int(cur.lastrowid)


def rows(kind: str | None = None) -> list[dict[str, Any]]:
    with _connect() as conn:
        data = (
            conn.execute(
                "select * from records where kind=? order by id desc", (kind,)
            ).fetchall()
            if kind
            else conn.execute("select * from records order by id desc").fetchall()
        )
    return [dict(r) for r in data]


@app.get("/api/health")
def health():
    return {"ok": True, "app": APP_NAME, "records": len(rows())}


@app.get("/", response_class=HTMLResponse)
def home():
    return INDEX_HTML


class CareerRequest(BaseModel):
    resume: str = Field(..., min_length=20, max_length=100_000)
    job_description: str = Field(..., min_length=20, max_length=100_000)
    company: str = Field(default="Target Company", max_length=200)
    role: str = Field(default="Target Role", max_length=200)


STOP = {
    "the",
    "and",
    "for",
    "with",
    "you",
    "are",
    "that",
    "this",
    "from",
    "have",
    "will",
    "your",
    "our",
    "but",
    "not",
    "all",
    "can",
    "has",
    "into",
    "job",
    "role",
    "work",
    "experience",
    "using",
    "etc",
}


def keywords(text: str) -> Counter:
    return Counter(
        w.lower()
        for w in re.findall(r"[A-Za-z][A-Za-z+#.]{2,}", text)
        if w.lower() not in STOP
    )


def _clean_field(value: str) -> str:
    """Strip whitespace and control characters from a short text field."""
    return re.sub(r"\s+", " ", value).strip()


@app.post("/api/analyze")
def analyze(req: CareerRequest):
    resume_kw = keywords(req.resume)
    job_kw = keywords(req.job_description)
    required = [w for w, _ in job_kw.most_common(18)]
    matched = [w for w in required if w in resume_kw]
    gaps = [w for w in required if w not in resume_kw][:8]
    score = round((len(matched) / max(len(required), 1)) * 100)
    bullets = [
        f"Emphasized {w} experience with measurable business impact."
        for w in matched[:5]
    ] or ["Add quantified bullets tied to the target role."]
    company = _clean_field(req.company) or "Target Company"
    role = _clean_field(req.role) or "Target Role"
    cover = (
        f"Dear Hiring Team,\n\n"
        f"I am excited to apply for the {role} role at {company}. "
        f"My background aligns with your needs around "
        f"{', '.join(matched[:5]) or 'problem solving, communication, and execution'}. "
        f"I would bring a practical, automation-focused approach and a track record "
        f"of turning messy workflows into organized deliverables.\n\n"
        f"Sincerely,\nJon"
    )
    result = {
        "match_score": score,
        "matched_keywords": matched,
        "keyword_gaps": gaps,
        "suggested_bullets": bullets,
        "cover_letter": cover,
    }
    save_record("analysis", role, json.dumps(result))
    return result


INDEX_HTML = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Career Copilot</title><style>body{font-family:Inter,Arial,sans-serif;background:#0f172a;color:#e5e7eb;margin:0}main{max-width:980px;margin:auto;padding:32px}.card{background:#111827;border:1px solid #334155;border-radius:18px;padding:24px;margin:18px 0}h1{font-size:42px}textarea,input{width:100%;box-sizing:border-box;border-radius:12px;border:1px solid #475569;background:#020617;color:#e5e7eb;padding:14px;margin:8px 0}button{background:#22c55e;color:#04130a;border:0;border-radius:12px;padding:12px 18px;font-weight:700}pre{white-space:pre-wrap;background:#020617;border-radius:12px;padding:16px}.pill{background:#1e293b;border:1px solid #475569;border-radius:999px;padding:6px 10px}</style></head><body><main><div class="card"><span class="pill">career services</span><h1>AI Career Copilot</h1><p>Analyze a resume against a job description and generate ATS keywords, gaps, bullets, and a cover letter draft.</p><ul><li>Resume/job description analyzer</li><li>Keyword overlap scoring</li><li>Skill gap detection</li><li>Improved resume bullet suggestions</li><li>Cover letter draft generator</li></ul></div><div class="card"><h2>Live API Demo</h2><textarea id="input" rows="7">Python FastAPI React automation OCR data projects and client communications.</textarea><textarea id="input2" rows="4">Need Python FastAPI React SQL automation engineer for document workflows.</textarea><button onclick="runDemo()">Run Demo</button><pre id="out">Click Run Demo to call the FastAPI backend.</pre></div><div class="card"><h2>API</h2><p>Health: <code>/api/health</code> · Docs: <code>/docs</code></p></div><script>async function runDemo(){const res = await (fetch(\'/api/analyze\',{method:\'POST\',headers:{\'Content-Type\':\'application/json\'},body:JSON.stringify({company:\'Acme\',role:\'Software Intern\',resume:document.getElementById(\'input\').value,job_description:document.getElementById(\'input2\').value})})); const data = await res.json(); document.getElementById(\'out\').textContent = JSON.stringify(data,null,2);}</script></main></body></html>'