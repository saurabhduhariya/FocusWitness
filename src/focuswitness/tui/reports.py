"""Packaged presentation of reviewed Phase 12 and 13 results."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files

from pydantic import TypeAdapter
from rich.console import Group
from rich.table import Table

from focuswitness.contracts import CanonicalModel, NonNegInt, Sha256Hex
from focuswitness.tui.views import text


class BenchmarkView(CanonicalModel):
    name: str
    groups: tuple[
        tuple[NonNegInt, NonNegInt],
        tuple[NonNegInt, NonNegInt],
        tuple[NonNegInt, NonNegInt],
        tuple[NonNegInt, NonNegInt],
    ]
    sealed: tuple[NonNegInt, NonNegInt]
    false_witnesses: tuple[NonNegInt, NonNegInt]
    reorder_survived: NonNegInt
    requests: NonNegInt
    starts: NonNegInt | None
    http_200: NonNegInt
    http_503: NonNegInt
    sources: dict[str, Sha256Hex]


@lru_cache(maxsize=1)
def benchmarks() -> tuple[BenchmarkView, BenchmarkView]:
    adapter = TypeAdapter(tuple[BenchmarkView, BenchmarkView])
    return adapter.validate_json(files(__package__).joinpath("evaluation.json").read_bytes())


def evaluation(width: int):
    original, reliability = benchmarks()
    table = Table(box=None, padding=(0, 1), header_style="accent.bold")
    table.add_column("Correct disposition")
    table.add_column("Original", justify="right")
    table.add_column("Reliability v2", justify="right")
    arm_names = (
        "A · Deterministic baseline",
        "B · One-shot Gemini",
        "C · Interactive Gemini",
        "A · Deterministic reordered",
    )

    def fraction(pair):
        return f"{pair[0]}/{pair[1]}"

    for index, (name, before, after) in enumerate(
        zip(arm_names, original.groups, reliability.groups, strict=True)
    ):
        before_score = fraction(before)
        after_score = fraction(after)
        if width >= 76:
            after_score = "■" * after[0] + "·" * (after[1] - after[0]) + f"  {after_score}"
        table.add_row(
            text(name), text(before_score), text(after_score, "good" if index in (0, 3) else "warn")
        )

    def combined(view):
        return tuple(map(sum, zip(*view.groups, strict=True)))

    rows = (
        ("Total correct", fraction(combined(original)), fraction(combined(reliability))),
        ("Valid seals", fraction(original.sealed), fraction(reliability.sealed)),
        ("Exports survived reordering", original.reorder_survived, reliability.reorder_survived),
        (
            "False witnesses / negatives",
            fraction(original.false_witnesses),
            fraction(reliability.false_witnesses),
        ),
        ("Recorded provider requests", original.requests, reliability.requests),
        ("Measured request starts", "Unavailable", reliability.starts),
        (
            "HTTP 200 / 503",
            f"{original.http_200} / {original.http_503}",
            f"{reliability.http_200} / {reliability.http_503}",
        ),
    )
    for name, before, after in rows:
        table.add_row(text(name, "muted"), text(before), text(after))
    return Group(
        text("Deterministic baseline led both runs", "good.bold"),
        text(
            "Reliability v2 reused all six previously exposed cases. Failed outcomes count in the scores.",
            "warn",
        ),
        text(""),
        table,
        text(""),
        text("Read the original reports in docs/EVALUATION.md and evidence/phase-12/.", "muted"),
    )


def findings():
    entries = (
        (
            "Installed SDK · synthetic compatible adapter",
            "The canonical Gemini tool-call path lost synthetic signature metadata on continuation. FocusWitness preserves native parts in memory.",
            "evidence/phase-13/gemini-signature.json",
        ),
        (
            "Installed SDK · scripted transport",
            "Typed output did not establish a grounded target. Large tool results lost trailing content. Cursor pagination preserved the tested labels.",
            "evidence/phase-13/sdk-matrix.json",
        ),
        (
            "Installed SDK · scripted transport and tool registration",
            "Scoped registration cleaned up after the turn. A new session with a separate data root isolated the prior thread marker.",
            "evidence/phase-13/sdk-matrix.json",
        ),
        (
            "Application · sandboxed Chromium and injected faults",
            "The host bounded tool execution and reaped the browser worker on cancellation. A read-timeout control retained HTTP 200 with unavailable usage.",
            "evidence/phase-13/README.md · tests/integration/test_recovery.py",
        ),
        (
            "Genuine provider · final Gemini schema contrast",
            "Both requests returned HTTP 200. The control hit MAX_TOKENS before SDK coercion. The inline-schema reply passed structural checks but selected the wrong ID. Each condition ran once.",
            "evidence/phase-13/live-schema-contrast-follow-up.json",
        ),
    )
    return Group(
        text("Tested with OpenMinion 0.1.26", "accent.bold"),
        *(
            Group(text(""), text(heading, "bold"), text(detail), text(source, "muted"))
            for heading, detail, source in entries
        ),
        text(""),
        text("BUILDING_BLOCKS_TESTED.md · WHAT_WE_LEARNED.md", "accent"),
    )
