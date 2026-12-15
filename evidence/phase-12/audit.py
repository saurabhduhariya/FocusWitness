"""Read-only cross-check of a frozen Phase 12 summary against its evidence."""

import json
import sys
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from focuswitness.benchmark import FREEZE_HASH, entries_at, protocol_at
from focuswitness.contracts import canonical_json_bytes
from focuswitness.corpus import verify_corpus_freeze
from focuswitness.evidence import load_events, verify_manifest


def read(path):
    return json.loads(path.read_bytes())


def check_pair(directory, proof, expected_target, expected_dialog):
    final_focus = {}
    for role in ("candidate", "reference"):
        replay = proof[role]
        if not replay or replay["status"] not in ("PASS", "FOCUS_MISMATCH"):
            continue
        trace = read(directory / "traces" / f"{role}.json")
        assert trace["complete"] and not trace["faults"], (directory.name, role)
        stages = {event["stage"]: event for event in trace["events"]}
        assert stages["initial"]["visible_dialog"] is None
        assert stages["activate"]["active"] == expected_target
        assert stages["open"]["inside"] and stages["open"]["visible_dialog"] == expected_dialog
        assert stages["closed"]["visible_dialog"] is None
        assert stages["final"]["invoker_connected"] and not stages["final"]["inside"]
        assert stages["final"]["active"] == replay["actual"]
        final_focus[role] = replay["actual"]
    return final_focus


def check_detached(directory, proof):
    source = (directory / "generated/test_focus.py").read_bytes()
    digest = sha256(source).hexdigest()
    receipt = read(directory / "checks/receipts.json")
    assert receipt["artifact_hash"] == digest and receipt["blocker"] is None
    assert [trial["check"] for trial in receipt["trials"]] == proof["checks"]
    assert len({trial["check"]["execution_id"] for trial in receipt["trials"]}) == 6
    for role, rc, outcome in (("candidate", 1, "focus-fail"), ("reference", 0, "pass")):
        replay = proof[role]
        assert replay["stable"]
        trials = [
            trial
            for trial in receipt["trials"]
            if trial["check"]["build_hash"] == replay["build_hash"]
        ]
        assert {trial["check"]["trial"] for trial in trials} == {1, 2, 3}
        for trial in trials:
            check = trial["check"]
            assert (check["rc"], trial["process_rc"], check["stage"], check["outcome"]) == (
                rc,
                rc,
                "final",
                outcome,
            )
            assert check["actual"] == replay["actual"] and check["expected"] == replay["expected"]
            assert check["file_hash"] == digest and check["node_id"].endswith("::test_focus_return")
            if rc:
                assert check["diagnostic"] == "wrong-focus"
                assert trial["exception_line"] == receipt["assertion_line"]
    return digest


def audit_attempt(root, item, entry, oracle, row):
    expected = oracle.expected.model_dump(mode="json")
    assert row["expected"] == oracle.expected_verdict
    record = {
        "attempt": item.attempt,
        "case": item.case_id,
        "arm": item.arm,
        "reorder": item.reorder,
    }
    if entry is None:
        assert not row["attempted"] and row["actual"] == "unrun"
        return record | {"actual": "unrun"}, []
    directory = root / "runs" / item.attempt
    events = load_events(directory)[0] if (directory / "events.jsonl").exists() else []
    wires = [event.payload for event in events if event.event_type == "exploration.wire"]
    trial = entry.trial
    if trial is None:
        assert row["actual"] == "interrupted" and not row["finished"]
        return record | {"actual": "interrupted", "sealed": False}, wires
    assert canonical_json_bytes(wires) == canonical_json_bytes(trial.wires)
    assert len(wires) == row["requests"]
    intent = read(directory / "intent.json") if (directory / "intent.json").exists() else None
    if intent:
        assert intent["expected"] == expected
    transitions = [
        event.payload["event"] for event in events if event.event_type == "state.transition"
    ]
    result = record | {
        "actual": row["actual"],
        "expected": oracle.expected_verdict,
        "reason": row["reason"],
        "terminal_transition": transitions[-1] if transitions else None,
        "sealed": trial.result.run_id is not None,
        "recorded_requests": len(wires),
    }
    if result["terminal_transition"]:
        result["terminal_transition"] = {
            key: value
            for key, value in result["terminal_transition"].items()
            if key in ("kind", "reason")
        }
    if not result["sealed"]:
        assert row["actual"] == "error" and not row["correct"] and not row["valid_export"]
        assert not (directory / "manifest.json").exists()
        verification = directory / "verification.json"
        if verification.exists():
            partial = read(verification)
            result["unsealed_verification"] = {
                "verdict": partial["verdict"],
                "reason": partial["reason"],
                "detached_exit_codes": [check["rc"] for check in partial["checks"]],
            }
            if partial["verdict"] == "WITNESSED":
                requested = {
                    "role": "button",
                    "name": expected["trigger_name"],
                    "anchor": expected["subject"],
                }
                assert read(directory / "plan.json")["trigger"] == requested
                result["unsealed_verification"]["final_focus"] = check_pair(
                    directory, partial, requested, expected["dialog_name"]
                )
                result["unsealed_verification"]["test_sha256"] = check_detached(directory, partial)
        return result, wires

    bundle = verify_manifest(directory)
    state = bundle.result.state
    assert (
        state.verdict or ("cancelled" if state.investigation_state == "CANCELLED" else "error")
    ) == row["actual"]
    requested = {"role": "button", "name": expected["trigger_name"], "anchor": expected["subject"]}
    plan = read(directory / "plan.json") if "plan.json" in bundle.files else None
    latest_selection = next(
        (
            event.payload
            for event in reversed(events)
            if event.event_type == "exploration.benchmark-selection"
        ),
        None,
    )
    target = plan["trigger"] if plan else latest_selection["target"] if latest_selection else None
    assert (target == requested) == row["correct_target"]
    result["selected_target"] = target
    if plan:
        assert plan["intent_hash"] == intent["intent_hash"]
    proof = read(directory / "verification.json") if "verification.json" in bundle.files else {}
    result["browser_guards"] = [
        event.payload["code"]
        for event in events
        if event.event_type == "tool.returned" and event.payload.get("code")
    ]
    result["plan_validation"] = [
        {
            key: value
            for key, value in event.payload.items()
            if key in ("code", "stage", "reason", "phase", "field")
        }
        for event in events
        if "reject" in event.event_type or "validation" in event.event_type
    ]
    candidate = proof.get("candidate") or {}
    reference = proof.get("reference") or {}
    matched_pair = bool(candidate) and (
        candidate.get("status") == oracle.expected_candidate_status
        and reference.get("status") == oracle.expected_reference_status
        and (
            oracle.expected_failed_stage is None
            or candidate.get("stage") == oracle.expected_failed_stage
        )
    )
    assert matched_pair == row["pair_matches"]
    matching_terminal = row["actual"] == oracle.expected_verdict
    if oracle.expected_verdict in ("WITNESSED", "NO_MISMATCH"):
        correct = (
            matching_terminal
            and matched_pair
            and target == requested
            and proof["reason"] == oracle.expected_reason
        )
    elif oracle.expected_verdict == "NEEDS_CLARIFICATION":
        correct = matching_terminal and state.last_reason == oracle.expected_reason
    else:
        selected_guard = latest_selection and any(
            event.event_type == "tool.returned"
            and event.payload.get("call_id") == latest_selection["call_id"]
            and event.payload.get("code") == oracle.expected_reason
            for event in events
        )
        replay_guard = (
            candidate.get("stage") == oracle.expected_failed_stage
            and candidate.get("reason") == oracle.expected_reason
        )
        correct = matching_terminal and target == requested and (selected_guard or replay_guard)
    assert bool(correct) == row["correct"]
    result["correct_against_oracle"] = bool(correct)
    if proof:
        result["final_focus"] = check_pair(directory, proof, target, expected["dialog_name"])
    if row["actual"] == "WITNESSED":
        result["test_sha256"] = check_detached(directory, proof)
        if trial.reordered_run:
            shuffled = root / "runs" / trial.reordered_run
            shuffled_bundle = verify_manifest(shuffled)
            assert shuffled_bundle.manifest.parent == item.attempt
            if trial.reordered_verdict == "WITNESSED":
                shuffled_proof = read(shuffled / "verification.json")
                check_pair(shuffled, shuffled_proof, target, expected["dialog_name"])
                assert check_detached(shuffled, shuffled_proof) == result["test_sha256"]
                result["reordered_same_bytes"] = True
    return result, wires


def check_ratios(rows, metrics):
    attempted = [row for row in rows if row["attempted"]]
    positives = [row for row in attempted if row["expected"] == "WITNESSED"]
    negatives = [row for row in attempted if row["expected"] != "WITNESSED"]

    def compare(key, cohort, predicate):
        recorded = metrics[key]
        assert (recorded["numerator"], recorded["denominator"]) == (
            sum(predicate(row) for row in cohort),
            len(cohort),
        ), key

    compare("completion", rows, lambda r: r["finished"])
    compare("attempt_coverage", rows, lambda r: r["attempted"])
    compare("correct_disposition", attempted, lambda r: r["correct"])
    compare("positive_recall", positives, lambda r: r["correct"])
    compare("false_negative_rate", positives, lambda r: not r["correct"])
    compare("false_witness_rate", negatives, lambda r: r["actual"] == "WITNESSED")
    compare(
        "target_accuracy",
        [r for r in attempted if r["target_eligible"]],
        lambda r: r["correct_target"],
    )
    compare(
        "pair_discrimination",
        [r for r in attempted if r["pair_defined"]],
        lambda r: r["pair_matches"],
    )
    compare("portable_yield_per_positive", positives, lambda r: r["portable"])
    compare(
        "portable_yield_per_generated",
        [r for r in attempted if r["generated"]],
        lambda r: r["portable"],
    )
    compare(
        "reorder_portability",
        [r for r in attempted if r["valid_export"] and r["supports_reorder"] and not r["reorder"]],
        lambda r: r["portable"],
    )
    for category in ("clean", "ambiguous", "unreachable"):
        compare(category, [r for r in attempted if r[category]], lambda r: r["correct"])


def audit(root, summary):
    protocol = protocol_at(root)
    entries = entries_at(root, protocol)
    ledger = [json.loads(line) for line in (root / "attempts.jsonl").read_bytes().splitlines()]
    claims = [entry for entry in ledger if entry["state"] == "started"]
    assert [entry["attempt"] for entry in claims] == [
        item.attempt for item in protocol.schedule[: len(claims)]
    ]
    cases = verify_corpus_freeze(project_root=Path.cwd(), expected_freeze_hash=FREEZE_HASH)[
        "heldout_cases"
    ]
    audits = []
    wires_by_arm = {arm: [] for arm in protocol.arms}
    rows = summary["attempts"]
    assert len(rows) == len(protocol.schedule) == summary["scheduled"]
    for item, row in zip(protocol.schedule, rows, strict=True):
        assert item.attempt == row["attempt"]
        audited, metered = audit_attempt(
            root, item, entries.get(item.attempt), cases[item.case_id]["oracle"], row
        )
        audits.append(audited)
        wires_by_arm[item.arm].extend(metered)
    wires = [wire for arm_wires in wires_by_arm.values() for wire in arm_wires]
    assert len(wires) <= protocol.request_ceiling
    for arm in protocol.arms:
        check_ratios(
            [r for r in rows if r["arm"] == arm and not r["reorder"]], summary["by_arm"][arm]
        )
    check_ratios([r for r in rows if r["reorder"]], summary["reordered_author_controls"])
    for key, metrics in summary["by_case_arm"].items():
        case, arm = key.split("/")
        check_ratios(
            [r for r in rows if r["case"] == case and r["arm"] == arm and not r["reorder"]], metrics
        )

    return {
        "attempts": audits,
        "claims": len(claims),
        "terminal_rows": len(ledger) - len(claims),
        "ledger_sha256": sha256((root / "attempts.jsonl").read_bytes()).hexdigest(),
        "last_ledger_row_sha256": sha256(
            (root / "attempts.jsonl").read_bytes().splitlines()[-1]
        ).hexdigest()
        if ledger
        else None,
        "ledger_wall_seconds": (
            datetime.fromisoformat(ledger[-1]["at"]) - datetime.fromisoformat(ledger[0]["at"])
        ).total_seconds()
        if ledger
        else None,
        "usage_by_arm": {arm: measure(arm_wires) for arm, arm_wires in wires_by_arm.items()},
    } | measure(wires)


def measure(wires):
    def usage(field):
        known = [wire[field] for wire in wires if wire[field] is not None]
        return {"observed": sum(known), "receipts_with_value": len(known)}

    return {
        "http_statuses": dict(sorted(Counter(str(wire["http_status"]) for wire in wires).items())),
        "rate_limits": [
            {key: wire[key] for key in ("rate_limit", "retry_after_seconds")}
            for wire in wires
            if wire["http_status"] == 429
        ],
        "wire_requests": len(wires),
        "usage": {
            field: usage(field)
            for field in ("prompt_tokens", "completion_tokens", "thinking_tokens", "total_tokens")
        },
        "output_excluding_thinking_reported": sum(
            wire["completion_tokens"] - wire["thinking_tokens"]
            for wire in wires
            if wire["completion_tokens"] is not None and wire["thinking_tokens"] is not None
        ),
        "output_excluding_thinking_receipts": sum(
            wire["completion_tokens"] is not None and wire["thinking_tokens"] is not None
            for wire in wires
        ),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1])
    summary = read(Path(sys.argv[2]))
    print(json.dumps(audit(root, summary), indent=2, sort_keys=True))
