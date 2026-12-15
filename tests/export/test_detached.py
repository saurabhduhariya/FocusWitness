"""Export-lock and ordinary pytest verification against authorized static fixtures."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from focuswitness import testcheck
from focuswitness.contracts import (
    ActionPlan,
    CaseSpec,
    ConfirmedIntent,
    VerificationBinding,
    canonical_json_bytes,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.errors import SCHEMA_VERSION
from focuswitness.evidence import create_run, restore_run, write_exclusive_artifact
from focuswitness.export import render
from focuswitness.fixtures import snapshot
from focuswitness.replay import ValidatedReplay
from focuswitness.server import RegisteredServer, SnapshotHttpServer, StaticServerRegistry
from focuswitness.state import (
    BeginIntentEvent,
    ConfirmIntentEvent,
    StartExploringEvent,
    ValidatePlanEvent,
)
from focuswitness.verdict import Preclassification

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.detached


@pytest.fixture(scope="module")
def inputs():
    report = json.loads((ROOT / "evidence/phase-7/step-7.2-report-to-replay.json").read_bytes())
    case = validate_model_json(CaseSpec, json.dumps(report["case"]))
    intent = validate_model_json(ConfirmedIntent, json.dumps(report["confirmed_intent"]))
    plan = validate_model_json(ActionPlan, json.dumps(report["plan"]))
    return case, ValidatedReplay(plan, intent)


@pytest.fixture(scope="module")
def export_python(tmp_path_factory):
    configured = os.environ.get("FOCUSWITNESS_EXPORT_PYTHON")
    if configured:
        return Path(configured).absolute()
    path = tmp_path_factory.mktemp("export-venv")
    env = os.environ | {"UV_CACHE_DIR": str(ROOT / ".uv-cache")}
    subprocess.run(
        ["uv", "venv", "--offline", "--python", sys.executable, str(path)],
        env=env,
        check=True,
        timeout=30,
    )
    python = path / "bin/python"
    subprocess.run(
        [
            "uv",
            "pip",
            "sync",
            "--default-index",
            "https://pypi.org/simple",
            "--python",
            str(python),
            "--require-hashes",
            "--only-binary",
            ":all:",
            str(ROOT / "requirements-export.lock"),
        ],
        env=env,
        check=True,
        timeout=60,
    )
    return python


def _run(path, case, validated):
    intent = validated.intent
    plan_hash = sha256_canonical(validated.plan)
    run = create_run(
        path, case_id=case.case_id, mode="replay", reference_requested=case.reference is not None
    )
    write_exclusive_artifact(run.run_dir / "intent.json", canonical_json_bytes(intent))
    write_exclusive_artifact(run.run_dir / "plan.json", canonical_json_bytes(validated.plan))
    for event in (
        BeginIntentEvent(),
        ConfirmIntentEvent(intent_hash=intent.intent_hash, consent_digest=intent.consent_digest),
        StartExploringEvent(),
        ValidatePlanEvent(intent_hash=intent.intent_hash, plan_hash=plan_hash),
    ):
        run.apply_transition(run.state.revision, event)
    return run


def _snapshot(fixture, build_id):
    return snapshot(ROOT / "fixtures" / fixture, build_id=build_id, project_root=ROOT)


def _plain(python, path, server):
    return subprocess.run(
        [str(python), "-I", "-m", "pytest", "-q", "--noconftest", str(path)],
        cwd=path.parent,
        env=testcheck._environment(path.parent, server.entry_url),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


@pytest.mark.browser
def test_first_witness_same_bytes_portable_at_plain_pytest(
    inputs, export_python, tmp_path, monkeypatch
):
    case, validated = inputs
    candidate = _snapshot("dev/candidate", case.candidate.id)
    reference = _snapshot("dev/reference", case.reference.id)
    run = _run(tmp_path, case, validated)
    # These variables would perturb fixture selection, plugins or import resolution if inherited.
    monkeypatch.setenv("PYTEST_ADDOPTS", "--definitely-invalid-option")
    monkeypatch.setenv("PYTEST_PLUGINS", "nonexistent_plugin")
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    result = testcheck.verify_run(run, case, validated, candidate, reference, python=export_python)
    verification = result.verification
    assert result.blocker is None and verification.verdict == "WITNESSED"
    assert restore_run(run.run_dir).state.verdict == "WITNESSED"
    source = run.run_dir / "generated/test_focus.py"
    digest = sha256_bytes(source.read_bytes())
    assert {item.check.file_hash for item in result.receipts} == {digest}
    assert [item.process_rc for item in result.receipts] == [1, 1, 1, 0, 0, 0]
    assert [item.check.trial for item in result.receipts] == [1, 2, 3, 1, 2, 3]
    assert len({item.check.execution_id for item in result.receipts}) == 6
    assert [item.check.diagnostic for item in result.receipts] == ["wrong-focus"] * 3 + ["ok"] * 3
    for item in result.receipts[:3]:
        assert (item.exception_type, item.exception_file, item.exception_line) == (
            "FocusReturnMismatch",
            "test_focus.py",
            result.assertion_line,
        )
    for item in result.receipts:
        assert item.lifecycle == ("initial", "activate", "open", "dismiss", "closed", "final")
        assert item.collected == 1
        assert item.check.expected == validated.plan.trigger
    assert result.lock_hash == sha256_bytes((ROOT / "requirements-export.lock").read_bytes())
    durable = json.loads((run.run_dir / "checks/receipts.json").read_bytes())
    assert len(durable["trials"]) == 6 and durable["artifact_hash"] == digest
    assert durable["run_id"] == run.run_id and durable["schema_version"] == SCHEMA_VERSION

    pre = Preclassification(
        binding=verification.candidate.binding,
        expected=validated.intent.expected,
        candidate=verification.candidate,
        reference_requested=True,
        reference=verification.reference,
        disposition="eligible_pair",
        reason="candidate-only-failure",
    )
    registry = StaticServerRegistry()
    standalone = tmp_path / "standalone"
    standalone.mkdir()
    path = standalone / "test_focus.py"
    path.write_bytes(source.read_bytes())
    path.chmod(0o400)
    (standalone / "conftest.py").write_text(
        "raise RuntimeError('untrusted conftest was imported')\n"
    )
    with (
        SnapshotHttpServer(candidate, registry=registry, role="candidate") as buggy,
        SnapshotHttpServer(reference, registry=registry, role="reference") as fixed,
    ):
        swapped = testcheck.check(
            pre,
            validated,
            case=case,
            registry=registry,
            candidate_url=fixed.entry_url,
            reference_url=buggy.entry_url,
            python=export_python,
        )
        assert swapped.verification.verdict == "INCONCLUSIVE"
        assert swapped.blocker == "registered-build-mismatch" and swapped.receipts == ()
        changed = testcheck.check(
            pre,
            validated,
            case=case,
            registry=registry,
            candidate_url=buggy.entry_url,
            reference_url=fixed.entry_url,
            python=export_python,
            source=path.read_bytes() + b"\n",
        )
        assert changed.verification.verdict == "INCONCLUSIVE"
        assert changed.blocker == "untrusted-test" and changed.receipts == ()
        red = _plain(export_python, path, buggy)
        assert red.returncode == 1 and "FocusReturnMismatch" in red.stdout, red.stdout
        green = _plain(export_python, path, fixed)
        assert green.returncode == 0 and "1 passed" in green.stdout, green.stdout
    reordered = _snapshot("controls/reordered-rows-reference", "reordered")
    with SnapshotHttpServer(reordered, registry=registry, role="reference") as server:
        portable = _plain(export_python, path, server)
        assert portable.returncode == 0 and "1 passed" in portable.stdout, portable.stdout
    assert sha256_bytes(path.read_bytes()) == digest

    unreachable = _snapshot("controls/never-open", "never-open")
    trial_dir = tmp_path / "guard-trial"
    trial_dir.mkdir()
    with SnapshotHttpServer(unreachable, registry=registry, role="candidate") as server:
        registered = registry.resolve_origin(server.entry_url)
        guard = testcheck._trial(
            testcheck._artifact(path.read_bytes()),
            validated,
            pre,
            registered,
            1,
            export_python,
            trial_dir,
            30,
        )
    assert guard.process_rc == 1 and guard.exception_type == "ReplayGuard"
    assert (guard.check.outcome, guard.check.stage, guard.check.diagnostic) == (
        "other-fail",
        "open",
        "dialog-not-open",
    )
    assert not registry.active_origins()

    evidence_path = os.environ.get("FOCUSWITNESS_PHASE82_EVIDENCE")
    if evidence_path:
        Path(evidence_path).write_bytes(
            canonical_json_bytes(
                {
                    "schema_version": SCHEMA_VERSION,
                    "mode": "recorded-plan, independent sandboxed Chromium replay, detached pytest",
                    "state": run.state,
                    "verification": verification,
                    "certification": durable,
                    "swap": {"verdict": swapped.verification.verdict, "blocker": swapped.blocker},
                    "plain_pytest_exit_codes": {
                        "candidate": red.returncode,
                        "reference": green.returncode,
                        "reordered_reference": portable.returncode,
                    },
                    "wrong_failure": guard,
                }
            )
        )


@pytest.mark.browser
def test_candidate_only_remains_provisional(inputs, export_python, tmp_path):
    case, validated = inputs
    case = case.model_copy(update={"reference": None})
    intent = ConfirmedIntent.from_expected(
        case_id=case.case_id,
        expected=validated.intent.expected,
        actor=validated.intent.actor,
        approved_build_ids=(case.candidate.id,),
        provider_disclosure=validated.intent.provider_disclosure,
        issued_at=validated.intent.issued_at,
    )
    validated = ValidatedReplay(
        validated.plan.model_copy(update={"intent_hash": intent.intent_hash}), intent
    )
    run = _run(tmp_path, case, validated)
    candidate = _snapshot("dev/candidate", case.candidate.id)
    result = testcheck.verify_run(run, case, validated, candidate, python=export_python)
    assert result.blocker is None and result.verification.verdict == "OBSERVED_MISMATCH"
    assert result.verification.reason == "reference-absent"
    assert [item.process_rc for item in result.receipts] == [1, 1, 1]
    assert run.state.verdict == "OBSERVED_MISMATCH"
    assert run.state.export_state == "UNAVAILABLE"


def test_interpreter_audit_rejects_developer_environment(tmp_path):
    lock = (ROOT / "requirements-export.lock").read_bytes()
    assert not testcheck._audit_interpreter(Path(sys.executable), tmp_path, lock, 5)


@pytest.mark.parametrize(
    ("fault", "diagnostic"),
    [("timeout", "timeout"), ("stdout-only", "invalid-receipt"), ("modified-file", "hash-drift")],
)
def test_trial_requires_a_receipt_and_unchanged_bytes(
    inputs, tmp_path, monkeypatch, fault, diagnostic
):
    case, validated = inputs
    artifact = testcheck._artifact(render(validated.intent, validated))
    pre = Preclassification(
        binding=VerificationBinding(
            run_id=str(uuid.uuid4()),
            intent_hash=validated.intent.intent_hash,
            plan_hash=sha256_canonical(validated.plan),
        ),
        expected=validated.intent.expected,
        candidate=None,
        reference_requested=False,
        reference=None,
        disposition="eligible_single",
        reason="reference-absent",
    )
    build = _snapshot("dev/candidate", case.candidate.id)
    registered = RegisteredServer(
        "http://127.0.0.1:1",
        "http://127.0.0.1:1/index.html",
        case.candidate.id,
        case.candidate.tree_hash,
        "candidate",
        build,
    )

    def launch(args, cwd, env, timeout):
        if fault == "timeout":
            return None
        if fault == "stdout-only":
            return subprocess.run(
                [sys.executable, "-I", "-c", "print('1 passed')"],
                cwd=cwd,
                env=env,
                stdout=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            ).returncode
        source = Path(args[-2])
        source.chmod(0o600)
        source.write_bytes(b"changed after launch")
        (cwd / "result.json").write_bytes(
            canonical_json_bytes(
                testcheck._HookReport(
                    execution_id=args[-1],
                    before=artifact.digest,
                    after=artifact.digest,
                    rc=1,
                    items=(),
                    collection_errors=0,
                    reports=(),
                    observations=(),
                    exception=None,
                )
            )
        )
        return 1

    monkeypatch.setattr(testcheck, "_launch", launch)
    receipt = testcheck._trial(
        artifact,
        validated,
        pre,
        registered,
        1,
        Path(sys.executable),
        tmp_path,
        5,
    )
    assert receipt.check.outcome == "error"
    assert receipt.check.diagnostic == diagnostic
    assert receipt.process_rc == {"timeout": None, "stdout-only": 0, "modified-file": 1}[fault]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("nonce", "invalid-receipt"),
        ("hash", "invalid-receipt"),
        ("collection", "collection-error"),
        ("skip", "skipped"),
        ("xfail", "skipped"),
        ("setup", "setup-error"),
        ("teardown", "teardown-error"),
        ("location", "unexpected-test-result"),
    ],
)
def test_rejects_tampered_or_incomplete_hook_reports(inputs, tmp_path, change, expected):
    _, validated = inputs
    artifact = testcheck._artifact(render(validated.intent, validated))
    source = tmp_path / "test_focus.py"
    nonce = str(uuid.uuid4())
    planned = validated.plan
    observation = testcheck._Observation(
        stage="final",
        expected=planned.trigger,
        actual="body",
        lifecycle=testcheck._LIFECYCLE,
        trigger=planned.trigger,
        dialog=planned.dialog_name,
        subject_proof=planned.subject_proof,
        activate=planned.activate,
        dismiss=planned.dismiss,
        dismiss_target=planned.dismiss_target,
    )
    exception = testcheck._Exception(
        phase="call",
        type="FocusReturnMismatch",
        mismatch=True,
        guard=False,
        file=str(source),
        line=artifact.line,
        site=artifact.site,
        stage="final",
        code="wrong-focus",
        expected=planned.trigger,
        actual="body",
    )
    node = "test_focus.py::test_focus_return"
    phases = tuple(
        testcheck._Phase(node=node, phase=phase, outcome=outcome, xfail=False)
        for phase, outcome in [("setup", "passed"), ("call", "failed"), ("teardown", "passed")]
    )
    report = testcheck._HookReport(
        execution_id=nonce,
        before=artifact.digest,
        after=artifact.digest,
        rc=1,
        items=(node,),
        collection_errors=0,
        reports=phases,
        observations=(observation,),
        exception=exception,
    )
    patch = {
        "nonce": {"execution_id": str(uuid.uuid4())},
        "hash": {"after": "0" * 64},
        "collection": {"collection_errors": 1},
        "skip": {
            "reports": (phases[0], phases[1].model_copy(update={"outcome": "skipped"}), phases[2])
        },
        "xfail": {"reports": (phases[0], phases[1].model_copy(update={"xfail": True}), phases[2])},
        "setup": {"reports": (phases[0].model_copy(update={"outcome": "failed"}), phases[2])},
        "teardown": {"reports": (*phases[:2], phases[2].model_copy(update={"outcome": "failed"}))},
        "location": {"exception": exception.model_copy(update={"line": artifact.line + 1})},
    }
    assert testcheck._interpret(report, 1, nonce, artifact, source, validated)[:2] == (
        "focus-fail",
        "wrong-focus",
    )
    changed = report.model_copy(update=patch[change])
    assert testcheck._interpret(changed, 1, nonce, artifact, source, validated)[:2] == (
        "error",
        expected,
    )
