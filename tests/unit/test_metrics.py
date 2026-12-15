"""Failures and unrun attempts retain their intended denominators."""

from pathlib import Path

from focuswitness.benchmark import Attempt, Trial
from focuswitness.benchmark_metrics import aggregate, ratio, score
from focuswitness.contracts import BenchmarkResult
from focuswitness.corpus import verify_corpus_freeze


def test_zero_denominators_have_no_rate():
    result = aggregate([])
    assert (
        result["positive_recall"]
        == ratio(0, 0)
        == {"numerator": 0, "denominator": 0, "value": None}
    )
    assert result["observed_requests_per_positive_success"] is None


def test_failures_on_repeated_positive_stay_in_denominator_and_unrun_do_not():
    root = Path(__file__).resolve().parents[2]
    oracle = verify_corpus_freeze(project_root=root)["dev_cases"]["dev-01"]["oracle"]
    attempt_id = "00000000-0000-4000-8000-000000000001"
    item = Attempt(attempt=attempt_id, case_id=oracle.case_id, arm="B", rep=1)
    failure = Trial(
        result=BenchmarkResult(
            attempt=attempt_id,
            case_id=oracle.case_id,
            arm="B",
            rep=1,
            config_hash="0" * 64,
            terminal="error",
            valid_export=False,
            elapsed_ms=10,
            requests=0,
            failure="provider-unavailable",
            evidence_ref="attempts.jsonl",
        )
    )
    rows = [
        score(item, failure, oracle, attempted=True),
        score(item.model_copy(update={"rep": 2}), None, oracle, attempted=True),
        score(item.model_copy(update={"rep": 3}), None, oracle, attempted=False),
    ]
    summary = aggregate(rows)
    assert summary["completion"] == ratio(1, 3)
    assert summary["attempt_coverage"] == ratio(2, 3)
    assert summary["positive_recall"] == ratio(0, 2)
    assert summary["false_negative_rate"] == ratio(2, 2)
    assert summary["provider_error_attempts"] == 1
    assert summary["errors"] == 2
