"""Read-only projections of durable events and verified bundle bytes."""

from __future__ import annotations

import re
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from rich import box
from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from focuswitness.config import assert_no_secrets
from focuswitness.contracts import (
    BrowserObservation,
    CaseSpec,
    ConfirmedIntent,
    ExecutionTrace,
    SemanticTarget,
    TraceEvent,
    VerificationResult,
    parse_strict_json,
    validate_model_json,
)
from focuswitness.errors import SecretDetectedError
from focuswitness.evidence import EvidenceEvent, VerifiedBundle

UNKNOWN = "Unavailable"
ARTIFACT = "generated/test_focus.py"
STAGES = (
    "Validate inputs",
    "Confirm expected behavior",
    "Observe accessible controls",
    "Resolve the semantic target",
    "Explore keyboard interaction",
    "Independently replay builds",
    "Certify the portable test",
    "Seal evidence",
)
VERDICTS = {
    "WITNESSED": (
        "good",
        "The same standalone test fails on the candidate and passes on the reference.",
    ),
    "NO_MISMATCH": ("good", "Independent replay met the confirmed focus expectation."),
    "NEEDS_CLARIFICATION": ("warn", "The interaction needs a more specific human expectation."),
    "INCONCLUSIVE": ("warn", "The available evidence did not establish a verified comparison."),
    "OBSERVED_MISMATCH": ("warn", "Candidate focus mismatch observed. Publication is provisional."),
    "FAILED": ("bad", "An application or infrastructure error stopped the run."),
    "CANCELLED": ("warn", "The operation was cancelled."),
}
_CONTROL = re.compile(r"\x1b(?:\][^\x07\x1b\n]*(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~])")


def safe(value: object) -> str:
    """Strip terminal controls and directional overrides before measuring or displaying text."""
    rendered = _CONTROL.sub("", str(value))
    cleaned = "".join(
        char if unicodedata.category(char)[0] != "C" or char == "\n" else " "
        for char in rendered.replace("\t", "    ")
    )
    try:
        assert_no_secrets(cleaned, context="terminal display")
    except SecretDetectedError:
        return "[redacted credential-shaped text]"
    return cleaned


def text(value: object, style: str = "") -> Text:
    return Text(safe(value), style=style)


def label(name: str, value: object, style: str = "") -> Text:
    return Text.assemble(text(name + "  ", "muted"), text(value, style))


def target(value: SemanticTarget | str | None) -> str:
    if isinstance(value, SemanticTarget):
        anchor = f" · {value.anchor.name}" if value.anchor else ""
        return f"{value.name} [{value.role}]{anchor}"
    return value or UNKNOWN


def status_style(status: str) -> str:
    if status == "PASS":
        return "good"
    if status in ("FOCUS_MISMATCH", "FAIL", "ERROR"):
        return "bad"
    return "warn"


@dataclass
class Progress:
    """Pipeline state derived solely from observed host receipts."""

    state: str = "VALIDATING_INPUTS"
    stages: dict[int, str] = field(default_factory=lambda: {0: "active"})
    activity: deque[tuple[int | None, str]] = field(default_factory=lambda: deque(maxlen=100))
    observations: dict[str, BrowserObservation] = field(default_factory=dict)
    elapsed_ms: int | None = None
    starts: int | None = None
    http: int | None = None
    tool_completions: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    _tokens_missing: set[str] = field(default_factory=set)
    _replays: int = 0
    replay_status: dict[str, str] = field(default_factory=dict)
    detached: dict[str, int] = field(default_factory=lambda: {"candidate": 0, "reference": 0})
    _reference_requested: bool = False
    integrity: bool = False

    def note(self, message: str, elapsed_ms: int | None = None) -> None:
        self.activity.append((elapsed_ms, message))

    def _stage(self, position: int, status: str) -> None:
        self.stages[position] = status

    def diagnostic(self, category: str | None) -> None:
        if category == "request-started":
            self.starts = (self.starts or 0) + 1
            self.note("Provider request started")
        elif category in ("http-503", "investigation-deadline", "user-cancelled"):
            self.note(category.replace("-", " "))

    def observation(self, obs: BrowserObservation) -> None:
        if obs.obs_id not in self.observations:
            self.observations[obs.obs_id] = obs
            self._stage(2, "done")
            self.note(f"Observed {len(obs.controls)} accessible controls · {obs.stage}")
            if obs.stage == "open":
                self.note(f"Dialog opened · {obs.dialog}")

    def apply(self, event: EvidenceEvent) -> None:
        name, payload, elapsed = event.event_type, event.payload, event.monotonic_ms
        self.elapsed_ms = elapsed
        if name == "run.created":
            self._reference_requested = payload["reference_requested"]
            self.state = payload["investigation_state"]
            self._stage(0, "done")
            self.note("Authorized inputs validated; run created", elapsed)
        elif name == "state.transition":
            self.state = payload["to_investigation_state"]
            change = payload["event"]["kind"]
            markers = {
                "begin_intent": (1, "active", "Waiting for the operator"),
                "confirm_intent": (1, "done", "Human intent confirmed"),
                "start_exploring": (2, "active", "Candidate exploration started"),
                "validate_plan": (3, "done", "Host validated the semantic interaction plan"),
                "start_replay": (5, "active", "Independent browser replay started"),
                "start_checking_test": (6, "active", "Standalone test checks started"),
            }
            if change in markers:
                stage, status, message = markers[change]
                self._stage(stage, status)
                self.note(message, elapsed)
                if change == "start_checking_test":
                    self._stage(5, "done")
            elif self.state in VERDICTS:
                if self.state == "WITNESSED":
                    self._stage(6, "done")
                elif self.state == "OBSERVED_MISMATCH" and 6 in self.stages:
                    self._stage(6, "provisional")
                if self.state not in ("FAILED", "CANCELLED"):
                    self._stage(7, "active")
                self.note(
                    f"{self.state} · {payload['event'].get('reason', 'terminal decision')}", elapsed
                )
        elif name == "intent.provider-consent":
            self.note("Operator authorized hosted disclosures", elapsed)
        elif name in ("intent.wire", "exploration.wire"):
            status = payload.get("http_status")
            if type(status) is int:
                self.http = (self.http or 0) + 1
            self.note(
                f"Provider receipt · HTTP {status if status is not None else UNKNOWN}", elapsed
            )
            for key in ("prompt_tokens", "completion_tokens"):
                count = payload.get(key)
                if type(count) is not int:
                    self._tokens_missing.add(key)
                    setattr(self, key, None)
                elif key not in self._tokens_missing:
                    setattr(self, key, (getattr(self, key) or 0) + count)
        elif name == "exploration.sdk-diagnostic":
            self.diagnostic(payload.get("category"))
        elif name.startswith("tool."):
            tool = payload.get("name")
            if name == "tool.entered":
                self.note(f"SDK tool invoked · {tool}", elapsed)
                if tool == "try_path":
                    self._stage(4, "active")
                    self.note("Guarded keyboard interaction started", elapsed)
            elif name == "tool.returned":
                self.tool_completions = (self.tool_completions or 0) + 1
                self.note(f"Tool completed · {tool}", elapsed)
                if tool == "describe_controls" and payload.get("obs_id"):
                    self._stage(2, "done")
                if tool == "try_path" and payload.get("obs_id"):
                    self._stage(4, "done")
            elif name in ("tool.denied", "tool.raised", "tool.cancelled"):
                self.note(f"{name} · {tool} · {payload.get('code') or UNKNOWN}", elapsed)
        elif name == "exploration.observation":
            self.observation(BrowserObservation.model_validate(payload, strict=True))
        elif name == "exploration.prefix":
            self._stage(4, "done")
            self.note(
                f"Guarded path recorded · {payload.get('physical_keys')} physical keys", elapsed
            )
        elif name == "evidence.sealing":
            self._stage(7, "active")
            self.note("Evidence sealing recorded", elapsed)

    def replay(self, role: str, trace: ExecutionTrace | None, status: str) -> None:
        self._replays += 1
        self.replay_status[role] = status
        if self._replays == 1 + int(self._reference_requested):
            self._stage(5, "done")
        if point(trace, "open"):
            self.note(f"{role.title()} dialog opened")
        if point(trace, "closed"):
            self.note(f"{role.title()} dialog dismissed")
        final = point(trace, "final")
        if final:
            self.note(f"{role.title()} focus observed · {target(final.active)}")
        self.note(f"{role.title()} replay · {status}")

    def sealed(self) -> None:
        self.integrity = True
        self._stage(7, "done")
        self.note("Evidence sealed · manifest integrity verified")

    def pipeline(self, width: int, *, terminal: bool = False):
        grid = Table.grid(expand=True, padding=(0, 2))
        grid.add_column(ratio=1)
        if width >= 75:
            grid.add_column(ratio=1)
        items = []
        for index, name in enumerate(STAGES):
            status = self.stages.get(index, "unrecorded" if terminal else "pending")
            if status == "active" and terminal:
                status = "incomplete"
            marker, style = {
                "done": ("✓", "good"),
                "active": ("›", "accent"),
                "pending": ("·", "muted"),
                "unrecorded": ("–", "muted"),
                "incomplete": ("!", "warn"),
                "provisional": ("!", "warn"),
            }[status]
            items.append(Text.assemble((f"{marker}  ", style), name))
        step = 2 if width >= 75 else 1
        for index in range(0, len(items), step):
            grid.add_row(*items[index : index + step])
        legend = "✓ complete   › active   · pending"
        if terminal:
            legend = "✓ complete   ! incomplete or provisional   – unrecorded"
        return Group(grid, text(legend, "muted"))

    def offline_pipeline(self, elapsed_ms: int | None):
        def stage(index: int) -> str:
            status = self.stages.get(index)
            return {"active": "In progress", "done": "Complete", "provisional": "Provisional"}.get(
                status, "Awaiting prior step"
            )

        def replay(role: str) -> str:
            if role in self.replay_status:
                return self.replay_status[role].replace("_", " ")
            if (
                role == "reference"
                and self.stages.get(0) == "done"
                and not self._reference_requested
            ):
                return "Not supplied"
            if self.stages.get(5) == "active" and (
                role == "candidate" or "candidate" in self.replay_status
            ):
                return "In progress"
            return "Awaiting prior step"

        elapsed = f"{elapsed_ms / 1000:.1f}s" if elapsed_ms is not None else UNKNOWN
        detached = (
            f"{self.detached['candidate']} candidate · {self.detached['reference']} reference"
        )
        return Group(
            label("Elapsed", elapsed),
            label("Input validation", stage(0)),
            label("Saved plan validation", stage(3)),
            label("Candidate replay", replay("candidate")),
            label("Reference replay", replay("reference")),
            label("Detached regression checks", stage(6)),
            label("Checks completed", detached),
            label("Evidence sealing", "Verified" if self.integrity else stage(7)),
        )

    def metrics(self, elapsed_ms: int | None = None) -> Text:
        elapsed = self.elapsed_ms if elapsed_ms is None else elapsed_ms

        def measured(value):
            return UNKNOWN if value is None else str(value)

        return Text.assemble(
            label("Elapsed", UNKNOWN if elapsed is None else f"{elapsed / 1000:.1f}s"),
            "   ",
            label("Request starts", measured(self.starts)),
            "   ",
            label("HTTP responses", measured(self.http)),
            "\n",
            label("Tool completions", measured(self.tool_completions)),
            "   ",
            label(
                "Tokens in / out",
                f"{measured(self.prompt_tokens)} / {measured(self.completion_tokens)}",
            ),
        )

    def recorded_telemetry(self) -> Text:
        fields = (
            ("request starts", self.starts),
            ("HTTP responses", self.http),
            ("tool completions", self.tool_completions),
            ("input tokens", self.prompt_tokens),
            ("output tokens", self.completion_tokens),
        )
        counts = [f"{count} {name}" for name, count in fields if count is not None]
        if not counts:
            notice = "Provider telemetry unavailable"
            if not self.observations:
                notice = "SDK observations and provider telemetry unavailable"
            return text(f"{notice} in this recording.", "muted")
        if not self.observations:
            counts.append("SDK observations unavailable")
        if any(count is None for _, count in fields):
            counts.append("other telemetry unavailable")
        return label("Recorded telemetry", " · ".join(counts))


def point(trace: ExecutionTrace | None, stage: str):
    return (
        next((item for item in trace.events if item.stage == stage and not item.code), None)
        if trace
        else None
    )


@dataclass
class RunView:
    source: Path
    bundle: VerifiedBundle
    verified: VerificationResult | None
    traces: dict[str, ExecutionTrace | None]
    intent: ConfirmedIntent | None
    reorder_checked: bool = False

    @classmethod
    def read(cls, source: Path, bundle: VerifiedBundle) -> RunView:
        def optional(model, name):
            return validate_model_json(model, bundle.files[name]) if name in bundle.files else None

        return cls(
            source,
            bundle,
            optional(VerificationResult, "verification.json"),
            {
                role: optional(ExecutionTrace, f"traces/{role}.json")
                for role in ("candidate", "reference")
            },
            optional(ConfirmedIntent, "intent.json"),
        )

    @property
    def replayable(self) -> bool:
        return all(name in self.bundle.files for name in ("case.json", "intent.json", "plan.json"))

    @property
    def artifact(self) -> bytes | None:
        return self.bundle.files.get(ARTIFACT)

    @property
    def status(self) -> str:
        return self.bundle.result.state.investigation_state

    @property
    def publication_allowed(self) -> bool:
        return self.status in ("WITNESSED", "OBSERVED_MISMATCH") and self.artifact is not None

    def case(self) -> CaseSpec | None:
        raw = self.bundle.files.get("case.json")
        return validate_model_json(CaseSpec, raw) if raw else None

    def verdict(self):
        state = self.bundle.result.state
        style, description = VERDICTS.get(
            self.status, ("warn", "The sealed run ended at the displayed state.")
        )
        if self.status == "INCONCLUSIVE" and state.last_reason == "provider-unavailable":
            description = (
                "The hosted provider was unavailable, so the investigation could not complete.\n"
                "The complaint remains unresolved."
            )
        lines = [
            text(self.status, style + ".bold"),
            text(description),
            label("Outcome", state.last_reason or UNKNOWN),
            label("Evidence integrity", "Verified seal and file hashes", "good"),
        ]
        if self.publication_allowed and self.verified:
            checks = self.verified.checks
            candidate = sum(check.outcome == "focus-fail" for check in checks)
            reference = sum(check.outcome == "pass" for check in checks)
            lines.extend(
                [
                    label(
                        "Detached trials",
                        f"{candidate} candidate focus failures · {reference} reference passes",
                    ),
                    label(
                        "Test", "Certified" if self.status == "WITNESSED" else "Provisional", style
                    ),
                ]
            )
            raw = self.bundle.files.get("checks/receipts.json")
            if raw and candidate:
                receipt = parse_strict_json(raw)
                failed = next(check for check in checks if check.outcome == "focus-fail")
                lines.append(
                    label(
                        "Failed assertion",
                        f"{failed.stage} · {receipt['assertion_site']} · line {receipt['assertion_line']}",
                    )
                )
            if self.reorder_checked:
                lines.append(label("Reorder portability", "Verified on reordered builds", "good"))
        return Panel(
            Group(*lines),
            title="Independent verdict",
            title_align="left",
            box=box.ROUNDED,
            border_style=style,
        )

    def expected_behavior(self) -> str:
        if not self.intent:
            return UNKNOWN
        expected = self.intent.expected
        opener = target(
            SemanticTarget(role="button", name=expected.trigger_name, anchor=expected.subject)
        )
        dismissal = (
            "Escape"
            if expected.dismissal == "escape"
            else expected.dismiss_name or "Cancel or Close button"
        )
        focus = f"{opener} or {target(expected.alternative)}" if expected.alternative else opener
        return f"Open {opener} with {expected.activation}. Dismiss with {dismissal}. Return focus to {focus}."

    def comparison(self, width: int, *, detailed: bool = False):
        cards = []
        expected = self.intent.expected if self.intent else None
        requested = (
            target(
                SemanticTarget(role="button", name=expected.trigger_name, anchor=expected.subject)
            )
            if expected
            else UNKNOWN
        )
        for role, trace in self.traces.items():
            result = getattr(self.verified, role, None)
            opener, opening, closing, final = (
                point(trace, stage) for stage in ("activate", "open", "closed", "final")
            )
            status = (
                result.status
                if result
                else (
                    "Missing reference"
                    if role == "reference" and not self.bundle.result.state.reference_requested
                    else "Replay unavailable"
                )
            )
            expected_focus = target(result.expected) if result and result.expected else requested
            if expected and expected.alternative and not (result and result.expected):
                expected_focus += f" or {target(expected.alternative)}"
            style = status_style(status)
            compared = opener and expected and isinstance(opener.active, SemanticTarget)
            opener_matches = (
                compared
                and opener.active.name == expected.trigger_name
                and opener.active.anchor == expected.subject
            )
            opener_label = (
                ("Confirmed target" if opener_matches else "Different target")
                if compared
                else "Selected opener"
            )
            lines = [
                text(status.replace("_", " "), style + ".bold"),
                label(
                    opener_label,
                    target(opener.active) if opener else UNKNOWN,
                    "good" if opener_matches else "warn" if compared else "",
                ),
                label("Expected focus", expected_focus),
                label(
                    "Observed final focus",
                    target(final.active) if final else UNKNOWN,
                    style if final else "",
                ),
            ]
            if detailed:
                lines += [
                    label("Requested target", requested),
                    label("Dialog opened", opening.visible_dialog if opening else UNKNOWN),
                    label("Dialog dismissed", "Closed observed" if closing else UNKNOWN),
                ]
            else:
                dialog = (
                    f"Opened {opening.visible_dialog} · dismissed"
                    if opening and closing
                    else f"Opened {opening.visible_dialog} · closure unavailable"
                    if opening
                    else "Opening unavailable"
                )
                lines.append(label("Dialog", dialog))
            lines.append(label("Verification stage", result.stage if result else UNKNOWN))
            if result and (detailed or result.status != "PASS"):
                lines.append(label("Reason", result.reason, style))
            cards.append(
                Panel(
                    Group(*lines),
                    title=text(role.title(), "panel.heading"),
                    title_align="left",
                    box=box.ROUNDED,
                    border_style="border",
                )
            )
        style, description = VERDICTS.get(self.status, ("warn", "Recorded run outcome"))
        outcome = Group(text(self.status, style + ".bold"), text(description))
        if width < 65:
            return Group(outcome, *cards)
        row = Table.grid(expand=True, padding=(0, 1))
        row.add_column(ratio=1)
        row.add_column(ratio=1)
        row.add_row(*cards)
        return Group(outcome, row)

    def inventory(self, *, detailed: bool = False):
        manifest = self.bundle.manifest
        heading = [
            label("Run", manifest.run_id),
            label("Mode / verdict", f"{manifest.mode} / {self.status}"),
            label("Seal", f"Verified · {len(manifest.files)} files", "good"),
        ]
        if detailed:
            return Group(
                *heading,
                label("Source", self.source),
                *(
                    Group(label(entry.path, f"{entry.size} bytes"), text(entry.sha256, "muted"))
                    for entry in manifest.files
                ),
            )
        table = Table(box=box.SIMPLE, header_style="accent.bold", expand=True)
        table.add_column("File")
        table.add_column("Bytes", justify="right")
        table.add_column("Integrity")
        for entry in manifest.files:
            table.add_row(text(entry.path), str(entry.size), text("Verified", "good"))
        return Group(*heading, table)

    def aligned_trace(self):
        table = Table(box=box.SIMPLE, header_style="accent.bold", expand=True, padding=(0, 1))
        table.add_column("Stage")
        table.add_column("Key")
        table.add_column("Candidate focus", ratio=1)
        table.add_column("Reference focus", ratio=1)
        table.add_column("Comparison")
        candidate, reference = (self.traces[role] for role in ("candidate", "reference"))

        def focus(event: TraceEvent | None) -> str:
            if event is None:
                return "—"
            active = event.active
            if isinstance(active, SemanticTarget):
                return f"{active.name} · {active.anchor.name}" if active.anchor else active.name
            return active

        first = True
        for left, right in aligned_events(candidate, reference):
            event = left or right
            assert event is not None
            style = "muted"
            if left is None or right is None:
                comparison = "Unmatched"
            elif (left.active, left.visible_dialog, left.inside, left.code) != (
                right.active,
                right.visible_dialog,
                right.inside,
                right.code,
            ):
                comparison, style = ("First divergence" if first else "Divergence"), "bad.bold"
                first = False
            else:
                comparison, style = "Match", "good"
            stage = "Final assertion" if event.stage == "final" else event.stage
            table.add_row(
                text(stage),
                text(event.key or "—"),
                text(focus(left)),
                text(focus(right)),
                text(comparison, style),
            )
        if not candidate and not reference:
            return text("No recorded keyboard traces.", "muted")
        shared_missing = {"activate", "open", "dismiss", "closed", "final"} - {
            event.stage for trace in (candidate, reference) if trace for event in trace.events
        }
        if shared_missing:
            return Group(table, label("Unrecorded stages", ", ".join(sorted(shared_missing))))
        return table

    def timeline(self):
        sections = []
        for role, trace in self.traces.items():
            sections.append(text(role.title(), "accent.bold"))
            if trace is None:
                sections.append(text("No recorded keyboard trace", "muted"))
                continue
            for event in trace.events:
                prefix = (
                    f"+{event.elapsed_ms / 1000:5.2f}s  {event.stage:<9} {event.key or '—':<10}"
                )
                detail = f"{target(event.active)}"
                if event.visible_dialog:
                    detail += f" · {event.visible_dialog}"
                if event.code:
                    detail += f" · {event.code}"
                sections.append(label(prefix, detail, "warn" if event.code else ""))
            absent = [
                stage
                for stage in ("activate", "open", "dismiss", "closed", "final")
                if not any(event.stage == stage for event in trace.events)
            ]
            if absent:
                sections.append(label("Stages unavailable", ", ".join(absent)))
        return Group(*sections)


def aligned_events(candidate: ExecutionTrace | None, reference: ExecutionTrace | None):
    """Align lifecycle steps and keys, using the observed destination for repeated navigation."""
    left = candidate.events if candidate else ()
    right = reference.events if reference else ()

    def identity(event: TraceEvent):
        destination = target(event.active) if event.stage == "navigate" else None
        return event.stage, event.key, destination

    matcher = SequenceMatcher(
        a=list(map(identity, left)), b=list(map(identity, right)), autojunk=False
    )
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal":
            yield from zip(left[a:b], right[c:d], strict=True)
        else:
            yield from ((event, None) for event in left[a:b])
            yield from ((None, event) for event in right[c:d])
