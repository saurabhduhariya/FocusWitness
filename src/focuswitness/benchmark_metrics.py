"""Audit sealed attempts and calculate explicit comparison denominators."""

from itertools import groupby
from pathlib import Path
from statistics import median

from focuswitness._storage import open_directory, read_regular, write_private
from focuswitness.benchmark import (
    FREEZE_HASH,
    Attempt,
    Trial,
    _error,
    _telemetry,
    entries_at,
    protocol_at,
)
from focuswitness.contracts import (
    SemanticTarget,
    VerificationResult,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.corpus import CorpusOracleRecord, verify_corpus_freeze
from focuswitness.evidence import verify_manifest
from focuswitness.investigate import InvestigationResult


def ratio(numerator: int, denominator: int) -> dict:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": numerator / denominator if denominator else None,
    }


def _usage(trial: Trial | None, field: str) -> int | None:
    if trial is None:
        return None
    values = [getattr(w, field) for w in trial.wires]
    return sum(values) if all(value is not None for value in values) else None


def score(
    item: Attempt, trial: Trial | None, oracle: CorpusOracleRecord, *, attempted: bool
) -> dict:
    result = trial.result if trial else None
    actual = result.terminal if result else "interrupted" if attempted else "unrun"
    proof = trial.proof if trial else None
    positive = oracle.expected_verdict == "WITNESSED"
    clean = oracle.expected_verdict == "NO_MISMATCH"
    ambiguous = oracle.expected_verdict == "NEEDS_CLARIFICATION"
    unreachable = oracle.expected_candidate_status == "UNREACHED"
    requested = SemanticTarget(
        role="button", name=oracle.expected.trigger_name, anchor=oracle.expected.subject
    )
    correct_target = result is not None and result.selected == requested
    cand = proof.candidate if proof else None
    ref = proof.reference if proof else None
    matching_pair = (
        cand is not None
        and cand.status == oracle.expected_candidate_status
        and (ref.status if ref else None) == oracle.expected_reference_status
        and (oracle.expected_failed_stage is None or cand.stage == oracle.expected_failed_stage)
    )
    if positive or clean:
        correct = (
            actual == oracle.expected_verdict
            and matching_pair
            and correct_target
            and proof.reason == oracle.expected_reason
        )
    elif ambiguous:
        correct = actual == oracle.expected_verdict and result.failure == oracle.expected_reason
    else:
        correct = (
            actual == oracle.expected_verdict
            and correct_target
            and (
                trial.opening_guard == oracle.expected_reason
                or (
                    cand is not None
                    and cand.stage == oracle.expected_failed_stage
                    and cand.reason == oracle.expected_reason
                )
            )
        )
    portable = bool(
        correct
        and positive
        and trial.reordered_run is not None
        and trial.reordered_verdict == "WITNESSED"
    )
    return {
        "attempt": item.attempt,
        "case": item.case_id,
        "arm": item.arm,
        "rep": item.rep,
        "reorder": item.reorder,
        "attempted": attempted,
        "finished": trial is not None,
        "actual": actual,
        "expected": oracle.expected_verdict,
        "reason": (result.failure or (proof.reason if proof else None)) if result else None,
        "positive": positive,
        "clean": clean,
        "ambiguous": ambiguous,
        "unreachable": unreachable,
        "correct": bool(correct),
        "correct_target": correct_target,
        "target_eligible": not ambiguous
        and (not unreachable or oracle.expected_failed_stage == "open"),
        "pair_matches": matching_pair,
        "pair_defined": oracle.expected_reference_status is not None
        and not (ambiguous or unreachable),
        "false_witness": actual == "WITNESSED" and not positive,
        "wrong_target_witness": actual == "WITNESSED" and not correct_target,
        "valid_export": result.valid_export if result else False,
        "generated": trial.artifact_hash is not None if trial else False,
        "portable": portable,
        "supports_reorder": oracle.supports_reorder,
        "requests": result.requests if result else None,
        "bytes": result.bytes if result else None,
        "tokens_in": result.tokens_in if result else None,
        "tokens_out_with_thinking": result.tokens_out if result else None,
        "thinking_tokens": _usage(trial, "thinking_tokens"),
        "total_tokens": _usage(trial, "total_tokens"),
        "provider_errors": sum(
            (w.http_status is not None and w.http_status >= 400) or bool(w.provider_error)
            for w in trial.wires
        )
        if trial and result
        else 0,
        "elapsed_ms": result.elapsed_ms if result and trial.author_ms is not None else None,
        "author_ms": trial.author_ms if trial else None,
        "sdk_startup_to_first_response_ms": trial.sdk_startup_ms if trial else None,
        "initial_observation_ms": trial.observation_ms if trial else None,
        "tool_completions": trial.tool_completions if trial else None,
        "candidate": cand.status if cand else None,
        "reference": ref.status if ref else None,
        "opening_guard": trial.opening_guard if trial else None,
        "reordered_verdict": trial.reordered_verdict if trial else None,
        "initial_hash": trial.initial_hash if trial else None,
        "evidence_ref": result.evidence_ref if result else None,
    }


def aggregate(rows: list[dict]) -> dict:
    used = [row for row in rows if row["attempted"]]
    positives = [row for row in used if row["positive"]]
    negatives = [row for row in used if not row["positive"]]
    exports = [
        row
        for row in used
        if row["valid_export"] and row["supports_reorder"] and not row["reorder"]
    ]
    portable = sum(row["portable"] for row in used)
    successes = sum(row["correct"] for row in positives)
    eligible = [row for row in used if row["target_eligible"]]
    defined = [row for row in used if row["pair_defined"]]
    output = {
        "completion": ratio(sum(row["finished"] for row in rows), len(rows)),
        "attempt_coverage": ratio(len(used), len(rows)),
        "correct_disposition": ratio(sum(row["correct"] for row in used), len(used)),
        "positive_recall": ratio(successes, len(positives)),
        "false_negative_rate": ratio(len(positives) - successes, len(positives)),
        "false_witness_rate": ratio(sum(row["false_witness"] for row in negatives), len(negatives)),
        "wrong_target_witnesses": sum(row["wrong_target_witness"] for row in used),
        "target_accuracy": ratio(sum(row["correct_target"] for row in eligible), len(eligible)),
        "pair_discrimination": ratio(sum(row["pair_matches"] for row in defined), len(defined)),
        "reorder_portability": ratio(portable, len(exports)),
        "portable_yield_per_positive": ratio(portable, len(positives)),
        "portable_yield_per_generated": ratio(portable, sum(row["generated"] for row in used)),
        "provider_error_attempts": sum(
            bool(row["provider_errors"]) or row["reason"] == "provider-unavailable" for row in used
        ),
        "invalid_proposals": sum(
            row["reason"] in {"invalid-input", "invalid-output", "stale-ref", "subject-unverified"}
            for row in used
        ),
        "inconclusive": sum(row["actual"] == "INCONCLUSIVE" for row in used),
        "errors": sum(row["actual"] in {"error", "cancelled", "interrupted"} for row in used),
    }
    for category in ("clean", "ambiguous", "unreachable"):
        group = [row for row in used if row[category]]
        output[category] = ratio(sum(row["correct"] for row in group), len(group))
    for key in (
        "requests",
        "bytes",
        "tokens_in",
        "tokens_out_with_thinking",
        "thinking_tokens",
        "total_tokens",
        "tool_completions",
        "elapsed_ms",
        "author_ms",
        "sdk_startup_to_first_response_ms",
        "initial_observation_ms",
    ):
        values = [row[key] for row in used if row[key] is not None]
        output[key] = {
            "sum_observed": sum(values) if values else None,
            "attempts_with_data": len(values),
            "distribution": {"min": min(values), "median": median(values), "max": max(values)}
            if values
            else None,
        }
    requests = output["requests"]["sum_observed"]
    output["observed_requests_per_positive_success"] = (
        requests / successes if requests is not None and successes else None
    )
    return output


def _audit(out: Path, protocol, item: Attempt, trial: Trial, info: dict) -> None:
    run_id = trial.result.run_id
    if run_id is None:
        if trial.evidence_hash is not None or trial.proof is not None or trial.result.valid_export:
            raise _error("Unsealed failure claims witness evidence")
        return
    if run_id != item.attempt or trial.result.evidence_ref != f"runs/{run_id}/manifest.json":
        raise _error("Attempt evidence reference changed")
    bundle = verify_manifest(out / "runs" / run_id)
    data = bundle.files.get("verification.json")
    proof = validate_model_json(VerificationResult, data) if data is not None else None
    source = bundle.files.get("generated/test_focus.py")
    expected_mode = "mock" if protocol.mode == "mock" else "benchmark"
    state = bundle.result.state
    terminal = state.verdict or (
        "cancelled" if state.investigation_state == "CANCELLED" else "error"
    )
    if (
        bundle.manifest.run_id != run_id
        or bundle.manifest.case_id != item.case_id
        or bundle.manifest.mode != expected_mode
        or sha256_canonical(bundle.manifest) != trial.evidence_hash
        or terminal != trial.result.terminal
        or proof != trial.proof
        or trial.artifact_hash != (sha256_bytes(source) if source else None)
        or trial.result.valid_export != (terminal == "WITNESSED")
    ):
        raise _error("Trial disagrees with its sealed evidence")
    provider = bundle.manifest.provider
    wires, completions, elapsed, initial, selected, guard, startup = _telemetry(
        out / "runs" / run_id, InvestigationResult()
    )
    if (
        trial.wires,
        trial.tool_completions,
        trial.observation_ms,
        trial.initial_hash,
        trial.opening_guard,
        trial.sdk_startup_ms,
    ) != (wires, completions, elapsed, initial, guard, startup):
        raise _error("Attempt telemetry differs from sealed browser and wire receipts")
    if trial.result.selected is not None and proof is None and trial.result.selected != selected:
        raise _error("Target selection differs from its sealed receipt")
    if (
        item.arm != "A"
        and provider is not None
        and (
            provider.model_id != protocol.model
            or provider.provider_id != "gemini"
            or provider.profile_hash != protocol.profile_hash
            or provider.live != (protocol.mode == "live")
        )
    ):
        raise _error("Sealed trial disagrees with the frozen provider")
    if trial.wires and any(w.model != protocol.model for w in trial.wires):
        raise _error("Attempt used a different model")
    if (
        not item.reorder
        and proof
        and proof.candidate
        and (
            proof.candidate.build_hash != info["digest"].candidate_tree_hash
            or (
                proof.reference is not None
                and proof.reference.build_hash != info["digest"].reference_tree_hash
            )
        )
    ):
        raise _error("Independent replay disagrees with the frozen case")
    if trial.reordered_run is not None:
        changed = verify_manifest(out / "runs" / trial.reordered_run)
        if (
            changed.manifest.parent != run_id
            or sha256_canonical(changed.manifest) != trial.reordered_hash
            or (
                changed.result.state.last_reason
                if changed.result.state.investigation_state == "CANCELLED"
                else changed.result.state.verdict
            )
            != trial.reordered_verdict
            or (
                trial.reordered_verdict == "WITNESSED"
                and changed.files.get("generated/test_focus.py") != source
            )
        ):
            raise _error("Reordered trial disagrees with its linked evidence or artifact bytes")


def _report(summary: dict) -> bytes:
    lines = [
        "# FocusWitness evaluation",
        "",
        f"Mode **{summary['mode']}**. Split **{summary['split']}**.",
        f"Schedule **{summary['finished']}/{summary['scheduled']}** finished. Seed {summary['seed']}.",
        "",
        "| Arm | Target accuracy | Positive recall | False witnesses | Correct ambiguity | Portable exports | Requests |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, metrics in summary["by_arm"].items():
        cells = [
            f"{metrics[key]['numerator']}/{metrics[key]['denominator']}"
            for key in (
                "target_accuracy",
                "positive_recall",
                "false_witness_rate",
                "ambiguous",
                "reorder_portability",
            )
        ]
        lines.append(
            "| " + " | ".join((arm, *cells, str(metrics["requests"]["sum_observed"]))) + " |"
        )
    lines.extend(
        (
            "",
            "## Attempt outcomes",
            "",
            "| Case | Arm | Rep | Layout | Expected | Actual | Reason |",
            "|---|---|---:|---|---|---|---|",
        )
    )
    for row in summary["attempts"]:
        layout = "reordered" if row["reorder"] else "original"
        lines.append(
            f"| {row['case']} | {row['arm']} | {row['rep']} | {layout} | {row['expected']} | {row['actual']} | {row['reason'] or ''} |"
        )
    return ("\n".join(lines) + "\n").encode()


def _dev_sensitivity(out: Path, rows: list[dict], cases: dict) -> list[dict]:
    """Counterfactual inputs from recorded baseline observations, without new author turns."""
    controls = []
    for row in rows:
        if row["arm"] != "A" or row["reorder"] or not row["evidence_ref"]:
            continue
        evidence = out / row["evidence_ref"]
        if evidence.name != "manifest.json":
            continue
        bundle = verify_manifest(evidence.parent)
        expected = cases[row["case"]]["oracle"].expected
        pages = [
            event.payload["controls"]
            for event in bundle.events
            if event.event_type == "exploration.benchmark-observation"
            and event.payload["stage"] == "initial"
        ]
        all_controls = [item for page in pages for item in page]

        def count(items, *, context):
            return sum(
                item["matches"]
                for item in items
                if item["enabled"]
                and item["target"]["name"] == expected.trigger_name
                and (not context or item["target"].get("anchor") == expected.subject.model_dump())
            )

        candidate_only = row["candidate"] == "FOCUS_MISMATCH"
        controls.append(
            {
                "case": row["case"],
                "initial_pages": len(pages),
                "matches_first_page": count(pages[0] if pages else (), context=True),
                "matches_paginated": count(all_controls, context=True),
                "matches_without_row_context": count(all_controls, context=False),
                "candidate_only_mismatch": candidate_only,
                "false_positive_if_reference_ignored": candidate_only and not row["positive"],
            }
        )
    return controls


def summarize(project: Path, out: Path) -> dict:
    protocol = protocol_at(out)
    latest = entries_at(out, protocol)
    verified = verify_corpus_freeze(project_root=project, expected_freeze_hash=FREEZE_HASH)
    cases = verified[f"{protocol.split}_cases"]
    if verified[f"{protocol.split}_manifest"].manifest_hash != protocol.manifest_hash:
        raise _error("Scoring manifest differs from the frozen protocol")
    rows = []
    for item in protocol.schedule:
        entry = latest.get(item.attempt)
        trial = entry.trial if entry is not None else None
        info = cases[item.case_id]
        if trial is not None:
            _audit(out, protocol, item, trial, info)
        rows.append(score(item, trial, info["oracle"], attempted=entry is not None))
    original = [row for row in rows if not row["reorder"]]
    times = [entry.at for entry in latest.values()]
    result = {
        "schema_version": 1,
        "mode": protocol.mode,
        "split": protocol.split,
        "seed": protocol.seed,
        "commit": protocol.commit,
        "protocol_hash": sha256_canonical(protocol),
        "genuine_model_measurements": protocol.mode == "live",
        "scheduled": len(rows),
        "finished": sum(row["finished"] for row in rows),
        "unrun": sum(not row["attempted"] for row in rows),
        "first_recorded_at": min(times, default=None),
        "last_recorded_at": max(times, default=None),
        "attempts": rows,
        "reordered_author_controls": aggregate([row for row in rows if row["reorder"]]),
        "by_arm": {
            arm: aggregate([row for row in original if row["arm"] == arm]) for arm in protocol.arms
        },
        "by_case_arm": {
            f"{case}/{arm}": aggregate(list(group))
            for (case, arm), group in groupby(
                sorted(original, key=lambda row: (row["case"], row["arm"])),
                key=lambda row: (row["case"], row["arm"]),
            )
        },
    }
    variants = {}
    for row in original:
        if row["initial_hash"] is not None:
            variants.setdefault(row["case"], set()).add(row["initial_hash"])
    result["initial_view_mismatches"] = sorted(
        case for case, hashes in variants.items() if len(hashes) > 1
    )
    result["host_latency"] = {}
    indexed = {row["attempt"]: row for row in original}
    for arm in protocol.arms:
        author_times = [
            indexed[entry.attempt]["author_ms"]
            for entry in latest.values()
            if entry.attempt in indexed
            and indexed[entry.attempt]["arm"] == arm
            and indexed[entry.attempt]["author_ms"] is not None
        ]
        result["host_latency"][arm] = {
            "first_trial_ms": author_times[0] if author_times else None,
            "subsequent_fresh_trials_median_ms": median(author_times[1:])
            if len(author_times) > 1
            else None,
        }
    if protocol.split == "dev":
        result["development_sensitivity"] = _dev_sensitivity(out, rows, cases)
    suffix = (
        ""
        if result["finished"] == result["scheduled"]
        else f"-partial-{sha256_canonical(result)[:12]}"
    )
    with open_directory(out) as folder:
        for name, data in (
            (f"summary{suffix}.json", canonical_json_bytes(result)),
            (f"summary{suffix}.md", _report(result)),
        ):
            try:
                write_private(folder, name, data)
            except FileExistsError:
                if read_regular(folder, name, 10 * 1024 * 1024) != data:
                    raise _error(
                        "Existing score artifact differs from recomputed evidence"
                    ) from None
    return result
