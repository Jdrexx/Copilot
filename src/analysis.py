from __future__ import annotations

import re
from collections.abc import Iterator

from pydantic import BaseModel, Field, field_validator


class CareerRequest(BaseModel):
    resume: str = Field(min_length=20, max_length=100_000)
    job_description: str = Field(min_length=20, max_length=100_000)
    company: str = Field(default="Target Company", max_length=200)
    role: str = Field(default="Target Role", max_length=200)

    @field_validator("resume", "job_description")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if len(value.strip()) < 20:
            raise ValueError(
                "Enter at least 20 characters excluding surrounding whitespace."
            )
        return value

    @field_validator("company", "role")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        return value.strip()


SKILLS = {
    "python": ("python",),
    "javascript": ("javascript", "js"),
    "typescript": ("typescript",),
    "java": ("java",),
    "c++": ("c++",),
    "c#": ("c#", "c sharp"),
    ".net": (".net", "dotnet"),
    "go": ("golang", "go"),
    "rust": ("rust",),
    "node.js": ("node.js", "nodejs"),
    "fastapi": ("fastapi",),
    "django": ("django",),
    "react": ("react", "react.js", "reactjs"),
    "vue": ("vue", "vue.js"),
    "graphql": ("graphql",),
    "rest": ("rest api", "rest apis", "restful"),
    "sql": ("sql", "structured query language"),
    "postgresql": ("postgresql", "postgres"),
    "sqlite": ("sqlite",),
    "mysql": ("mysql",),
    "redis": ("redis",),
    "mongodb": ("mongodb",),
    "docker": ("docker",),
    "kubernetes": ("kubernetes", "k8s"),
    "terraform": ("terraform",),
    "aws": ("aws", "amazon web services"),
    "azure": ("azure",),
    "google cloud": ("google cloud platform", "google cloud", "gcp"),
    "linux": ("linux",),
    "git": ("git",),
    "ci/cd": ("ci/cd", "continuous integration", "continuous delivery"),
    "github actions": ("github actions",),
    "machine learning": ("machine learning",),
    "data analysis": ("data analysis", "data analytics"),
    "excel": ("microsoft excel", "excel"),
    "tableau": ("tableau",),
    "power bi": ("power bi",),
    "project management": ("project management",),
    "salesforce": ("salesforce",),
    "customer success": ("customer success",),
    "accessibility": ("accessibility", "wcag"),
    "automation": ("automation",),
}
ALIASES = {alias: skill for skill, aliases in SKILLS.items() for alias in aliases}
TERMS = "|".join(re.escape(alias) for alias in sorted(ALIASES, key=len, reverse=True))
SKILL_RE = re.compile(rf"(?<![\w+#])(?:{TERMS})(?![\w+#])", re.IGNORECASE)
CLAUSE_RE = re.compile(r"[^\r\n]+?(?:[.!?](?=\s|$)|(?=\r|\n|$))")
NEGATIVE_RE = re.compile(
    r"\b(?:no|not|never|without|lack(?:s|ing)?|learning|beginner in|interested in|seeking to learn)\b",
    re.IGNORECASE,
)
AFTER_NEGATIVE_RE = re.compile(
    r"^\s*(?:experience\s+)?(?:not|isn't|is not)\b", re.IGNORECASE
)


def _citations(text: str) -> Iterator[tuple[str, dict, bool]]:
    for clause in CLAUSE_RE.finditer(text):
        quote = clause.group().strip()
        start = clause.start() + len(clause.group()) - len(clause.group().lstrip())
        for term in SKILL_RE.finditer(quote):
            raw = term.group()
            if raw.lower() == "go" and raw not in {"Go", "GO"}:
                continue
            limited = bool(
                NEGATIVE_RE.search(quote[max(0, term.start() - 50) : term.start()])
                or AFTER_NEGATIVE_RE.match(quote[term.end() :])
            )
            yield (
                ALIASES[raw.lower()],
                {
                    "text": quote,
                    "start": start,
                    "end": start + len(quote),
                    "term": raw,
                },
                limited,
            )


def analyze_career(request: CareerRequest) -> dict:
    requirements: dict[str, dict] = {}
    for skill, quote, limited in _citations(request.job_description):
        if not limited:
            requirements.setdefault(skill, quote)
    supported: dict[str, dict] = {}
    limited_skills: set[str] = set()
    for skill, quote, limited in _citations(request.resume):
        if limited:
            limited_skills.add(skill)
        else:
            supported.setdefault(skill, quote)

    matches = [skill for skill in requirements if skill in supported]
    gaps = [skill for skill in requirements if skill not in supported]
    suggestions = [
        {
            "skill": skill,
            "draft": supported[skill]["text"],
            "resume_evidence": supported[skill],
            "requirement": requirements[skill],
        }
        for skill in matches
    ]
    evidence_lines = list(dict.fromkeys(item["draft"] for item in suggestions))
    company = " ".join(request.company.split()) or "Target Company"
    role = " ".join(request.role.split()) or "Target Role"
    examples = (
        "\n\n".join(evidence_lines[:3]) or "[Add a relevant example from your resume.]"
    )
    cover_letter = (
        f"Dear Hiring Team,\n\nI am applying for the {role} role at {company}. "
        f"Here are examples from my resume that relate to this role.\n\n{examples}"
        "\n\nI would welcome the opportunity to discuss the role.\n\nSincerely,\n[Your Name]"
    )
    return {
        "match_score": round(len(matches) * 100 / max(1, len(requirements))),
        "matched_keywords": matches,
        "keyword_gaps": gaps,
        "suggested_bullets": evidence_lines,
        "cover_letter": cover_letter,
        "suggestions": suggestions,
        "requirements": [
            {
                "skill": skill,
                "quote": quote,
                "status": "matched"
                if skill in supported
                else "limited"
                if skill in limited_skills
                else "missing",
            }
            for skill, quote in requirements.items()
        ],
        "scoring": {
            "matched": len(matches),
            "considered": len(requirements),
            "method": "recognized job skills with affirmative resume evidence divided by recognized job skills",
        },
    }
