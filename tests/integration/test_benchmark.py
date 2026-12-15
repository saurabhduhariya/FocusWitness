"""Benchmark fairness and ledger controls, using only synthetic provider responses."""

import json
from pathlib import Path

import pytest

from focuswitness import benchmark
from focuswitness.benchmark_metrics import aggregate, summarize
from focuswitness.benchmark_mock import respond
from focuswitness.config import GEMINI_MODEL
from focuswitness.contracts import Anchor, SemanticTarget
from focuswitness.corpus import verify_corpus_freeze
from focuswitness.errors import FocusWitnessError
from focuswitness.fixtures import snapshot

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "examples/gemini.json"
DEV = ROOT / "cases/dev/manifest.json"
pytestmark = pytest.mark.integration


def test_seeded_schedule_reconciles_full_and_reduced_protocols():
    cases = tuple(f"case-{i}" for i in range(6))
    for reps, scheduled, calls in ((1, 24, 54), (3, 48, 162)):
        items = benchmark.schedule(cases, ("A", "B", "C"), reps, 17)
        assert items == benchmark.schedule(tuple(reversed(cases)), ("A", "B", "C"), reps, 17)
        assert items != benchmark.schedule(cases, ("A", "B", "C"), reps, 18)
        assert len(items) == len({item.attempt for item in items}) == scheduled
        assert sum(benchmark.REQUEST_CAPS[item.arm] for item in items) == calls
        model_pairs = [item for item in items if item.arm != "A"]
        for index in range(0, len(model_pairs), 2):
            first, second = model_pairs[index : index + 2]
            assert (first.case_id, first.rep) == (second.case_id, second.rep)
            assert {first.arm, second.arm} == {"B", "C"}
            assert first.arm == ("B" if index % 4 == 0 else "C")


def test_unrun_attempts_are_visible_and_interrupted_claim_is_not_replaced(tmp_path, monkeypatch):
    out = tmp_path / "resume"
    protocol = benchmark.prepare(ROOT, DEV, PROFILE, out, repetitions=1, mock=True)
    first = protocol.schedule[0]
    with benchmark._ledger(out, protocol) as (_, record):
        record(first)
    before = (out / "attempts.jsonl").read_bytes()
    initial = summarize(ROOT, out)
    assert initial["finished"] == 0 and initial["unrun"] == 7
    rows = {row["attempt"]: row for row in initial["attempts"]}
    assert rows[first.attempt]["actual"] == "interrupted"
    assert aggregate(list(rows.values()))["completion"]["denominator"] == 8

    seen = []

    def fail(_root, current, item, *_args):
        seen.append(item.attempt)
        failed = benchmark._interrupted(out, current, item, "provider-unavailable")
        if item.arm == "B":
            from focuswitness.sdk import WireRequestCapture

            wire = WireRequestCapture(
                request_index=1,
                input_bytes=123,
                model=GEMINI_MODEL,
                http_status=429,
                rate_limit="TPD",
                retry_after_seconds=600,
            )
            return failed.model_copy(
                update={
                    "wires": (wire,),
                    "result": failed.result.model_copy(update={"requests": 1, "bytes": 123}),
                }
            )
        return failed

    monkeypatch.setattr(benchmark, "trial", fail)
    result = benchmark.execute(ROOT, out, PROFILE)
    assert first.attempt not in seen and result["paused"] and result["unrun"] > 0
    assert (out / "attempts.jsonl").read_bytes().startswith(before)
    records = benchmark.entries_at(out, protocol)
    assert records[first.attempt].trial.result.failure == "interrupted"
    assert len(seen) == 1 and sum(len(row.trial.wires) for row in records.values()) == 1
    data = summarize(ROOT, out)
    assert data["by_arm"]["B"]["provider_error_attempts"] == 1

    with (out / "attempts.jsonl").open("ab") as stream:
        stream.write(before)
    with pytest.raises(FocusWitnessError, match="hash"):
        benchmark.entries_at(out, protocol)


def test_heldout_verifies_hashes_without_loading_oracle_values():
    inventory = verify_corpus_freeze(
        project_root=ROOT,
        expected_freeze_hash=benchmark.FREEZE_HASH,
        load_oracles=False,
    )
    assert len(inventory["heldout_cases"]) == 6
    assert all(item["oracle"] is None for item in inventory["heldout_cases"].values())


@pytest.mark.browser
@pytest.mark.sdk_offline
@pytest.mark.parametrize("arm", ["A", "B", "C"])
def test_each_arm_rejects_wrong_focus_failure_with_the_same_scorer(tmp_path, arm):
    data = verify_corpus_freeze(project_root=ROOT)["dev_cases"]["dev-01"]
    case, intake = data["case_spec"], data["intake"]
    candidate, reference = (
        snapshot(source, build_id=build.id, project_root=ROOT, expected_tree_hash=build.tree_hash)
        for source, build in (
            (intake.candidate, case.candidate),
            (intake.reference, case.reference),
        )
    )
    wrong = SemanticTarget(
        role="button",
        name="Edit",
        anchor=Anchor(kind="row_header", name="Wrong disclosed destination"),
    )
    expected = data["oracle"].expected.model_copy(update={"reported_wrong": wrong})
    out = tmp_path / "comparison"
    protocol = benchmark.prepare(ROOT, DEV, PROFILE, out, repetitions=1, mock=True)
    item = next(
        item for item in protocol.schedule if item.case_id == case.case_id and item.arm == arm
    )
    measured = benchmark.trial(
        out / "runs", protocol, item, case, expected, candidate, reference, PROFILE, _blind_provider
    )
    assert measured.result.terminal == "INCONCLUSIVE"
    assert measured.result.failure == "different-mismatch"
    assert measured.proof.candidate.status == "ERROR"
    assert measured.proof.candidate.stage == "final"
    assert measured.artifact_hash is None
    assert not measured.result.valid_export
    assert measured.initial_hash and measured.result.selected is not None
    assert measured.result.requests == len(measured.wires)
    if arm == "A":
        assert not measured.wires
    elif arm == "B":
        assert len(measured.wires) == 1 and not measured.wires[0].tool_names
    else:
        assert any("describe_controls" in w.tool_names for w in measured.wires)
        assert any("try_path" in w.tool_names for w in measured.wires)
    assert measured.result.tokens_in == 100 * len(measured.wires)


def _blind_provider(index, request):
    wire = json.dumps(request)
    for forbidden in (
        "oracle_ref",
        "expected_verdict",
        "different-mismatch",
        "fixtures/dev/",
        "cases/dev/",
        "dev-01",
    ):
        assert forbidden not in wire
    return respond(index, request)
