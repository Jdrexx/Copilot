from __future__ import annotations

import json
from pathlib import Path

from .analysis import CareerRequest, analyze_career

DEFAULT_DATASET = (
    Path(__file__).resolve().parent.parent / "evaluation" / "synthetic_cases.json"
)


def evaluate(cases: list[dict]) -> dict:
    total = {
        "cases": len(cases),
        "recognized": 0,
        "required": 0,
        "supported": 0,
        "expected_supported": 0,
        "unsupported_suggestions": 0,
    }
    misses = []
    for case in cases:
        source = CareerRequest.model_validate(case["source"])
        result = analyze_career(source)
        required = set(case["job_skills"])
        expected = set(case["supported_skills"])
        recognized = {item["skill"] for item in result["requirements"]}
        supported = set(result["matched_keywords"])
        unsupported = [
            item["skill"]
            for item in result["suggestions"]
            if not _supported(item, expected, source)
        ]
        total["recognized"] += len(required & recognized)
        total["required"] += len(required)
        total["supported"] += len(expected & supported)
        total["expected_supported"] += len(expected)
        total["unsupported_suggestions"] += len(unsupported)
        if required - recognized or expected - supported or unsupported:
            misses.append(
                {
                    "case": case["id"],
                    "job_skills": sorted(required - recognized),
                    "resume_skills": sorted(expected - supported),
                    "unsupported_suggestions": unsupported,
                }
            )
    return {
        **total,
        "recognized_skill_recall": total["recognized"] / max(1, total["required"]),
        "supported_skill_recall": total["supported"]
        / max(1, total["expected_supported"]),
        "misses": misses,
    }


def _supported(item: dict, expected: set[str], source: CareerRequest) -> bool:
    resume = item["resume_evidence"]
    job = item["requirement"]
    return (
        item["skill"] in expected
        and item["draft"]
        == resume["text"]
        == source.resume[resume["start"] : resume["end"]]
        and job["text"] == source.job_description[job["start"] : job["end"]]
    )


if __name__ == "__main__":
    print(
        json.dumps(
            evaluate(json.loads(DEFAULT_DATASET.read_text(encoding="utf-8"))), indent=2
        )
    )
