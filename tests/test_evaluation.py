import json

from src.evaluate import DEFAULT_DATASET, evaluate


def test_labeled_cases_measure_unsupported_suggestions_and_recall():
    result = evaluate(json.loads(DEFAULT_DATASET.read_text(encoding="utf-8")))

    assert result["cases"] == 4
    assert result["unsupported_suggestions"] == 0
    assert result["recognized_skill_recall"] >= 0.9
    assert result["supported_skill_recall"] >= 0.8
