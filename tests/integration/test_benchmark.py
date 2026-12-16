"""Benchmark fairness and ledger controls, using only synthetic provider responses."""

import json
import signal
from pathlib import Path

import pytest

from focuswitness import benchmark, evidence
from focuswitness.benchmark_metrics import aggregate, summarize
from focuswitness.benchmark_mock import respond
from focuswitness.config import GEMINI_MODEL
from focuswitness.contracts import Anchor, SemanticTarget
from focuswitness.corpus import verify_corpus_freeze
from focuswitness.errors import FocusWitnessError, IntegrityError
from focuswitness.fixtures import snapshot
from focuswitness.state import CancelInvestigationEvent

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


@pytest.mark.parametrize("failure", ["original-seal", "linked-seal"])
def test_integrity_failure_is_journaled_before_scheduler_pauses(tmp_path, monkeypatch, failure):
    out = tmp_path / "integrity-stop"
    protocol = benchmark.prepare(ROOT, DEV, PROFILE, out, repetitions=1, mock=True)
    assert len(protocol.schedule) == 8
    seen = []

    def fail(_root, current, item, *_):
        seen.append(item.attempt)
        if failure == "original-seal":
            raise IntegrityError("Injected sealing failure")
        partial = benchmark._interrupted(out, current, item, "application-error")
        return partial.model_copy(update={"reordered_verdict": "integrity-error"})

    monkeypatch.setattr(benchmark, "trial", fail)
    status = benchmark.execute(ROOT, out, PROFILE)
    first = protocol.schedule[0]
    assert status["paused"] and status["finished"] == 1 and status["unrun"] == 7
    assert seen == [first.attempt]
    entry = benchmark.entries_at(out, protocol)[first.attempt]
    assert entry.trial.result.failure == "integrity-error" or (
        entry.trial.reordered_verdict == "integrity-error"
    )


def test_heldout_verifies_hashes_without_loading_oracle_values():
    inventory = verify_corpus_freeze(
        project_root=ROOT,
        expected_freeze_hash=benchmark.FREEZE_HASH,
        load_oracles=False,
    )
    assert len(inventory["heldout_cases"]) == 6
    assert all(item["oracle"] is None for item in inventory["heldout_cases"].values())


@pytest.mark.parametrize("interruption", ["seal-failure", "absorbed-sigint"])
def test_cancellation_pauses_and_resume_only_claims_unstarted_ids(
    tmp_path, monkeypatch, interruption
):
    out = tmp_path / "cancel"
    protocol = benchmark.prepare(ROOT, DEV, PROFILE, out, repetitions=1, mock=True)
    first = protocol.schedule[0]
    seen = []

    def cancel(root, current, item, *_):
        seen.append(item.attempt)
        run = evidence.create_run(root, case_id=item.case_id, mode="mock", run_id=item.attempt)
        if interruption == "absorbed-sigint":
            try:
                signal.raise_signal(signal.SIGINT)
            except KeyboardInterrupt:
                return benchmark._interrupted(out, current, item, "integrity-error")
        run.apply_transition(0, CancelInvestigationEvent())
        original = evidence.write_private

        def fail_result(fd, name, data):
            if name == "result.json":
                raise OSError("injected seal failure")
            original(fd, name, data)

        with monkeypatch.context() as injected:
            injected.setattr(evidence, "write_private", fail_result)
            evidence.finalize(run)

    monkeypatch.setattr(benchmark, "trial", cancel)
    paused = benchmark.execute(ROOT, out, PROFILE)
    assert paused["paused"] and paused["finished"] == 1 and paused["unrun"] == 7
    assert seen == [first.attempt]
    measured = benchmark.entries_at(out, protocol)[first.attempt].trial
    assert measured.result.terminal == "cancelled" and measured.result.failure == "user-cancelled"
    assert not measured.result.valid_export and measured.evidence_hash is None
    partial = out / measured.result.evidence_ref
    partial_bytes = partial.read_bytes()
    assert not (partial.parent / "manifest.json").exists()
    if interruption == "seal-failure":
        assert b"evidence.sealing" in partial_bytes
    original_ledger = (out / "attempts.jsonl").read_bytes()

    def remaining(_root, current, item, *_):
        seen.append(item.attempt)
        return benchmark._interrupted(out, current, item, "application-error")

    monkeypatch.setattr(benchmark, "trial", remaining)
    resumed = benchmark.execute(ROOT, out, PROFILE)
    assert resumed["finished"] == 8 and resumed["unrun"] == 0
    assert seen == [item.attempt for item in protocol.schedule]
    assert (out / "attempts.jsonl").read_bytes().startswith(original_ledger)
    assert partial.read_bytes() == partial_bytes


def test_one_development_case_freezes_exactly_two_model_attempts(tmp_path, monkeypatch):
    out = tmp_path / "qualification"
    protocol = benchmark.prepare(
        ROOT, DEV, PROFILE, out, dev_case="dev-01", arms=("B", "C"), repetitions=1, mock=True
    )
    assert [(item.case_id, item.arm) for item in protocol.schedule] == [
        ("dev-01", "B"),
        ("dev-01", "C"),
    ]
    assert protocol.request_ceiling == 9
    monkeypatch.setattr(
        benchmark,
        "trial",
        lambda _root, protocol, item, *_: benchmark._interrupted(
            out, protocol, item, "application-error"
        ),
    )
    assert benchmark.execute(ROOT, out, PROFILE)["finished"] == 2
    with pytest.raises(FocusWitnessError, match="frozen development split"):
        benchmark.prepare(
            ROOT,
            ROOT / "cases/heldout/manifest.json",
            PROFILE,
            tmp_path / "rejected",
            dev_case="dev-01",
            arms=("B", "C"),
            repetitions=1,
        )


def test_unanswered_request_start_preserves_cooldown(tmp_path):
    out = tmp_path / "cooldown"
    protocol = benchmark.prepare(ROOT, DEV, PROFILE, out, repetitions=1, mock=True)
    item = next(item for item in protocol.schedule if item.arm == "B")
    run = evidence.create_run(out / "runs", case_id=item.case_id, mode="mock", run_id=item.attempt)
    run.append_event(
        event_type="exploration.sdk-diagnostic",
        payload={"category": "request-started", "request_index": 1},
    )
    result = benchmark._interrupted(out, protocol, item, "interrupted")
    with benchmark._ledger(out, protocol) as (_, record):
        record(item)
        record(item, result)
    entry = benchmark.entries_at(out, protocol)[item.attempt]
    assert not entry.trial.wires
    assert benchmark._provider_activity(out, entry)
    assert 0 < benchmark._cooldown(entry, protocol) <= protocol.request_interval_seconds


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
