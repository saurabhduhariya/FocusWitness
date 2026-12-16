"""Recompute request accounting from the reliability run journals."""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from focuswitness.benchmark import entries_at, protocol_at
from focuswitness.evidence import load_events

root = Path(sys.argv[1])
protocol = protocol_at(root)
entries = entries_at(root, protocol)
journal = [json.loads(line) for line in (root / "attempts.jsonl").read_bytes().splitlines()]
claim_at = {
    row["attempt"]: datetime.fromisoformat(row["at"])
    for row in journal
    if row["state"] == "started"
}
terminal_at = {
    row["attempt"]: datetime.fromisoformat(row["at"])
    for row in journal
    if row["state"] == "finished"
}
attempts = []
last_hosted = None

for item in protocol.schedule:
    run = root / "runs" / item.attempt
    entry = entries.get(item.attempt)
    result = entry.trial.result if entry and entry.trial else None
    events = load_events(run, allow_partial_tail=True)[0] if (run / "events.jsonl").exists() else []
    starts = [
        e
        for e in events
        if e.event_type == "exploration.sdk-diagnostic"
        and e.payload.get("category") == "request-started"
    ]
    wires = [e for e in events if e.event_type == "exploration.wire"]
    diagnostics = [
        {**e.payload, "at": e.utc} for e in events if e.event_type == "exploration.sdk-diagnostic"
    ]
    assert len(starts) <= protocol.request_caps[item.arm]
    assert len({e.payload["request_index"] for e in starts}) == len(starts)
    assert len({e.payload["request_index"] for e in wires}) == len(wires)
    assert {e.payload["request_index"] for e in wires if e.payload["http_status"] is not None} <= {
        e.payload["request_index"] for e in starts
    }
    gaps = [b.monotonic_ms - a.monotonic_ms for a, b in zip(starts, starts[1:])]
    assert all(gap >= protocol.request_interval_seconds * 1000 - 1 for gap in gaps)
    cooldown = None
    if starts and last_hosted is not None and last_hosted in terminal_at:
        cooldown = (claim_at[item.attempt] - terminal_at[last_hosted]).total_seconds()
        assert cooldown >= protocol.request_interval_seconds - 0.001
    if starts:
        last_hosted = item.attempt
    actual = result.terminal if result else "open-claim" if entry else "unrun"
    attempts.append(
        {
            "attempt": item.attempt,
            "case": item.case_id,
            "arm": item.arm,
            "reordered": item.reorder,
            "actual": actual,
            "reason": result.failure if result else None,
            "sealed": bool(result and result.run_id),
            "request_starts": len(starts),
            "request_gaps_ms": gaps,
            "prior_model_cooldown_seconds": cooldown,
            "wires": [
                {
                    "at": e.utc,
                    **{
                        key: e.payload.get(key)
                        for key in (
                            "request_index",
                            "http_status",
                            "provider_error",
                            "rate_limit",
                            "retry_after_seconds",
                            "prompt_tokens",
                            "completion_tokens",
                            "thinking_tokens",
                            "total_tokens",
                        )
                    },
                }
                for e in wires
            ],
            "diagnostics": diagnostics,
            "tool_returns": [
                e.payload["name"]
                for e in events
                if e.event_type == "tool.returned" and not e.payload.get("code")
            ],
        }
    )
all_wires = [wire for trial in attempts for wire in trial["wires"]]
totals = {}
for key in ("prompt_tokens", "completion_tokens", "thinking_tokens", "total_tokens"):
    known = [wire[key] for wire in all_wires if wire[key] is not None]
    totals[key] = {"observed": sum(known), "receipts_with_count": len(known)}
started_requests = sum(trial["request_starts"] for trial in attempts)
assert started_requests <= protocol.request_ceiling
print(
    json.dumps(
        {
            "attempts": attempts,
            "request_starts": started_requests,
            "wire_records": len(all_wires),
            "http_statuses": dict(
                sorted(Counter(str(wire["http_status"]) for wire in all_wires).items())
            ),
            "diagnostics": dict(
                sorted(
                    Counter(
                        event["category"] for trial in attempts for event in trial["diagnostics"]
                    ).items()
                )
            ),
            "usage": totals,
            "ledger_seconds": (
                datetime.fromisoformat(journal[-1]["at"]) - datetime.fromisoformat(journal[0]["at"])
            ).total_seconds()
            if journal
            else None,
        },
        indent=2,
        sort_keys=True,
    )
)
