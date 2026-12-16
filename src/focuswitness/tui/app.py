"""Keyboard workspace and background orchestration of the existing CLI workflows."""

from __future__ import annotations

import argparse
import curses
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread
from typing import Any

from pydantic import TypeAdapter, ValidationError
from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.text import Text
from rich.theme import Theme

from focuswitness._cli_assets import DEV, PACKAGED_RECORDING, recorded_path
from focuswitness.cli import CommandResult, _execute, _path, _read, _Session, build_parser
from focuswitness.config import DEFAULT_CAPS, assert_no_secrets, load_case_intake
from focuswitness.contracts import (
    IntakeBuildInput,
    IntentDraft,
    RelativeAssetPath,
    ReportText,
    parse_strict_json,
)
from focuswitness.errors import FocusWitnessError
from focuswitness.evidence import load_events, verify_manifest
from focuswitness.intent import (
    DISCLOSURE_QUESTION,
    DRAFT_REQUEST_LIMIT,
    DRAFT_TIMEOUT_SECONDS,
    REVIEW_QUESTION,
)
from focuswitness.tui.library import SavedRun, discover
from focuswitness.tui.reports import evaluation, findings
from focuswitness.tui.setup import (
    FIELD_NAMES,
    SOURCE_HINTS,
    InputField,
    intent_inputs,
    intent_patch,
    intent_review,
)
from focuswitness.tui.views import UNKNOWN, Progress, RunView, label, target, text

THEME = Theme(
    {
        "accent": "color(81)",
        "accent.bold": "bold color(81)",
        "good.bold": "bold color(114)",
        "warn.bold": "bold color(221)",
        "bad.bold": "bold color(203)",
        "good": "color(114)",
        "warn": "color(221)",
        "bad": "color(203)",
        "muted": "color(249)",
        "border": "color(242)",
        "panel.heading": "bold color(255)",
        "brand": "bold color(234) on color(81)",
        "header": "bold color(255) on color(236)",
        "selected": "bold color(231) on color(24)",
    }
)
OFFLINE = "FRESH OFFLINE REPLAY — NO LIVE INFERENCE"
RECORDING = "RECORDED EVIDENCE — NO LIVE INFERENCE"
DEMO = PACKAGED_RECORDING
MAX_INPUT = 4096

Action = tuple[str, Callable[[], None]]


@dataclass
class Prompt:
    title: str
    submit: Callable[[str], None]
    value: str = ""
    cursor: int = 0
    hint: str = ""
    step: str = ""
    error: str = ""
    previous: Callable[[], None] | None = None
    example: Callable[[], str] | None = None


@dataclass
class Job:
    command: str
    task: Callable[[Job], Any]
    events: SimpleQueue = field(default_factory=SimpleQueue)
    replies: SimpleQueue = field(default_factory=SimpleQueue)
    cancelled: Event = field(default_factory=Event)
    started: float = field(default_factory=time.monotonic)
    thread: Thread = field(init=False)

    def __post_init__(self):
        self.thread = Thread(target=self.run, name=f"focuswitness-tui-{self.command}")
        self.thread.start()

    def send(self, kind: str, value: Any) -> None:
        self.events.put((kind, value))

    def ask(self, prompt: str) -> str:
        self.send("prompt", prompt)
        while not self.cancelled.is_set():
            try:
                response = self.replies.get(timeout=0.1)
            except Empty:
                continue
            if not self.cancelled.is_set():
                return response
        raise KeyboardInterrupt

    def run(self) -> None:
        try:
            outcome = self.task(self)
        except KeyboardInterrupt:
            outcome = CommandResult(130, "CANCELLED", "user-cancelled")
        except FocusWitnessError as exc:
            outcome = CommandResult(7, "FAILED", exc.failure.code, {"stage": exc.failure.stage})
        except (OSError, ValueError, ValidationError):
            outcome = CommandResult(7, "FAILED", "invalid-or-unavailable-data")
        except Exception:
            # Keep worker exception text and stack locals out of the terminal.
            outcome = CommandResult(7, "FAILED", "application-error")
        self.send("finished", outcome)


def read_run(source: Path) -> RunView:
    with recorded_path(source) as path:
        return RunView.read(source, verify_manifest(path))


def execute_cli(job: Job, argv: list[str], draft: IntentDraft | None) -> CommandResult:
    scratch = StringIO()
    parser = build_parser(stdout=scratch, stderr=scratch)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return CommandResult(2, "FAILED", "invalid-input")

    class InteractiveSession(_Session):
        def ask(self, prompt: str) -> str:
            return job.ask(prompt)

    return _execute(
        InteractiveSession(
            args,
            scratch,
            scratch,
            scratch,
            job.command,
            cancel_event=job.cancelled,
            on_run=lambda path: job.send("run", path),
            on_progress=job.send,
            supplied_draft=draft,
        )
    )


class Workspace:
    def __init__(self, options: argparse.Namespace, *, isolated: bool = False):
        self.options = options
        self.isolated = isolated
        self.screen = "dashboard"
        self.history: list[tuple[str, int, int]] = []
        self.selection = 0
        self.offset = 0
        self.running = True
        self.prompt: Prompt | None = None
        self.job: Job | None = None
        self.health_job: Job | None = None
        self.library_job: Job | None = None
        self.saved_runs: list[SavedRun] = []
        self.library_status = ""
        self.progress = Progress()
        self.run_dir: Path | None = None
        self.event_count = 0
        self.last_poll = 0.0
        self.view: RunView | None = None
        self.mode = ""
        self.next_mode = ""
        self.recorded_index = 0
        self.play_at: float | None = None
        self.draft_failure = ""
        self.intake_preview = ""
        self.setup_step = ""
        self.disclosure: tuple | None = None
        self.intent_details: tuple[IntentDraft, tuple[str, ...], str] | None = None
        self.resume_inputs: Callable[[], None] | None = None
        self.return_to_inputs = False
        self.notice = ""
        self.failure: CommandResult | None = None
        self.components: dict[str, dict] = {}
        self.diagnostics_status = "Checking local environment…"

    @property
    def provider_flags(self) -> list[str]:
        if self.options.profile is not None:
            return ["--profile", str(self.options.profile)]
        return ["--provider", self.options.provider or "gemini"]

    def navigate(self, screen: str) -> None:
        self.history.append((self.screen, self.selection, self.offset))
        self.screen, self.selection, self.offset = screen, 0, 0
        self.play_at = None
        if screen == "setup":
            self.notice = ""

    def dashboard(self) -> None:
        self.screen, self.selection, self.offset = "dashboard", 0, 0
        self.history.clear()
        self.view, self.failure, self.play_at = None, None, None
        self.mode = ""

    def back(self) -> None:
        self.play_at = None
        if self.prompt:
            prompt, self.prompt = self.prompt, None
            self.offset = 0
            if prompt.previous:
                prompt.previous()
            elif self.job:
                self.cancel()
            return
        if self.screen in ("help", "controls") and self.history:
            self.screen, self.selection, self.offset = self.history.pop()
            return
        if self.setup_step == "fields" and self.job:
            self.setup_step, self.selection, self.offset = "review", 0, 0
            return
        if self.setup_step == "disclosure-details" and self.job:
            self.setup_step, self.selection, self.offset = "consent", 0, 0
            return
        if self.setup_step in ("consent", "review") and self.job:
            self.return_to_inputs = True
            self.cancel()
            return
        if self.job:
            self.cancel()
            return
        if self.screen == "result" and not (self.history and self.history[-1][0] == "recorded"):
            self.dashboard()
        elif self.history:
            if self.screen == "recorded":
                self.view, self.mode = None, ""
            self.screen, self.selection, self.offset = self.history.pop()

    def cancel(self) -> None:
        if self.job:
            self.job.cancelled.set()
            self.prompt = None
            self.notice = "Cancellation requested. Waiting for worker cleanup…"

    def close(self) -> None:
        jobs = [job for job in (self.job, self.health_job, self.library_job) if job]
        for job in jobs:
            job.cancelled.set()
        for job in jobs:
            job.thread.join()

    def ask(self, title: str, submit: Callable[[str], None]) -> None:
        self.prompt = Prompt(title, submit)
        self.offset = 0

    def setup_inputs(
        self,
        fields: tuple[InputField, ...],
        submit: Callable,
        *,
        validate: Callable[[int, str], None] | None = None,
        example: Callable[[], str] | None = None,
    ) -> None:
        values = [item.value for item in fields]

        def show(index: int) -> None:
            item = fields[index]
            chapter = "4 / 5  Edit expected behavior" if self.job else "2 / 5  Authorize inputs"
            heading = f"{chapter} · {index + 1}/{len(fields)}"

            def previous() -> None:
                values[index] = prompt.value
                if index > 0:
                    show(index - 1)

            def advance(value: str) -> None:
                values[index] = value
                if validate:
                    validate(index, value)
                if index + 1 < len(fields):
                    show(index + 1)
                else:
                    if self.job is None:
                        self.resume_inputs = lambda: show(index)
                    submit(*values)

            prompt = Prompt(
                item.title,
                advance,
                values[index],
                len(values[index]),
                item.hint,
                heading,
                previous=previous,
                example=example if index == 0 else None,
            )
            self.prompt, self.offset = prompt, 0

        show(0)

    def case_inputs(self) -> None:
        hint = "Open a reviewed JSON case with a complaint, build locations, and optional intent draft."
        if Path("examples/booking.json").is_file():
            hint += " Example: examples/booking.json."

        def validate(_index: int, value: str) -> None:
            try:
                load_case_intake(_read(_path(value)))
            except (FocusWitnessError, argparse.ArgumentTypeError) as exc:
                raise ValueError("Enter the path to an existing, valid case JSON file.") from exc

        self.setup_inputs(
            (InputField("Case file path", hint),),
            lambda path: self.live("author", [str(_path(path))]),
            validate=validate,
        )

    def application_inputs(self) -> None:
        def validate(index: int, value: str) -> None:
            assert_no_secrets(value, context="investigation input")
            if index == 0:
                TypeAdapter(ReportText).validate_python(value, strict=True)
            elif index in (1, 2) and (value or index == 1):
                key = "url" if value.startswith("http://") else "root"
                IntakeBuildInput.model_validate({key: value}, strict=True)
            elif index == 3 and value:
                TypeAdapter(RelativeAssetPath).validate_python(value, strict=True)

        def example() -> str:
            case = read_run(DEMO).case()
            assert case is not None
            return case.report

        self.setup_inputs(
            (
                InputField(
                    "Accessibility complaint",
                    "Describe the keys you press, what happens, and where focus should return. F2 inserts the bundled booking complaint for editing.",
                ),
                InputField(
                    "Candidate build",
                    f"Required. Enter a reviewed static directory under {self.options.project_root}, such as ./dist, or a registered local build URL.",
                ),
                InputField(
                    "Reference build (optional)",
                    "Enter a reviewed baseline build for comparison. Leave blank for a candidate-only investigation.",
                ),
                InputField(
                    "Entry document (optional)",
                    "Use a document path relative to the build root, such as booking/index.html. Leave blank for index.html.",
                ),
            ),
            self.inline,
            validate=validate,
            example=example,
        )

    def reply_to_setup(self, reply: str) -> None:
        if self.job is None or self.job.cancelled.is_set():
            return
        if self.setup_step == "consent":
            self.setup_step = (
                "drafting" if reply == "yes" and self.disclosure and self.disclosure[3] else ""
            )
        else:
            self.setup_step = ""
        self.prompt, self.offset = None, 0
        self.job.replies.put(reply)

    def edit_intent_field(self, field: str) -> None:
        assert self.intent_details is not None
        draft = self.intent_details[0]
        self.setup_inputs(
            intent_inputs(field, draft),
            lambda *values: self.reply_to_setup(json.dumps(intent_patch(field, values))),
        )

    def advanced_intent(self) -> None:
        assert self.intent_details is not None
        draft = self.intent_details[0]
        original = {
            name: value
            for name, value in draft.model_dump(mode="json").items()
            if name in FIELD_NAMES
        }

        def submit(value: str) -> None:
            try:
                document = parse_strict_json(value)
            except FocusWitnessError as exc:
                raise ValueError(
                    "Enter a valid JSON object. Use null to clear an optional field."
                ) from exc
            if not isinstance(document, dict):
                raise ValueError("Enter a JSON object of intent fields.")
            changes = {
                name: value
                for name, value in document.items()
                if name not in original or original[name] != value
            }
            if changes:
                self.reply_to_setup(json.dumps(changes))

        self.setup_inputs(
            (
                InputField(
                    "Advanced intent JSON",
                    "Edit the displayed fields. Use null to clear an optional field. Only changed fields are submitted.",
                    json.dumps(original, ensure_ascii=False),
                ),
            ),
            submit,
        )

    def fields(self, prompts: tuple[str, ...], submit: Callable[..., None], values=()) -> None:
        if not prompts:
            submit(*values)
            return
        self.ask(prompts[0], lambda value: self.fields(prompts[1:], submit, (*values, value)))

    def start(self, command: str, task: Callable[[Job], Any]) -> bool:
        if command == "doctor":
            if self.health_job is not None:
                return False
            self.diagnostics_status = "Checking local environment…"
            self.health_job = Job(command, task)
            return True
        if self.job:
            self.notice = "The current background check is still running."
            return False
        self.notice = ""
        self.job = Job(command, task)
        return True

    def cli(self, command: str, flags: list[str], *, draft=None) -> bool:
        argv = [command, "--run-root", str(self.options.run_root), *flags]
        run = execute_cli
        if self.isolated:
            from focuswitness.tui.worker import run_isolated_cli

            run = run_isolated_cli

        def perform(job: Job):
            result = run(job, argv, draft)
            bundle = result.paths.get("bundle")
            return result, read_run(Path(bundle)) if command in (
                "author",
                "investigate",
                "verify",
                "check-export",
            ) and bundle else None

        return self.start(command, perform)

    def diagnostics(self) -> None:
        self.cli("doctor", self.provider_flags)

    def browse(self) -> None:
        self.navigate("library")
        if self.library_job is None:
            self.saved_runs = []
            self.library_status = "Checking saved investigations…"
            self.library_job = Job(
                "discover", lambda job: discover(self.options.run_root, job.cancelled)
            )

    def load(self, source: str) -> None:
        chosen = _path(source)
        if self.start("load", lambda _: read_run(chosen)):
            self.navigate("loading")

    def start_booking(self) -> None:
        self.resume_inputs = None
        self.demo_live()

    def open_disclosure_details(self) -> None:
        self.setup_step, self.selection, self.offset = "disclosure-details", 0, 0

    def open_intent_fields(self) -> None:
        self.setup_step, self.selection, self.offset = "fields", 0, 0

    def demo_live(self) -> None:
        demo = read_run(DEMO)
        case = demo.case()
        assert case is not None and demo.intent is not None
        draft = IntentDraft.model_validate(
            demo.intent.expected.model_dump(exclude={"confirmed_at"}), strict=True
        )
        self.live(
            "investigate",
            [
                f"--report={case.report}",
                f"--candidate=fixture:{DEV[0]}",
                f"--reference=fixture:{DEV[1]}",
            ],
            draft=draft,
        )

    def live(self, command: str, flags: list[str], *, draft=None) -> None:
        if self.cli(
            command,
            [*self.provider_flags, "--project-root", str(self.options.project_root), *flags],
            draft=draft,
        ):
            self.begin_progress("LIVE INVESTIGATION")

    def inline(self, report: str, candidate: str, reference: str, entry: str) -> None:
        flags = [
            f"--report={report}",
            f"--candidate={candidate}",
            f"--entry={entry or 'index.html'}",
        ]
        if reference:
            flags.append(f"--reference={reference}")
        self.live("investigate", flags)

    def begin_progress(self, mode: str) -> None:
        self.next_mode = mode
        self.run_dir, self.event_count, self.progress = None, 0, Progress()
        self.draft_failure = ""
        self.last_poll = 0.0
        self.intake_preview = ""
        self.setup_step = ""
        self.disclosure = self.intent_details = None
        self.return_to_inputs = False
        self.navigate("live")

    def replay(
        self, command: str, source: Path, candidate="", reference="", *, reordered=False
    ) -> None:
        options = (
            ["--fresh-browser", "--project-root", str(self.options.project_root)]
            if command == "verify"
            else []
        )
        if candidate:
            options += ["--candidate", str(_path(candidate))]
        if reference:
            options += ["--reference", str(_path(reference))]
        if reordered:
            options.append("--shuffle-rows")
        if command == "check-export" and self.view and self.view.status == "OBSERVED_MISMATCH":
            options.append("--provisional")
        if self.cli(command, [str(source), *options]):
            self.begin_progress(OFFLINE)

    def export(self, destination: str) -> None:
        assert self.view is not None
        flags = [str(self.view.source), "--to", str(_path(destination))]
        if self.view.status == "OBSERVED_MISMATCH":
            flags.append("--provisional")
        self.cli("export", flags)

    def collect_events(self, now: float) -> None:
        if self.run_dir is None or now - self.last_poll < 0.25:
            return
        self.last_poll = now
        try:
            events, _, _ = load_events(self.run_dir, allow_partial_tail=True)
        except (FocusWitnessError, OSError):
            # A concurrent append can leave a partial read. Final screens require a verified seal.
            return
        for event in events[self.event_count :]:
            self.progress.apply(event)
        self.event_count = len(events)

    def tick(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self.collect_diagnostics()
        if self.library_job and not self.library_job.thread.is_alive():
            _, found = self.library_job.events.get_nowait()
            self.library_job = None
            if isinstance(found, tuple):
                self.saved_runs, self.library_status = found
            else:
                self.library_status = "Run discovery failed. You can still open a path."
        if self.job:
            while True:
                try:
                    kind, value = self.job.events.get_nowait()
                except Empty:
                    break
                if kind == "finished":
                    command = self.job.command
                    self.job.thread.join()
                    self.collect_events(float("inf"))
                    self.job = None
                    self.finished(command, value)
                    break
                if kind == "run":
                    self.run_dir = value
                    self.collect_events(now)
                elif kind == "prompt" and not self.job.cancelled.is_set():
                    if value in (DISCLOSURE_QUESTION, REVIEW_QUESTION):
                        self.setup_step = "consent" if value == DISCLOSURE_QUESTION else "review"
                        self.selection, self.offset = 0, 0
                    else:
                        self.ask(value, self.job.replies.put)
                elif kind == "draft-failure":
                    self.draft_failure = value
                elif kind == "intake":
                    case, intake = value
                    candidate = intake.candidate.root or intake.candidate.url
                    reference = (
                        (intake.reference.root or intake.reference.url)
                        if intake.reference
                        else "Not supplied"
                    )
                    self.intake_preview = (
                        f"Complaint  {case.report}\nCandidate  {candidate} · {case.candidate.entry}\n"
                        f"Reference  {reference}"
                    )
                elif kind == "disclosure":
                    self.disclosure = value
                elif kind == "intent-review":
                    self.intent_details = value
                elif kind == "observation":
                    self.progress.observation(value)
                elif kind == "selection":
                    self.progress.stages[3] = "done"
                    self.progress.note(
                        f"Contextual opener selected for guarded path · {target(value)}"
                    )
                elif kind == "intent-diagnostic":
                    self.progress.diagnostic(value.category)
                elif kind == "replay":
                    role, replay = value
                    self.progress.replay(role, replay.trace, replay.result.status)
                elif kind == "detached":
                    role, check = value
                    self.progress.detached[role] += 1
                    self.progress.note(
                        f"Detached Playwright check · {role} {check.trial} · {check.outcome}"
                    )
            if self.job:
                self.collect_events(now)
        if self.play_at is not None and now >= self.play_at:
            self.step(1)
            if self.play_at is not None:
                self.play_at = now + 0.75

    def collect_diagnostics(self) -> None:
        if self.health_job is None:
            return
        while True:
            try:
                kind, value = self.health_job.events.get_nowait()
            except Empty:
                return
            if kind == "finished":
                self.health_job.thread.join()
                self.health_job = None
                result = value[0] if isinstance(value, tuple) else value
                self.components = result.details.get("components", {})
                self.diagnostics_status = "Ready" if result.code == 0 else "Check local diagnostics"
                return

    def finished(self, command: str, value: RunView | CommandResult | tuple) -> None:
        if command == "load" and isinstance(value, RunView):
            self.view = value
            self.mode = RECORDING
            self.recorded_index = len(value.bundle.events)
            self.screen = "recorded"
            return

        result, view = value if isinstance(value, tuple) else (value, None)
        self.prompt = None
        self.setup_step = ""
        self.notice = f"{result.status} · {result.reason}"
        if self.return_to_inputs:
            self.return_to_inputs = False
            if result.code == 130:
                self.screen, self.selection, self.offset = self.history.pop()
                self.notice = ""
                if self.resume_inputs:
                    self.resume_inputs()
                return
        if (
            command in ("author", "investigate")
            and self.resume_inputs
            and not view
            and result.code == 2
        ):
            self.screen, self.selection, self.offset = self.history.pop()
            self.resume_inputs()
            assert self.prompt is not None
            self.prompt.error = f"Input authorization failed ({result.reason}). Review the case and build locations."
            return
        if command == "export":
            if destination := result.paths.get("destination"):
                self.notice += f" · {destination}"
            return
        self.mode = self.next_mode if command != "load" else RECORDING
        self.view = view
        self.failure = None if view else result
        if view:
            view.reorder_checked = (
                command == "check-export"
                and result.code == 0
                and result.details.get("comparison") == "shuffled"
                and view.status == "WITNESSED"
            )
            self.progress.sealed()
        self.screen, self.selection, self.offset = "result", 0, 0

    def step(self, direction: int) -> None:
        assert self.view is not None
        total = len(self.view.bundle.events)
        self.recorded_index = min(total, max(0, self.recorded_index + direction))
        if self.recorded_index == total:
            self.play_at = None

    def toggle_playback(self) -> None:
        assert self.view is not None
        if self.play_at is not None:
            self.play_at = None
        else:
            if self.recorded_index >= len(self.view.bundle.events):
                self.recorded_index = 0
            self.play_at = time.monotonic()

    def actions(self) -> list[Action]:
        if self.screen == "dashboard":
            return [
                ("New investigation", lambda: self.navigate("setup")),
                ("Investigations & evidence", self.browse),
                ("Verify regression test", lambda: self.navigate("verify")),
                ("Quick-start demonstration", lambda: self.load(str(DEMO))),
                ("Project insights", lambda: self.navigate("insights")),
                ("Environment diagnostics", lambda: self.navigate("diagnostics")),
                ("Exit", lambda: setattr(self, "running", False)),
            ]
        if self.screen == "insights":
            return [
                ("Evaluation dashboard", lambda: self.navigate("evaluation")),
                ("SDK engineering findings", lambda: self.navigate("findings")),
            ]
        if self.screen == "setup":
            return [
                ("Try the booking example", self.start_booking),
                ("Open an existing case", self.case_inputs),
                ("Investigate your own application", self.application_inputs),
            ]
        if self.screen == "live":
            if self.setup_step == "consent":
                return [
                    ("Decline hosted requests", lambda: self.reply_to_setup("no")),
                    ("Authorize hosted requests", lambda: self.reply_to_setup("yes")),
                    ("Inspect case details", self.open_disclosure_details),
                ]
            if self.setup_step == "review":
                return [
                    ("Edit individual fields", self.open_intent_fields),
                    ("Confirm expected behavior", lambda: self.reply_to_setup("yes")),
                    ("View or edit advanced JSON", self.advanced_intent),
                    ("Cancel investigation", lambda: self.reply_to_setup("no")),
                ]
            if self.setup_step == "fields":
                return [
                    (title, lambda field=field: self.edit_intent_field(field))
                    for field, title in FIELD_NAMES.items()
                ]
        if self.screen == "library":
            return [
                ("Bundled verified witness", lambda: self.load(str(DEMO))),
                (
                    "Open saved investigation",
                    lambda: self.ask("Path to a sealed run directory", self.load),
                ),
                *(
                    (
                        f"{run.path.name[:8]} · {run.verdict}",
                        lambda path=run.path: self.load(str(path)),
                    )
                    for run in self.saved_runs
                    if run.integrity == "Verified"
                ),
            ]
        if self.screen == "verify":
            return [
                ("Replay the bundled witness", lambda: self.replay("verify", DEMO)),
                (
                    "Check test on reordered fixtures",
                    lambda: self.replay("check-export", DEMO, reordered=True),
                ),
                (
                    "Replay with local builds",
                    lambda: self.fields(
                        (
                            "Path to a sealed run directory",
                            f"Candidate directory under {self.options.project_root} (optional)",
                            "Reference directory (optional)",
                        ),
                        lambda source, candidate, reference: self.replay(
                            "verify", _path(source), candidate, reference
                        ),
                    ),
                ),
            ]
        if self.screen in ("recorded", "result") and self.view:
            view = self.view
            actions = []
            if self.screen == "recorded":
                actions.append(("View verdict", lambda: self.navigate("result")))
            actions += [
                ("Compare builds", lambda: self.navigate("compare")),
                ("Focus trace", lambda: self.navigate("trace")),
            ]
            if view.artifact is not None:
                actions.append(("Preview test", lambda: self.navigate("preview")))
            if view.publication_allowed:
                actions.append(
                    (
                        "Export provisional"
                        if view.status == "OBSERVED_MISMATCH"
                        else "Export test",
                        lambda: self.ask("Destination .py in an existing directory", self.export),
                    )
                )
            if view.replayable:
                actions.append(("Run offline replay", lambda: self.replay("verify", view.source)))
            actions.append(("Evidence details", lambda: self.navigate("evidence")))
            if self.screen == "result":
                actions.append(("Dashboard", self.dashboard))
            return actions
        if self.screen == "compare":
            return [("Detailed comparison", lambda: self.navigate("comparison-details"))]
        if self.screen == "trace":
            return [("Full trace and times", lambda: self.navigate("trace-details"))]
        if self.screen == "evidence" and self.view:
            return [
                ("Observed controls", lambda: self.navigate("controls")),
                ("Full paths and SHA-256", lambda: self.navigate("file-details")),
            ]
        if self.screen == "diagnostics":
            return [("Run local checks again", self.diagnostics)]
        if self.screen == "live":
            return (
                [("Observed controls", lambda: self.navigate("controls"))]
                if self.progress.observations and not self.prompt
                else []
            )
        return []

    def handle(self, key: str) -> None:
        try:
            self._handle(key)
        except (argparse.ArgumentTypeError, ValueError):
            self.notice = "Enter a valid local path or the requested value."
        except (FocusWitnessError, OSError):
            self.notice = "The requested local data could not be read or verified."

    def _handle(self, key: str) -> None:
        if key == "cancel":
            if self.job:
                self.cancel()
            else:
                self.running = False
            return
        if key == "esc":
            self.back()
            return
        if key == "pageup":
            self.offset = max(0, self.offset - 8)
            return
        if key == "pagedown":
            self.offset += 8
            return
        if self.prompt:
            prompt = self.prompt
            position, value = prompt.cursor, prompt.value
            if key == "enter":
                self.prompt = None
                self.offset = 0
                try:
                    prompt.submit(value)
                except (ValueError, argparse.ArgumentTypeError, FocusWitnessError) as exc:
                    if not prompt.step:
                        raise
                    self.prompt = prompt
                    if isinstance(exc, ValidationError):
                        prompt.error = exc.errors(
                            include_url=False, include_context=False, include_input=False
                        )[0]["msg"]
                    elif isinstance(exc, FocusWitnessError):
                        prompt.error = (
                            f"Invalid input ({exc.failure.code}). Check the format above."
                        )
                    else:
                        prompt.error = str(exc)
            elif key == "example" and prompt.example:
                prompt.value = prompt.example()
                prompt.cursor = len(prompt.value)
            elif key == "backspace" and position:
                prompt.value = value[: position - 1] + value[position:]
                prompt.cursor -= 1
            elif key == "delete":
                prompt.value = value[:position] + value[position + 1 :]
            elif key == "left":
                prompt.cursor = max(0, position - 1)
            elif key == "right":
                prompt.cursor = min(len(value), position + 1)
            elif key in ("home", "end"):
                prompt.cursor = 0 if key == "home" else len(value)
            elif len(key) == 1 and key.isprintable() and len(value) < MAX_INPUT:
                prompt.value = value[:position] + key + value[position:]
                prompt.cursor += 1
            return
        if key in ("?", "help"):
            self.navigate("help")
            return
        if key in ("q", "Q"):
            if self.job:
                self.cancel()
            else:
                self.running = False
            return
        if self.screen == "recorded":
            if key in ("r", "home"):
                self.play_at, self.recorded_index, self.offset = None, 0, 0
                return
            if key in ("left", "right"):
                self.play_at = None
                self.step(-1 if key == "left" else 1)
                return
            if key == " ":
                self.toggle_playback()
                return
        actions = self.actions()
        if key in ("up", "down", "tab") and actions:
            self.selection = (self.selection + (-1 if key == "up" else 1)) % len(actions)
        elif key in ("up", "down"):
            self.offset = max(0, self.offset + (-1 if key == "up" else 1))
        elif key == "enter" and actions:
            actions[self.selection % len(actions)][1]()
        elif key in "123456789" and len(key) == 1 and int(key) <= len(actions):
            self.selection = int(key) - 1
            actions[self.selection][1]()

    def controls(self):
        data = self.progress if self.job else Progress()
        if self.view and not self.job:
            for event in self.view.bundle.events:
                if event.event_type == "exploration.observation":
                    data.apply(event)
        if data.observations:
            lines = []
            for page in data.observations.values():
                lines.append(label("Observed page", page.stage))
                lines.extend(
                    label(item.id, f"{target(item.target)} · {item.matches} matching")
                    for item in page.controls
                )
            return Group(*lines)
        if self.view:
            return Group(
                text("No SDK observation pages in this bundle.", "muted"),
                text("The independent focus traces recorded these controls."),
                self.view.timeline(),
            )
        return text("No browser observation pages received yet.", "muted")

    def dashboard_info(self, *, compact: bool = False):
        package = self.components.get("openminion", {})
        profile = self.components.get("profile", {})
        default_provider = self.options.provider or ("Custom" if self.options.profile else "gemini")
        provider = profile.get("provider", default_provider)
        model = profile.get("model") or UNKNOWN
        sdk = package.get("version") or installed_sdk()
        status_style = "good.bold" if self.diagnostics_status == "Ready" else "warn.bold"
        readiness = text("Workspace readiness", "panel.heading")
        quick_start = text("Quick start", "panel.heading")
        if compact:
            return Group(
                Text.assemble(readiness, "  ", text(self.diagnostics_status, status_style)),
                label("Profile", f"{provider} · {model}"),
                label("OpenMinion", sdk),
                Text.assemble(quick_start, "  4 · Open the verified recording offline"),
            )
        return Group(
            Panel(
                Group(
                    text(self.diagnostics_status, status_style),
                    label("Provider", provider),
                    label("Model", model),
                    label("OpenMinion", sdk),
                ),
                title=readiness,
                title_align="left",
                box=box.ROUNDED,
                border_style="border",
            ),
            text(""),
            Panel(
                Group(
                    text("Explore the bundled booking witness.", "bold"),
                    text("Choose 4 to inspect the recorded verdict and test offline.", "muted"),
                ),
                title=quick_start,
                title_align="left",
                box=box.ROUNDED,
                border_style="border",
            ),
        )

    def body(self, width: int):
        view = self.view
        if self.screen == "setup":
            return Group(
                text("1 / 5  Choose a source", "accent.bold"),
                text(SOURCE_HINTS[self.selection]),
                text(
                    "Next: authorize inputs → hosted consent → confirm behavior → explore.", "muted"
                ),
            )
        if self.screen == "live":
            if self.setup_step == "consent" and self.disclosure:
                provider, models, categories, drafting, budget = self.disclosure
                caps = DEFAULT_CAPS
                return Group(
                    text("3 / 5  Authorize hosted disclosure", "accent.bold"),
                    label("Provider / model", f"{provider} · {', '.join(models)}"),
                    label("SDK", f"OpenMinion {installed_sdk()}"),
                    label(
                        "Sent during exploration",
                        ", ".join(
                            {"report": "complaint", "expected": "confirmed expectation"}.get(
                                item, item
                            )
                            for item in categories
                        ),
                    ),
                    label(
                        "Stays local",
                        "Build files, credentials, and evidence. The provider cannot inspect the reference build.",
                    ),
                    label(
                        "Intent drafting",
                        "Needed · sends the complaint only"
                        if drafting
                        else "Supplied draft · no drafting request",
                    ),
                    label(
                        "Request limits",
                        f"{DRAFT_REQUEST_LIMIT if drafting else 0} drafting · {budget} exploration",
                    ),
                    label(
                        "Time and actions",
                        (f"{DRAFT_TIMEOUT_SECONDS}s drafting · " if drafting else "")
                        + f"{caps.total_investigation_timeout_s}s exploration · "
                        f"{caps.max_tool_calls} tools · {caps.max_try_path_calls} paths · "
                        f"{caps.max_cumulative_physical_keys} keys",
                    ),
                    text("Requests require explicit authorization. Esc goes back.", "warn"),
                )
            if self.setup_step == "drafting":
                return text(
                    "3 / 5  Drafting expected behavior with the authorized provider…", "accent.bold"
                )
            if self.setup_step == "disclosure-details":
                return Group(
                    text("3 / 5  Case details", "accent.bold"),
                    text(self.intake_preview),
                    label(
                        "Disclosure fields",
                        ", ".join(self.disclosure[2]) if self.disclosure else UNKNOWN,
                    ),
                    text(
                        "Esc returns to hosted disclosure. This screen does not authorize requests.",
                        "muted",
                    ),
                )
            if self.setup_step == "review" and self.intent_details:
                review = intent_review(*self.intent_details)
                if self.draft_failure:
                    return Group(
                        text(
                            f"Hosted drafting failed ({self.draft_failure}). "
                            "Review or enter the fields manually.",
                            "warn",
                        ),
                        review,
                    )
                return review
            if self.setup_step == "fields":
                return text("4 / 5  Choose a field to edit", "accent.bold")
        if self.screen == "library":
            return Group(
                text(self.library_status, "muted"),
                *(
                    Group(
                        text(""),
                        label(
                            run.path.name[:8],
                            " · ".join(
                                filter(None, (run.integrity, run.mode, run.verdict, run.timestamp))
                            ),
                            "good" if run.integrity == "Verified" else "warn",
                        ),
                        text(run.report) if run.report else text(run.path.name, "muted"),
                    )
                    for run in self.saved_runs
                ),
            )
        if self.screen == "insights":
            return text("Read the published evaluation and OpenMinion findings.")
        if self.screen == "verify":
            return text(
                "Replay the sealed interaction in sandboxed Chromium and run eligible standalone tests in the detached environment."
            )
        if self.screen in ("loading",):
            return text("Checking evidence integrity…", "accent")
        if self.screen in ("recorded", "live"):
            return self.pipeline(width)
        if self.screen == "result":
            if view:
                return view.verdict()
            failure = self.failure
            status = "CANCELLED" if failure and failure.code == 130 else "FAILED"
            return Panel(
                Group(
                    text(status, "bold"),
                    label("Reason", failure.reason if failure else UNKNOWN),
                    label("Evidence", "Verified bundle unavailable"),
                ),
                border_style="warn" if status == "CANCELLED" else "bad",
                box=box.ROUNDED,
            )
        if self.screen == "compare" and view:
            return view.comparison(width)
        if self.screen == "comparison-details" and view:
            return view.comparison(width, detailed=True)
        if self.screen == "trace" and view:
            return view.aligned_trace()
        if self.screen == "trace-details" and view:
            return view.timeline()
        if self.screen == "controls":
            return self.controls()
        if self.screen in ("evidence", "file-details") and view:
            return view.inventory(detailed=self.screen == "file-details")
        if self.screen == "preview" and view and view.artifact is not None:
            return Group(
                *(
                    label(f"{number:>4}", line)
                    for number, line in enumerate(
                        view.artifact.decode("utf-8", errors="replace").split("\n"), 1
                    )
                )
            )
        if self.screen == "evaluation":
            return evaluation(width)
        if self.screen == "findings":
            return findings()
        if self.screen == "diagnostics":
            return Group(
                text(self.diagnostics_status, "accent"),
                *(
                    label(
                        name.replace("_", " "),
                        "OK" if item["ok"] else "CHECK",
                        "good" if item["ok"] else "warn",
                    ).append(
                        text(
                            f"  {item.get('version') or item.get('model') or item.get('remedy') or ''}"
                        )
                    )
                    for name, item in self.components.items()
                ),
                text(
                    "Offline checks exercise the Chromium sandbox and audit the detached export interpreter.",
                    "muted",
                ),
            )
        if self.screen == "help":
            return Group(
                label("↑ ↓ / Tab", "Move between actions"),
                label("Enter / 1–9", "Select the highlighted or numbered action"),
                label("PgUp / PgDn", "Scroll evidence, prompts, or output"),
                label("← → / Space", "Step recorded events / play or pause"),
                label("Esc", "Go back or cancel and wait for cleanup"),
                label("Q / Ctrl+C", "Exit or request safe cancellation"),
                label("F1 / ?", "Help"),
            )
        return text("")

    def pipeline(self, width: int):
        recorded = self.screen == "recorded"
        view = self.view
        elapsed = None
        if recorded and view:
            progress = Progress(state="AWAITING_PLAYBACK")
            total = len(view.bundle.events)
            complete = self.recorded_index == total
            for event in view.bundle.events[: self.recorded_index]:
                progress.apply(event)
            if complete:
                progress.sealed()
            filled = 12 * self.recorded_index // total if total else 0
            status = "Complete" if complete else "Playing" if self.play_at else "Paused"
            case = view.case()
            event = progress.activity[-1][1] if progress.activity else "Start of recording"
            rows = [
                label(
                    "Playback",
                    f"{'■' * filled}{'·' * (12 - filled)}  Event {self.recorded_index}/{total} · {status}",
                    "accent",
                ),
                label("Verdict", view.status, "accent.bold")
                if complete
                else label("Latest event", event),
                label("Complaint", case.report if case else UNKNOWN),
                label("Expected behavior", view.expected_behavior()),
            ]
            if complete:
                rows.append(label("Evidence seal", "Verified", "good"))
            elif self.recorded_index:
                stored = view.bundle.events[self.recorded_index - 1]
                rows.append(
                    label(
                        "Stored event", f"{stored.event_type} · +{stored.monotonic_ms / 1000:.2f}s"
                    )
                )
            rows.append(progress.recorded_telemetry())
            if not complete:
                rows.extend(
                    label(f"+{stamp / 1000:.2f}s" if stamp is not None else "•", message)
                    for stamp, message in list(progress.activity)[-5:-1][::-1]
                )
            return Group(*rows)
        else:
            progress = self.progress
            elapsed = int((time.monotonic() - self.job.started) * 1000) if self.job else None
            status = progress.state
        rows = list(progress.activity)
        return Group(
            label(
                "5 / 5  Explore and verify"
                if self.next_mode != OFFLINE
                and self.progress.state.startswith(("EXPLOR", "PLAN", "REPLAY", "CHECK"))
                else "Pipeline",
                status,
                "accent",
            ),
            progress.offline_pipeline(elapsed)
            if self.next_mode == OFFLINE
            else Group(progress.pipeline(width), progress.metrics(elapsed)),
            Panel(
                Group(
                    *(
                        label(f"+{stamp / 1000:.2f}s" if stamp is not None else "•", message)
                        for stamp, message in rows[::-1]
                    )
                )
                if rows
                else text("Waiting for the first observed event.", "muted"),
                title="Activity · newest first",
                title_align="left",
                border_style="border",
                box=box.ROUNDED,
            ),
        )


def installed_sdk() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("openminion")
    except PackageNotFoundError:
        return UNKNOWN


def launch(session: _Session) -> int:
    from focuswitness.tui.terminal import (
        DASHBOARD_DESCRIPTION,
        dashboard_content,
        run_terminal,
    )

    if (
        session.args.plain
        or not (session.input_stream.isatty() and session.out.isatty())
        or not sys.stdout.isatty()
    ):
        workspace = Workspace(session.args)
        workspace.diagnostics()
        assert workspace.health_job is not None
        workspace.health_job.thread.join()
        workspace.tick()
        console = Console(
            file=session.out,
            width=80,
            theme=THEME,
            no_color=True,
            force_terminal=False,
            highlight=False,
            markup=False,
        )
        console.print(text("FocusWitness", "bold"), text(DASHBOARD_DESCRIPTION))
        console.print(dashboard_content(workspace, 0, highlight=False))
        console.print(
            text(
                "Interactive mode requires a terminal. Run focuswitness inspect recorded-run for the bundled witness."
            )
        )
        return 0
    workspace = Workspace(session.args, isolated=True)
    try:
        return curses.wrapper(run_terminal, workspace)
    except curses.error:
        session.err.write("Terminal initialization failed. Run focuswitness tui --plain.\n")
        return 7
    finally:
        workspace.close()
