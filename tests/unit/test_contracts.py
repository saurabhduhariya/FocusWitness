"""Black-box unit and contract tests for Phase 2 Step 2.1 (errors, contracts, config)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from focuswitness.config import (
    DEFAULT_CAPS,
    RuntimeCaps,
    assert_no_secrets,
    load_case_intake,
    load_case_spec,
    project_case_view,
    resolve_build_ref,
    validate_sdk_profile_file,
)
from focuswitness.contracts import (
    SCHEMA_VERSION,
    ActionPlan,
    AgentCaseView,
    Anchor,
    Approval,
    BenchmarkCase,
    BenchmarkResult,
    BrowserObservation,
    BuildAssetEntry,
    BuildManifest,
    BuildRef,
    CaseIntake,
    CaseSpec,
    CompiledNavigationAction,
    ConfirmedIntent,
    ControlObservation,
    DescribeControlsArgs,
    EvidenceFileEntry,
    EvidenceManifest,
    ExecutionTrace,
    ExpectedBehavior,
    ExportResult,
    IntakeBuildInput,
    IntentDraft,
    KeyboardAction,
    Proposal,
    ProviderDisclosure,
    ProviderMeta,
    ReplayResult,
    SemanticTarget,
    SubjectBinding,
    ToolErrorEnvelope,
    ToolEvent,
    ToolResponse,
    ToolSuccessEnvelope,
    ToolVersions,
    TraceEvent,
    TryPathArgs,
    VerificationBinding,
    VerificationResult,
    canonical_json_bytes,
    canonical_json_str,
    compute_consent_digest,
    compute_intent_hash,
    contains_delimited_subject,
    normalize_accessible_name,
    parse_strict_json,
    serialize_tool_response,
    sha256_bytes,
    sha256_canonical,
    validate_action_plan,
    validate_approval_binding,
    validate_model_json,
)
from focuswitness.contracts import TestCheck as ContractTestCheck
from focuswitness.errors import (
    ContractValidationError,
    Failure,
    FocusWitnessError,
    PolicyViolationError,
    SecretDetectedError,
    sanitize_summary,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_ROOT = REPO_ROOT / "src" / "focuswitness"

H_A = "a" * 64
H_B = "b" * 64
H_C = "c" * 64
H_D = "d" * 64
U_1 = "11111111-1111-4111-8111-111111111111"
U_2 = "22222222-2222-4222-9222-222222222222"
U_3 = "33333333-3333-4333-a333-333333333333"
T_1 = "2026-12-13T08:00:00Z"
T_2 = "2026-12-13T08:03:00Z"
T_3 = "2026-12-13T08:04:00Z"


def _make_anchor(kind: str = "row_header", name: str = "Delta") -> Anchor:
    return Anchor(kind=kind, name=name)


def _make_target(
    name: str = "Edit",
    anchor: Anchor | None = None,
) -> SemanticTarget:
    return SemanticTarget(role="button", name=name, anchor=anchor or _make_anchor())


def _make_expected(**overrides: Any) -> ExpectedBehavior:
    data: dict[str, Any] = {
        "subject": _make_anchor(),
        "trigger_name": "Edit",
        "activation": "either",
        "dialog_name": None,
        "dismissal": "escape",
        "dismiss_name": None,
        "return_rule": "invoker",
        "alternative": None,
        "reported_wrong": None,
        "confirmed_at": T_1,
    }
    data.update(overrides)
    return ExpectedBehavior(**data)


def _make_disclosure(**overrides: Any) -> ProviderDisclosure:
    data: dict[str, Any] = {
        "provider_id": "groq",
        "model_id": "openai/gpt-oss-120b",
        "disclosed_fields": ("report", "locale", "expected"),
        "consented": True,
    }
    data.update(overrides)
    return ProviderDisclosure(**data)


def _make_confirmed_intent(**overrides: Any) -> ConfirmedIntent:
    expected = overrides.pop("expected", _make_expected())
    disclosure = overrides.pop("provider_disclosure", _make_disclosure())
    return ConfirmedIntent.from_expected(
        case_id=overrides.pop("case_id", "booking-delta"),
        expected=expected,
        actor=overrides.pop("actor", "human"),
        approved_build_ids=overrides.pop("approved_build_ids", ("cand-b1", "ref-b2")),
        provider_disclosure=disclosure,
        issued_at=overrides.pop("issued_at", T_1),
        **overrides,
    )


def _make_build_manifest(
    build_id: str = "cand-b1",
    entry: str = "index.html",
    assets: tuple[BuildAssetEntry, ...] | None = None,
) -> BuildManifest:
    if assets is None:
        html = b"<!doctype html><title>Test</title>"
        css = b"body { margin: 0; }"
        assets = (
            BuildAssetEntry(
                path="index.html",
                mime="text/html",
                size=len(html),
                sha256=sha256_bytes(html),
            ),
            BuildAssetEntry(
                path="style.css",
                mime="text/css",
                size=len(css),
                sha256=sha256_bytes(css),
            ),
        )
    tree_hash = sha256_canonical(
        {
            "assets": [a.model_dump(mode="json") for a in assets],
            "entry": entry,
        }
    )
    return BuildManifest(
        build_id=build_id,
        entry=entry,
        assets=assets,
        tree_hash=tree_hash,
    )


def _make_build_ref(build_id: str = "cand-b1", tree_hash: str = H_A) -> BuildRef:
    return BuildRef(id=build_id, tree_hash=tree_hash, entry="index.html", asset_count=2)


def _make_control(
    cid: str = "c7",
    target: SemanticTarget | None = None,
    focused: bool = False,
    enabled: bool = True,
    matches: int = 1,
) -> ControlObservation:
    return ControlObservation(
        id=cid,
        target=target or _make_target(),
        visible=True,
        enabled=enabled,
        focused=focused,
        matches=matches,
    )


def _make_initial_obs(
    obs_id: str = "o1",
    controls: tuple[ControlObservation, ...] | None = None,
    complete: bool = True,
    next_cursor: str | None = None,
) -> BrowserObservation:
    return BrowserObservation(
        obs_id=obs_id,
        snapshot_id="s1",
        stage="initial",
        controls=(_make_control(),) if controls is None else controls,
        active="body",
        dialog=None,
        subject_binding=None,
        inside_dialog=False,
        next_cursor=next_cursor,
        complete=complete,
    )


def _make_open_obs(
    obs_id: str = "o2",
    dialog: str = "Edit booking",
    binding_kind: str = "heading_exact_subject",
    subject: str = "Delta",
    observed_name: str = "Delta",
    controls: tuple[ControlObservation, ...] | None = None,
) -> BrowserObservation:
    close_target = SemanticTarget(
        role="button",
        name="Close",
        anchor=Anchor(kind="dialog_name", name=dialog),
    )
    return BrowserObservation(
        obs_id=obs_id,
        snapshot_id="s2",
        stage="open",
        controls=(_make_control("c8", target=close_target, focused=True),)
        if controls is None
        else controls,
        active=close_target,
        dialog=dialog,
        subject_binding=SubjectBinding(
            kind=binding_kind,
            observed_name=observed_name,
            subject=subject,
        ),
        inside_dialog=True,
        next_cursor=None,
        complete=True,
    )


def _make_action_plan(intent: ConfirmedIntent | None = None, **overrides: Any) -> ActionPlan:
    ci = intent or _make_confirmed_intent()
    data: dict[str, Any] = {
        "intent_hash": ci.intent_hash,
        "trigger": _make_target(),
        "dialog_name": "Edit booking",
        "subject_proof": "heading_exact_subject",
        "before": (CompiledNavigationAction(op="tab_until", target=_make_target()),),
        "activate": "Enter",
        "inside": (),
        "dismiss": "Escape",
        "dismiss_target": None,
        "evidence_ids": ("o1", "o2"),
    }
    data.update(overrides)
    return ActionPlan(**data)


def _make_trace_events() -> tuple[TraceEvent, ...]:
    trigger = _make_target()
    close_btn = SemanticTarget(
        role="button",
        name="Close",
        anchor=Anchor(kind="dialog_name", name="Edit booking"),
    )
    binding = SubjectBinding(
        kind="heading_exact_subject",
        observed_name="Delta",
        subject="Delta",
    )
    return (
        TraceEvent(
            seq=0,
            elapsed_ms=0,
            stage="initial",
            key=None,
            active="body",
            visible_dialog=None,
            subject_binding=None,
            inside=False,
            invoker_connected=None,
            code=None,
        ),
        TraceEvent(
            seq=1,
            elapsed_ms=12,
            stage="navigate",
            key="Tab",
            active=trigger,
            visible_dialog=None,
            subject_binding=None,
            inside=False,
            invoker_connected=True,
            code=None,
        ),
        TraceEvent(
            seq=2,
            elapsed_ms=24,
            stage="activate",
            key="Enter",
            active=trigger,
            visible_dialog=None,
            subject_binding=None,
            inside=False,
            invoker_connected=True,
            code=None,
        ),
        TraceEvent(
            seq=3,
            elapsed_ms=35,
            stage="open",
            key=None,
            active=close_btn,
            visible_dialog="Edit booking",
            subject_binding=binding,
            inside=True,
            invoker_connected=True,
            code=None,
        ),
        TraceEvent(
            seq=4,
            elapsed_ms=45,
            stage="dismiss",
            key="Escape",
            active=close_btn,
            visible_dialog="Edit booking",
            subject_binding=binding,
            inside=True,
            invoker_connected=True,
            code=None,
        ),
        TraceEvent(
            seq=5,
            elapsed_ms=60,
            stage="closed",
            key=None,
            active=trigger,
            visible_dialog=None,
            subject_binding=None,
            inside=False,
            invoker_connected=True,
            code=None,
        ),
        TraceEvent(
            seq=6,
            elapsed_ms=260,
            stage="final",
            key=None,
            active=trigger,
            visible_dialog=None,
            subject_binding=None,
            inside=False,
            invoker_connected=True,
            code=None,
        ),
    )


def _make_replay_result(
    build_hash: str = H_A,
    status: str = "FOCUS_MISMATCH",
    actual: SemanticTarget | str | None = None,
    expected: SemanticTarget | None = None,
    stage: str = "final",
    reason: str = "wrong-focus",
    trace_id: str | None = "tr1",
    stable: bool = True,
    binding: VerificationBinding | None = None,
) -> ReplayResult:
    exp = expected if expected is not None else _make_target()
    if actual is None:
        actual = (
            _make_target(anchor=_make_anchor(name="Alpha")) if status == "FOCUS_MISMATCH" else exp
        )
    return ReplayResult(
        build_hash=build_hash,
        binding=binding,
        trace_id=trace_id,
        status=status,
        stage=stage,
        reason=reason,
        actual=actual,
        expected=exp,
        stable=stable,
    )


def _make_checks(
    file_hash: str = H_C,
    build_hash: str = H_A,
    outcome: str = "focus-fail",
    rc: int | None = 1,
    diagnostic: str = "wrong-focus",
    count: int = 3,
    *,
    binding: VerificationBinding | None = None,
) -> tuple[ContractTestCheck, ...]:
    return tuple(
        ContractTestCheck(
            file_hash=file_hash,
            build_hash=build_hash,
            binding=binding,
            execution_id=f"f0000000-1111-4111-8111-{build_hash[0]}{i:011d}",
            expected=_make_target(),
            actual=_make_target(anchor=_make_anchor(name="Alpha"))
            if outcome == "focus-fail"
            else _make_target()
            if outcome == "pass"
            else None,
            trial=i + 1,
            rc=rc,
            node_id="test_focus.py::test_focus_return",
            outcome=outcome,
            stage="final",
            duration_ms=420 + i,
            diagnostic=diagnostic,
        )
        for i in range(count)
    )


def _make_evidence_manifest(**overrides: Any) -> EvidenceManifest:
    files = (
        EvidenceFileEntry(path="result.json", size=128, sha256=H_A),
        EvidenceFileEntry(path="trace.json", size=256, sha256=H_B),
    )
    data: dict[str, Any] = {
        "run_id": U_1,
        "case_id": "booking-delta",
        "mode": "live",
        "started": T_1,
        "finished": T_2,
        "parent": None,
        "versions": ToolVersions(
            focuswitness="0.0.0",
            python="3.11.14",
            pydantic="2.14.4",
            playwright="1.66.0",
            chromium="130.0",
            openminion="0.1.26",
            pytest="8.3.0",
        ),
        "provider": ProviderMeta(
            provider_id="groq",
            model_id="openai/gpt-oss-120b",
            profile_hash=H_C,
            live=True,
        ),
        "files": files,
        "result_path": "result.json",
    }
    data.update(overrides)
    return EvidenceManifest(**data)


def _make_approval(**overrides: Any) -> Approval:
    data: dict[str, Any] = {
        "transaction": U_2,
        "run_id": U_1,
        "artifact_hash": H_A,
        "basename": "test_delta.py",
        "destination_id": H_B,
        "decision": "approved",
        "issued_at": T_1,
        "expires_at": T_2,
    }
    data.update(overrides)
    return Approval(**data)


def _write_static_build(
    root: Path,
    files: dict[str, bytes] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    payload = files or {
        "index.html": b"<!doctype html><html><body><button>Edit</button></body></html>",
        "app.js": b"console.log('ok');",
    }
    for rel, content in payload.items():
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    return root


# ---------------------------------------------------------------------------
# 1. Hard isolation: AST scan + fresh subprocess sys.modules verification
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("filename", ["errors.py", "contracts.py", "config.py"])
def test_no_sdk_or_playwright_imports_in_ast(filename: str) -> None:
    path = PKG_ROOT / filename
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    forbidden_roots = {"openminion", "playwright"}
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in forbidden_roots:
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".", 1)[0]
                if root in forbidden_roots:
                    found.append(node.module)
    assert found == []


@pytest.mark.unit
def test_fresh_subprocess_imports_load_zero_sdk_or_playwright() -> None:
    code = (
        "import json, sys; "
        "import focuswitness.errors, focuswitness.contracts, focuswitness.config; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout) == []


# ---------------------------------------------------------------------------
# 2. Canonical JSON & strict parser
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_canonical_json_formatting_and_no_trailing_newline() -> None:
    raw_str = canonical_json_str({"b": 1, "a": {"y": None, "x": 0}})
    assert raw_str == '{"a":{"x":0,"y":null},"b":1}'
    assert not raw_str.endswith("\n")
    assert canonical_json_bytes({"b": 1, "a": 2}) == b'{"a":2,"b":1}'
    assert sha256_bytes(b"abc") == hashlib.sha256(b"abc").hexdigest()


@pytest.mark.unit
def test_canonical_json_byte_for_byte_roundtrip_all_top_level_models() -> None:
    intent = _make_confirmed_intent()
    plan = _make_action_plan(intent)
    binding = VerificationBinding(
        run_id=U_1, intent_hash=intent.intent_hash, plan_hash=sha256_canonical(plan)
    )
    cand_replay = _make_replay_result(H_A, "FOCUS_MISMATCH", binding=binding)
    ref_replay = _make_replay_result(H_B, "PASS", binding=binding)
    checks = _make_checks(H_C, H_A, "focus-fail", 1, "wrong-focus", binding=binding) + _make_checks(
        H_C, H_B, "pass", 0, "ok", binding=binding
    )
    models = [
        CaseIntake(
            case_id="booking-delta",
            report="Closing Edit for Delta loses focus.",
            candidate=IntakeBuildInput(root="fixtures/dev/cand"),
            reference=IntakeBuildInput(root="fixtures/dev/ref"),
            draft=IntentDraft(uncertain_fields=("subject",), question="Which row?"),
            parent_run=U_2,
        ),
        CaseSpec(
            case_id="booking-delta",
            report="Closing Edit for Delta loses focus.",
            candidate=_make_build_ref("cand-b1", H_A),
            reference=_make_build_ref("ref-b2", H_B),
            parent_run=U_2,
        ),
        IntentDraft(subject=_make_anchor(), uncertain_fields=("activation",), question="Enter?"),
        intent,
        plan,
        _make_build_manifest(),
        ExecutionTrace(
            run_id=U_1,
            build_hash=H_A,
            context_id="ctx1",
            events=_make_trace_events(),
            faults=(),
            complete=True,
        ),
        cand_replay,
        checks[0],
        VerificationResult(
            run_id=U_1,
            intent_hash=intent.intent_hash,
            plan_hash=sha256_canonical(plan),
            expected_behavior=intent.expected,
            candidate=cand_replay,
            reference=ref_replay,
            reference_requested=True,
            checks=checks,
            verdict="WITNESSED",
            reason="candidate-only-failure",
        ),
        _make_evidence_manifest(),
        _make_approval(),
        ExportResult(
            transaction=U_2,
            run_id=U_1,
            artifact_hash=H_A,
            basename="test_delta.py",
            destination_id=H_B,
            decision="denied",
            status="skipped",
            reason="user-denied",
            at=T_3,
        ),
        BenchmarkCase(
            case_id="h3",
            split="heldout",
            input_ref="cases/heldout/h3.json",
            build_pair=(_make_build_ref("cand-b1", H_A), _make_build_ref("ref-b2", H_B)),
            seed=17,
            oracle_ref="cases/oracle/h3.json",
            family="reorder",
        ),
        BenchmarkResult(
            attempt=U_2,
            case_id="h3",
            arm="C",
            rep=1,
            config_hash=H_D,
            run_id=U_1,
            terminal="WITNESSED",
            selected=_make_target(),
            valid_export=True,
            elapsed_ms=8500,
            requests=3,
            tokens_in=None,
            tokens_out=None,
            bytes=1000,
            failure=None,
            evidence_ref="evidence/h3/manifest.json",
        ),
        ToolEvent(
            seq=1,
            run_id=U_1,
            session_id="sess1",
            call_id="call1",
            source="host",
            phase="returned",
            name="describe_controls",
            validated_args_hash=H_A,
            obs_id="o1",
            result_hash=H_B,
            bytes=512,
            elapsed_ms=25,
            code=None,
        ),
        Failure(
            owner="verifier",
            stage="final",
            code="wrong-focus",
            retryable=False,
            summary="Focus landed on Alpha",
        ),
    ]
    for model in models:
        raw = canonical_json_bytes(model)
        parsed = validate_model_json(type(model), raw)
        assert parsed == model
        assert canonical_json_bytes(parsed) == raw
        assert parsed.schema_version == SCHEMA_VERSION


@pytest.mark.unit
def test_parse_strict_json_boundaries_and_rejections() -> None:
    # Duplicate keys (top-level and nested)
    with pytest.raises(ContractValidationError):
        parse_strict_json('{"a": 1, "a": 2}')
    with pytest.raises(ContractValidationError):
        parse_strict_json('{"outer": {"k": 1, "k": 1}}')

    # Depth 12 accepted, depth 13 rejected
    depth_12: Any = "leaf"
    for _ in range(12):
        depth_12 = {"k": depth_12}
    assert parse_strict_json(json.dumps(depth_12)) == depth_12

    depth_13 = {"k": depth_12}
    with pytest.raises(ContractValidationError):
        parse_strict_json(json.dumps(depth_13))

    # List nesting depth also counted
    list_13: Any = 1
    for _ in range(13):
        list_13 = [list_13]
    with pytest.raises(ContractValidationError):
        parse_strict_json(json.dumps(list_13))

    # Size > 64 KiB rejected by default, accepted with explicit override
    big_val = "x" * 65_600
    big_json = json.dumps({"v": big_val})
    assert len(big_json.encode("utf-8")) > 65_536
    with pytest.raises(ContractValidationError):
        parse_strict_json(big_json)
    assert parse_strict_json(big_json, max_bytes=128_000)["v"] == big_val

    # NaN / Infinity / -Infinity rejected
    for token in ("NaN", "Infinity", "-Infinity", "1e9999", "9" * 5000):
        with pytest.raises(ContractValidationError):
            parse_strict_json(f'{{"x": {token}}}')
    with pytest.raises(ContractValidationError):
        parse_strict_json("[" * 2000 + "0" + "]" * 2000)

    # NUL byte rejected and invalid UTF-8 rejected
    with pytest.raises(ContractValidationError):
        parse_strict_json('{"s": "abc\\u0000def"}')
    with pytest.raises(ContractValidationError):
        parse_strict_json(b"\xff\xfe")


@pytest.mark.unit
def test_parse_strict_json_rejects_unpaired_surrogates() -> None:
    with pytest.raises(ContractValidationError):
        parse_strict_json('{"a": "\ud800"}')
    with pytest.raises(ContractValidationError):
        parse_strict_json(b'{"a": "\\ud800"}')
    with pytest.raises(ContractValidationError):
        parse_strict_json(b'{"\\ud800": 1}')
    with pytest.raises(ContractValidationError):
        validate_model_json(Anchor, b'{"kind": "row_header", "name": "\\ud800"}')


@pytest.mark.unit
def test_strict_types_bool_int_guards_and_extra_forbid() -> None:
    # Reject non-dict top-level in validate_model_json
    with pytest.raises(ContractValidationError):
        validate_model_json(Anchor, '["row_header", "Delta"]')

    # Reject string->int, string->bool, bool->int, int->bool
    with pytest.raises(ContractValidationError):
        validate_model_json(
            BuildRef,
            json.dumps({"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": "3"}),
        )
    with pytest.raises(ContractValidationError):
        validate_model_json(
            BuildRef,
            json.dumps({"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": True}),
        )
    with pytest.raises(ContractValidationError):
        validate_model_json(
            CaseIntake,
            json.dumps(
                {
                    "schema_version": True,
                    "case_id": "d1",
                    "report": "Report text",
                    "candidate": {"root": "fixtures/dev"},
                }
            ),
        )
    with pytest.raises(ContractValidationError):
        validate_model_json(
            ControlObservation,
            json.dumps(
                {
                    "id": "c1",
                    "target": {"role": "button", "name": "Edit"},
                    "visible": 1,
                    "enabled": True,
                    "focused": False,
                    "matches": 1,
                }
            ),
        )
    with pytest.raises(ContractValidationError):
        validate_model_json(
            ControlObservation,
            json.dumps(
                {
                    "id": "c1",
                    "target": {"role": "button", "name": "Edit"},
                    "visible": True,
                    "enabled": 1,
                    "focused": False,
                    "matches": 1,
                }
            ),
        )
    with pytest.raises(ContractValidationError):
        validate_model_json(
            ControlObservation,
            json.dumps(
                {
                    "id": "c1",
                    "target": {"role": "button", "name": "Edit"},
                    "visible": True,
                    "enabled": "true",
                    "focused": 0,
                    "matches": 1,
                }
            ),
        )
    # ToolResponse strict discriminator rejects ok=1 and ok=0
    adapter = TypeAdapter(ToolResponse)
    with pytest.raises(ValidationError):
        adapter.validate_json(
            json.dumps({"ok": 1, "obs": _make_initial_obs().model_dump(mode="json")})
        )
    with pytest.raises(ValidationError):
        adapter.validate_json(json.dumps({"ok": 0, "code": "stale-ref", "retryable": True}))

    # extra="forbid"
    with pytest.raises(ContractValidationError):
        validate_model_json(Anchor, '{"kind": "row_header", "name": "Delta", "extra": 1}')

    # Direct Python strict=True rejects raw list for tuple fields
    with pytest.raises(ValidationError):
        ActionPlan(
            intent_hash=H_A,
            trigger=_make_target(),
            dialog_name="Edit",
            subject_proof="heading_exact_subject",
            before=[],  # type: ignore[arg-type]
            activate="Enter",
            inside=(),
            dismiss="Escape",
            dismiss_target=None,
            evidence_ids=("o1",),
        )


@pytest.mark.unit
def test_null_vs_zero_and_deep_immutability() -> None:
    ev_zero = TraceEvent(
        seq=0,
        elapsed_ms=0,
        stage="initial",
        key=None,
        active="body",
        visible_dialog=None,
        subject_binding=None,
        inside=False,
        invoker_connected=None,
        code=None,
    )
    dumped = canonical_json_str(ev_zero)
    assert '"elapsed_ms":0' in dumped
    assert '"seq":0' in dumped
    assert '"key":null' in dumped

    br = BenchmarkResult(
        attempt=U_2,
        case_id="h1",
        arm="A",
        rep=1,
        config_hash=H_A,
        run_id=None,
        terminal="NO_MISMATCH",
        selected=None,
        valid_export=False,
        elapsed_ms=0,
        requests=0,
        tokens_in=None,
        tokens_out=0,
        bytes=0,
        failure=None,
        evidence_ref="r1/res.json",
    )
    br_json = canonical_json_str(br)
    assert '"requests":0' in br_json
    assert '"tokens_in":null' in br_json
    assert '"tokens_out":0' in br_json

    # Deep immutability: frozen=True + tuple sequences
    obs = _make_initial_obs()
    assert isinstance(obs.controls, tuple)
    with pytest.raises(ValidationError):
        obs.obs_id = "mutated"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        obs.controls[0].id = "mutated"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 3. Scalar rules, normalization, and delimited subject matching
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_normalize_accessible_name_and_delimited_subject() -> None:
    assert normalize_accessible_name("  Edit   Delta\tBooking \n ") == "Edit Delta Booking"
    assert normalize_accessible_name("edit") != normalize_accessible_name("Edit")

    assert contains_delimited_subject("Edit Delta", "Delta") is True
    assert contains_delimited_subject("Delta - Edit", "Delta") is True
    assert contains_delimited_subject("Edit (Delta)", "Delta") is True
    assert contains_delimited_subject("DeltaX", "Delta") is False
    assert contains_delimited_subject("PreDelta", "Delta") is False
    assert contains_delimited_subject("Delta_2", "Delta") is False
    assert (
        contains_delimited_subject("Delta East", "Delta", known_subjects=("Delta", "Delta East"))
        is False
    )
    assert (
        contains_delimited_subject(
            "Edit Delta East", "Delta", known_subjects=("Delta", "Delta East")
        )
        is False
    )
    assert (
        contains_delimited_subject("Edit Delta", "Delta", known_subjects=("Delta", "Delta East"))
        is True
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        (Anchor, {"kind": "row_header", "name": "Delta"}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": 3}),
        (
            ExportResult,
            {
                "transaction": U_2,
                "run_id": U_1,
                "artifact_hash": H_A,
                "basename": "test_delta.py",
                "destination_id": H_B,
                "decision": "approved",
                "status": "written",
                "reason": "ok",
                "at": "2026-12-13T08:00:00.123456+00:00",
            },
        ),
    ],
)
def test_scalar_valid_variants(model_cls: type[Any], payload: dict[str, Any]) -> None:
    validated = validate_model_json(model_cls, json.dumps(payload))
    assert validated is not None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        # Bad Sha256Hex (uppercase / short)
        (BuildRef, {"id": "b1", "tree_hash": "A" * 64, "entry": "index.html", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": "a" * 63, "entry": "index.html", "asset_count": 1}),
        # Bad Slug
        (BuildRef, {"id": "-bad", "tree_hash": H_A, "entry": "index.html", "asset_count": 1}),
        (BuildRef, {"id": "bad_slug", "tree_hash": H_A, "entry": "index.html", "asset_count": 1}),
        # Bad RelativeAssetPath
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "../secrets", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "/etc/passwd", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": ".hidden/a.html", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "a//b.html", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "a\\b.html", "asset_count": 1}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "index.html?x=1", "asset_count": 1}),
        # Bad ShortText (untrimmed, empty, control chars, >96 chars)
        (Anchor, {"kind": "row_header", "name": ""}),
        (Anchor, {"kind": "row_header", "name": " Delta"}),
        (Anchor, {"kind": "row_header", "name": "Delta\n"}),
        (Anchor, {"kind": "row_header", "name": "Delta\x7f"}),
        (Anchor, {"kind": "row_header", "name": "Delta\x85"}),
        (Anchor, {"kind": "row_header", "name": "x" * 97}),
        # Bad UtcTimestamp
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker",
                "confirmed_at": "2026-12-13 08:00:00Z",
            },
        ),
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker",
                "confirmed_at": "2026-12-13T08:00:00+05:30",
            },
        ),
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker",
                "confirmed_at": "2026-02-30T00:00:00Z",
            },
        ),
        # Bad Uuid4Str (UUID1 / uppercase)
        (
            ExportResult,
            {
                "transaction": "11111111-1111-1111-8111-111111111111",
                "run_id": U_1,
                "artifact_hash": H_A,
                "basename": "test_delta.py",
                "destination_id": H_B,
                "decision": "approved",
                "status": "written",
                "reason": "ok",
                "at": T_1,
            },
        ),
        # Bad SafePyBasename
        (
            ExportResult,
            {
                "transaction": U_2,
                "run_id": U_1,
                "artifact_hash": H_A,
                "basename": "dir/test_delta.py",
                "destination_id": H_B,
                "decision": "approved",
                "status": "written",
                "reason": "ok",
                "at": T_1,
            },
        ),
        # Bad ReportText
        (
            CaseIntake,
            {
                "case_id": "d1",
                "report": "   ",
                "candidate": {"root": "fixtures/dev"},
            },
        ),
        # Bad Token & IdentifierName
        (
            DescribeControlsArgs,
            {"cursor": "bad/cursor"},
        ),
        (
            ProviderMeta,
            {
                "provider_id": "_bad",
                "model_id": "gpt-oss",
                "profile_hash": H_A,
                "live": False,
            },
        ),
    ],
)
def test_scalar_invalid_variants_rejected(
    model_cls: type[Any],
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ContractValidationError):
        validate_model_json(model_cls, json.dumps(payload))


# ---------------------------------------------------------------------------
# 4. Contract matrix: valid & invalid examples for every contract row
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_all_contract_valid_rows_construct_and_serialize() -> None:
    manifest = _make_build_manifest()
    cand_ref = _make_build_ref("b1", manifest.tree_hash)
    ref_ref = _make_build_ref("b2", H_B)
    intake = CaseIntake(
        case_id="booking-delta",
        report="Closing Edit for Delta loses my place",
        candidate=IntakeBuildInput(root="fixtures/dev/candidate", entry="index.html"),
        reference=IntakeBuildInput(url="http://127.0.0.1:8123", entry="index.html"),
    )
    case_spec = CaseSpec(
        case_id="booking-delta",
        report="Closing Edit for Delta loses my place",
        candidate=cand_ref,
        reference=ref_ref,
        parent_run=U_1,
    )
    expected = _make_expected()
    view = AgentCaseView(report=case_spec.report, expected=expected)
    binding = SubjectBinding(
        kind="title_with_subject",
        observed_name="Edit Delta",
        subject="Delta",
    )
    ctrl = _make_control()
    obs_init = _make_initial_obs(controls=(ctrl,))
    obs_open = _make_open_obs()
    obs_closed = BrowserObservation(
        obs_id="o3",
        snapshot_id="s3",
        stage="closed",
        controls=(),
        active="body",
        dialog=None,
        subject_binding=None,
        inside_dialog=False,
        next_cursor=None,
        complete=True,
    )
    act_tab = KeyboardAction(op="tab_until", ref="c7")
    act_key = KeyboardAction(op="key", key="Enter")
    try_args = TryPathArgs(actions=(act_tab, act_key))
    prop_clarify = Proposal(
        kind="clarify",
        question="Which Delta row?",
        candidates=("c1", "c2"),
    )
    prop_plan = Proposal(
        kind="plan",
        trigger_ref="c7",
        dialog_obs="o2",
        before=(act_tab,),
        activate="Enter",
        inside=(),
        dismiss="Escape",
    )
    tool_ok = ToolSuccessEnvelope(obs=obs_init, trace_id="tr1")
    tool_err = ToolErrorEnvelope(code="stale-ref", retryable=True, obs=None)
    adapter = TypeAdapter(ToolResponse)
    assert adapter.validate_json(canonical_json_bytes(tool_ok)) == tool_ok
    assert adapter.validate_json(canonical_json_bytes(tool_err)) == tool_err
    assert len(serialize_tool_response(tool_ok).encode("utf-8")) <= 960

    for obj in (
        manifest,
        cand_ref,
        intake,
        case_spec,
        view,
        binding,
        obs_init,
        obs_open,
        obs_closed,
        try_args,
        prop_clarify,
        prop_plan,
        tool_ok,
        tool_err,
    ):
        assert len(canonical_json_bytes(obj)) > 0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        # BuildRef asset_count > 100 or 0
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": 0}),
        (BuildRef, {"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": 101}),
        # IntakeBuildInput mixed or neither
        (IntakeBuildInput, {"root": "fixtures/dev", "url": "http://127.0.0.1:8000"}),
        (IntakeBuildInput, {}),
        # CaseSpec same candidate & reference ID
        (
            CaseSpec,
            {
                "schema_version": 1,
                "case_id": "c1",
                "report": "Focus fails.",
                "candidate": {
                    "id": "b1",
                    "tree_hash": H_A,
                    "entry": "index.html",
                    "asset_count": 1,
                },
                "reference": {
                    "id": "b1",
                    "tree_hash": H_B,
                    "entry": "index.html",
                    "asset_count": 1,
                },
            },
        ),
        # AgentCaseView rejects routing/oracle fields
        (
            AgentCaseView,
            {
                "report": "Focus fails.",
                "expected": _make_expected().model_dump(mode="json"),
                "case_id": "leak",
            },
        ),
        # Anchor rejects css kind
        (Anchor, {"kind": "css", "name": ".btn"}),
        # SemanticTarget rejects positional attributes
        (SemanticTarget, {"role": "button", "name": "Edit", "index": 2}),
        # SubjectBinding rejects substring/prefix collisions
        (
            SubjectBinding,
            {"kind": "title_with_subject", "observed_name": "DeltaX", "subject": "Delta"},
        ),
        (
            SubjectBinding,
            {"kind": "heading_exact_subject", "observed_name": "Edit Delta", "subject": "Delta"},
        ),
        # ExpectedBehavior invariants
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "dismiss_name": "Close",
                "return_rule": "invoker",
                "confirmed_at": T_1,
            },
        ),
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker",
                "alternative": {"role": "button", "name": "Save"},
                "confirmed_at": T_1,
            },
        ),
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker_or_alternative",
                "alternative": None,
                "confirmed_at": T_1,
            },
        ),
        (
            ExpectedBehavior,
            {
                "subject": {"kind": "row_header", "name": "Delta"},
                "trigger_name": "Edit",
                "activation": "Enter",
                "dismissal": "escape",
                "return_rule": "invoker",
                "reported_wrong": {
                    "role": "button",
                    "name": "Edit",
                    "anchor": {"kind": "row_header", "name": "Delta"},
                },
                "confirmed_at": T_1,
            },
        ),
        # IntentDraft invariants
        (IntentDraft, {"confirmed_at": T_1}),
        (IntentDraft, {"uncertain_fields": ["subject", "subject"]}),
        (IntentDraft, {"dismissal": "escape", "dismiss_name": "Close"}),
        (
            IntentDraft,
            {"return_rule": "invoker", "alternative": {"role": "button", "name": "Add"}},
        ),
        # ControlObservation visible=False rejected
        (
            ControlObservation,
            {
                "id": "c1",
                "target": {"role": "button", "name": "Edit"},
                "visible": False,
                "enabled": True,
                "focused": False,
                "matches": 1,
            },
        ),
        # BrowserObservation invariants
        (
            BrowserObservation,
            {
                "obs_id": "o1",
                "snapshot_id": "s1",
                "stage": "initial",
                "controls": [],
                "active": "body",
                "dialog": None,
                "inside_dialog": True,
                "next_cursor": None,
                "complete": True,
            },
        ),
        (
            BrowserObservation,
            {
                "obs_id": "o1",
                "snapshot_id": "s1",
                "stage": "open",
                "controls": [],
                "active": "body",
                "dialog": None,
                "inside_dialog": False,
                "next_cursor": None,
                "complete": True,
            },
        ),
        (
            BrowserObservation,
            {
                "obs_id": "o1",
                "snapshot_id": "s1",
                "stage": "initial",
                "controls": [],
                "active": "body",
                "inside_dialog": False,
                "next_cursor": "p2",
                "complete": True,
            },
        ),
        (
            BrowserObservation,
            {
                "obs_id": "o1",
                "snapshot_id": "s1",
                "stage": "initial",
                "controls": [],
                "active": "body",
                "inside_dialog": False,
                "next_cursor": None,
                "complete": False,
            },
        ),
        # KeyboardAction & TryPathArgs
        (KeyboardAction, {"op": "key", "key": "Control+L"}),
        (KeyboardAction, {"op": "tab_until", "selector": "button:nth-child(2)"}),
        (KeyboardAction, {"op": "key", "key": "Tab", "ref": "c1"}),
        (KeyboardAction, {"op": "tab_until"}),
        (TryPathArgs, {"actions": []}),
        (TryPathArgs, {"actions": [{"op": "key", "key": "Tab"}] * 13}),
        # Proposal invariants
        (
            Proposal,
            {
                "kind": "plan",
                "trigger_ref": "c1",
                "dialog_obs": "o2",
                "before": [],
                "activate": "Enter",
                "inside": [],
                "dismiss": "Escape",
                "verdict": "WITNESSED",
            },
        ),
        (
            Proposal,
            {
                "kind": "plan",
                "trigger_ref": "c1",
                "dialog_obs": "o2",
                "before": [{"op": "key", "key": "Escape"}],
                "activate": "Enter",
                "inside": [],
                "dismiss": "Escape",
            },
        ),
        (
            Proposal,
            {
                "kind": "plan",
                "trigger_ref": "c1",
                "dialog_obs": "o2",
                "before": [{"op": "key", "key": "Tab"}] * 11,
                "activate": "Enter",
                "inside": [],
                "dismiss": "Escape",
            },
        ),
        (
            Proposal,
            {"kind": "clarify", "question": "Which row?", "candidates": ["c1"]},
        ),
        (
            Proposal,
            {"kind": "clarify", "question": "Which row?", "candidates": ["c1", "c1"]},
        ),
        (
            Proposal,
            {"kind": "clarify", "question": "Which row?", "activate": "Enter"},
        ),
        # ActionPlan self-invariants
        (
            ActionPlan,
            {
                "schema_version": 1,
                "intent_hash": H_A,
                "trigger": {"role": "button", "name": "Edit"},
                "dialog_name": "Edit booking",
                "subject_proof": "heading_exact_subject",
                "before": [],
                "activate": "Enter",
                "inside": [],
                "dismiss": "Enter",
                "dismiss_target": None,
                "evidence_ids": ["o1"],
            },
        ),
        (
            ActionPlan,
            {
                "schema_version": 1,
                "intent_hash": H_A,
                "trigger": {"role": "button", "name": "Edit"},
                "dialog_name": "Edit booking",
                "subject_proof": "heading_exact_subject",
                "before": [],
                "activate": "Enter",
                "inside": [],
                "dismiss": "Escape",
                "dismiss_target": {
                    "role": "button",
                    "name": "Close",
                    "anchor": {"kind": "dialog_name", "name": "Edit booking"},
                },
                "evidence_ids": ["o1"],
            },
        ),
        # TraceEvent invariants
        (
            TraceEvent,
            {
                "seq": 1,
                "elapsed_ms": 10,
                "stage": "open",
                "active": "body",
                "visible_dialog": None,
                "inside": False,
            },
        ),
        (
            TraceEvent,
            {
                "seq": 5,
                "elapsed_ms": 50,
                "stage": "final",
                "active": "body",
                "visible_dialog": "Edit booking",
                "inside": True,
            },
        ),
        # ProviderMeta secret/URL rejection
        (
            ProviderMeta,
            {
                "provider_id": "groq",
                "model_id": "https://api.groq.com/openai/v1",
                "profile_hash": H_A,
                "live": True,
            },
        ),
        (
            ProviderMeta,
            {
                "provider_id": "groq",
                "model_id": "gsk_1234567890abcdef",
                "profile_hash": H_A,
                "live": True,
            },
        ),
        # ToolEvent invariants
        (
            ToolEvent,
            {
                "schema_version": 1,
                "seq": 1,
                "run_id": U_1,
                "session_id": "s1",
                "call_id": "c1",
                "source": "host",
                "phase": "returned",
                "name": "describe_controls",
                "obs_id": "o1",
                "result_hash": None,
            },
        ),
        (
            ToolEvent,
            {
                "schema_version": 1,
                "seq": 1,
                "run_id": U_1,
                "session_id": "s1",
                "call_id": "c1",
                "source": "host",
                "phase": "denied",
                "name": "try_path",
                "obs_id": "o1",
                "code": "scope-denied",
            },
        ),
        # ProviderDisclosure invalid cases
        (
            ProviderDisclosure,
            {
                "provider_id": "groq",
                "model_id": "gpt-oss",
                "disclosed_fields": [],
                "consented": True,
            },
        ),
        (
            ProviderDisclosure,
            {
                "provider_id": "groq",
                "model_id": "gpt-oss",
                "disclosed_fields": ["report"],
                "consented": 1,
            },
        ),
        # ToolVersions extra field rejected
        (
            ToolVersions,
            {
                "focuswitness": "0.0.0",
                "python": "3.11.14",
                "pydantic": "2.14.4",
                "unknown_tool": "1.0",
            },
        ),
        # BuildManifest mismatched hash / unsorted / duplicate / missing entry
        (
            BuildManifest,
            {
                "schema_version": 1,
                "build_id": "b1",
                "entry": "missing.html",
                "assets": [{"path": "index.html", "mime": "text/html", "size": 10, "sha256": H_A}],
                "tree_hash": H_B,
            },
        ),
        (
            BuildManifest,
            {
                "schema_version": 1,
                "build_id": "b1",
                "entry": "a.html",
                "assets": [
                    {"path": "z.html", "mime": "text/html", "size": 1, "sha256": H_A},
                    {"path": "a.html", "mime": "text/html", "size": 1, "sha256": H_B},
                ],
                "tree_hash": sha256_canonical(
                    {
                        "assets": [
                            {"path": "z.html", "mime": "text/html", "size": 1, "sha256": H_A},
                            {"path": "a.html", "mime": "text/html", "size": 1, "sha256": H_B},
                        ],
                        "entry": "a.html",
                    }
                ),
            },
        ),
        # BenchmarkCase duplicate build IDs
        (
            BenchmarkCase,
            {
                "schema_version": 1,
                "case_id": "h3",
                "split": "heldout",
                "input_ref": "h3.json",
                "build_pair": [
                    {"id": "b1", "tree_hash": H_A, "entry": "index.html", "asset_count": 1},
                    {"id": "b1", "tree_hash": H_B, "entry": "index.html", "asset_count": 1},
                ],
                "seed": 17,
                "oracle_ref": "labels/h3.json",
                "family": "reorder",
            },
        ),
    ],
)
def test_contract_rows_invalid_examples_rejected(
    model_cls: type[Any],
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ContractValidationError):
        validate_model_json(model_cls, json.dumps(payload))


@pytest.mark.unit
def test_serialize_tool_response_enforces_960_byte_cap() -> None:
    long_name = "Button " + ("x" * 80)
    controls = tuple(
        _make_control(f"c{i}", target=_make_target(name=f"{long_name}{i}")) for i in range(4)
    )
    obs = _make_initial_obs(controls=controls)
    resp = ToolSuccessEnvelope(obs=obs, trace_id="tr_long_payload")
    assert len(canonical_json_bytes(resp)) > 960
    with pytest.raises(PolicyViolationError):
        serialize_tool_response(resp)


# ---------------------------------------------------------------------------
# 5. Cross-record host validators
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_confirmed_intent_hash_and_consent_digest_detect_any_mutation() -> None:
    base_expected = _make_expected(
        dialog_name="Edit booking",
        dismissal="button",
        dismiss_name="Close",
        return_rule="invoker_or_alternative",
        alternative=_make_target(name="Add"),
        reported_wrong=_make_target(anchor=_make_anchor(name="Alpha")),
    )
    ci = _make_confirmed_intent(expected=base_expected)
    assert ci.intent_hash == compute_intent_hash(base_expected)
    assert ci.consent_digest == compute_consent_digest(
        ci.case_id,
        ci.actor,
        ci.approved_build_ids,
        ci.provider_disclosure,
        ci.issued_at,
        ci.intent_hash,
    )

    mutations: list[dict[str, Any]] = [
        {"subject": _make_anchor(name="Gamma")},
        {"trigger_name": "Open"},
        {"activation": "Enter"},
        {"dialog_name": "Other dialog"},
        {"dismissal": "escape", "dismiss_name": None},
        {"dismiss_name": "Cancel"},
        {"return_rule": "invoker", "alternative": None},
        {"alternative": _make_target(name="Done")},
        {"reported_wrong": _make_target(anchor=_make_anchor(name="Beta"))},
        {"confirmed_at": T_2},
    ]
    for patch in mutations:
        mutated_expected = base_expected.model_copy(update=patch)
        assert compute_intent_hash(mutated_expected) != ci.intent_hash
        raw = ci.model_dump(mode="json")
        raw["expected"] = mutated_expected.model_dump(mode="json")
        with pytest.raises(ContractValidationError):
            validate_model_json(ConfirmedIntent, json.dumps(raw))

    # Mutating authorization envelope without updating consent_digest fails
    for patch in (
        {"case_id": "other-case"},
        {"actor": "fixture"},
        {"approved_build_ids": ["cand-b1"]},
        {"issued_at": T_2},
    ):
        raw = ci.model_dump(mode="json")
        raw.update(patch)
        with pytest.raises(ContractValidationError):
            validate_model_json(ConfirmedIntent, json.dumps(raw))


@pytest.mark.unit
def test_validate_action_plan_cross_record_rules() -> None:
    intent = _make_confirmed_intent()
    obs_init = _make_initial_obs("o1")
    obs_open = _make_open_obs("o2")
    plan = _make_action_plan(intent)
    validate_action_plan(plan, intent, (obs_init, obs_open))

    # Button dismissal with dismiss_name=None allows Close or Cancel, rejects Submit
    btn_intent = _make_confirmed_intent(
        expected=_make_expected(dismissal="button", dismiss_name=None)
    )
    close_target = SemanticTarget(
        role="button",
        name="Close",
        anchor=Anchor(kind="dialog_name", name="Edit booking"),
    )
    btn_plan = _make_action_plan(
        btn_intent,
        dismiss="Enter",
        dismiss_target=close_target,
    )
    validate_action_plan(btn_plan, btn_intent, (obs_init, obs_open))

    submit_target = SemanticTarget(
        role="button",
        name="Submit",
        anchor=Anchor(kind="dialog_name", name="Edit booking"),
    )
    bad_btn_plan = _make_action_plan(
        btn_intent,
        dismiss="Enter",
        dismiss_target=submit_target,
    )
    with pytest.raises(FocusWitnessError):
        validate_action_plan(bad_btn_plan, btn_intent)

    # Mismatched intent_hash, trigger, dialog_name, activate, dismiss
    bad_plans = [
        _make_action_plan(intent, intent_hash=H_D),
        _make_action_plan(intent, trigger=_make_target(anchor=_make_anchor(name="Alpha"))),
        _make_action_plan(
            _make_confirmed_intent(expected=_make_expected(dialog_name="Edit booking")),
            dialog_name="Wrong dialog",
        ),
        _make_action_plan(
            _make_confirmed_intent(expected=_make_expected(activation="Space")),
            activate="Enter",
        ),
        _make_action_plan(
            intent,
            dismiss="Enter",
            dismiss_target=close_target,
        ),
    ]
    for bad in bad_plans:
        target_intent = (
            _make_confirmed_intent(expected=_make_expected(dialog_name="Edit booking"))
            if bad.dialog_name == "Wrong dialog"
            else (
                _make_confirmed_intent(expected=_make_expected(activation="Space"))
                if bad.activate == "Enter" and bad.intent_hash != intent.intent_hash
                else intent
            )
        )
        with pytest.raises(FocusWitnessError):
            validate_action_plan(bad, target_intent)

    # Foreign / missing evidence_ids, wrong subject_binding, missing tab_until targets
    with pytest.raises(FocusWitnessError):
        validate_action_plan(
            _make_action_plan(intent, evidence_ids=("o1", "foreign")), intent, (obs_init, obs_open)
        )
    with pytest.raises(FocusWitnessError):
        validate_action_plan(plan, intent, (obs_init,))
    wrong_subj_open = _make_open_obs("o2", subject="Alpha", observed_name="Alpha")
    with pytest.raises(FocusWitnessError):
        validate_action_plan(plan, intent, (obs_init, wrong_subj_open))
    missing_tab_plan = _make_action_plan(
        intent,
        before=(
            CompiledNavigationAction(
                op="tab_until",
                target=_make_target(name="Missing"),
            ),
        ),
    )
    with pytest.raises(FocusWitnessError):
        validate_action_plan(missing_tab_plan, intent, (obs_init, obs_open))
    inside_tab_plan = _make_action_plan(
        intent,
        inside=(CompiledNavigationAction(op="tab_until", target=_make_target(name="Ghost")),),
    )
    with pytest.raises(FocusWitnessError):
        validate_action_plan(inside_tab_plan, intent, (obs_init, obs_open))


@pytest.mark.unit
def test_verification_result_cross_record_invariants() -> None:
    expected = _make_confirmed_intent()
    binding = VerificationBinding(run_id=U_1, intent_hash=expected.intent_hash, plan_hash=H_B)
    cand_fail = _make_replay_result(H_A, "FOCUS_MISMATCH", binding=binding)
    ref_pass = _make_replay_result(H_B, "PASS", binding=binding)
    cand_pass = _make_replay_result(H_A, "PASS", binding=binding)
    cand_checks = _make_checks(H_C, H_A, "focus-fail", 1, "wrong-focus", binding=binding)
    ref_checks = _make_checks(H_C, H_B, "pass", 0, "ok", binding=binding)

    with pytest.raises(ValidationError, match="distinct trials"):
        VerificationResult(
            run_id=U_1,
            intent_hash=binding.intent_hash,
            plan_hash=H_B,
            candidate=cand_fail,
            reference=ref_pass,
            reference_requested=True,
            checks=(cand_checks[0],) * 3 + ref_checks,
            verdict="WITNESSED",
            reason="candidate-only-failure",
        )

    # Valid WITNESSED, OBSERVED_MISMATCH, NO_MISMATCH
    VerificationResult(
        run_id=U_1,
        intent_hash=binding.intent_hash,
        plan_hash=H_B,
        expected_behavior=expected.expected,
        candidate=cand_fail,
        reference=ref_pass,
        reference_requested=True,
        checks=cand_checks + ref_checks,
        verdict="WITNESSED",
        reason="candidate-only-failure",
    )
    VerificationResult(
        run_id=U_1,
        intent_hash=binding.intent_hash,
        plan_hash=H_B,
        expected_behavior=expected.expected,
        candidate=cand_fail,
        reference=None,
        reference_requested=False,
        checks=cand_checks,
        verdict="OBSERVED_MISMATCH",
        reason="reference-absent",
    )
    VerificationResult(
        run_id=U_1,
        intent_hash=binding.intent_hash,
        plan_hash=H_B,
        candidate=cand_pass,
        reference=None,
        reference_requested=False,
        checks=(),
        verdict="NO_MISMATCH",
        reason="candidate-pass",
    )

    invalid_cases: list[dict[str, Any]] = [
        # WITNESSED with absent reference
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": None,
            "reference_requested": True,
            "checks": cand_checks,
            "verdict": "WITNESSED",
            "reason": "candidate-only-failure",
        },
        # WITNESSED with < 3 candidate checks
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": ref_pass,
            "reference_requested": True,
            "checks": cand_checks[:2] + ref_checks,
            "verdict": "WITNESSED",
            "reason": "candidate-only-failure",
        },
        # WITNESSED with wrong check outcome on reference
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": ref_pass,
            "reference_requested": True,
            "checks": cand_checks + _make_checks(H_C, H_B, "focus-fail", 1, "wrong-focus"),
            "verdict": "WITNESSED",
            "reason": "candidate-only-failure",
        },
        # WITNESSED with extra foreign/failing check
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": ref_pass,
            "reference_requested": True,
            "checks": cand_checks + ref_checks + _make_checks(H_C, H_D, "error", 2, "err", 1),
            "verdict": "WITNESSED",
            "reason": "candidate-only-failure",
        },
        # WITNESSED with identical candidate & reference build_hash
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": _make_replay_result(H_A, "PASS"),
            "reference_requested": True,
            "checks": cand_checks + _make_checks(H_C, H_A, "pass", 0, "ok"),
            "verdict": "WITNESSED",
            "reason": "candidate-only-failure",
        },
        # OBSERVED_MISMATCH with reference_requested=True
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "expected_behavior": expected.expected,
            "candidate": cand_fail,
            "reference": None,
            "reference_requested": True,
            "checks": cand_checks,
            "verdict": "OBSERVED_MISMATCH",
            "reason": "reference-absent",
        },
        # NO_MISMATCH missing candidate
        {
            "run_id": U_1,
            "intent_hash": binding.intent_hash,
            "plan_hash": H_B,
            "candidate": None,
            "reference": None,
            "reference_requested": False,
            "checks": (),
            "verdict": "NO_MISMATCH",
            "reason": "candidate-pass",
        },
    ]
    for kwargs in invalid_cases:
        with pytest.raises(ValidationError):
            VerificationResult(**kwargs)


@pytest.mark.unit
@pytest.mark.parametrize(
    "kwargs",
    [
        {"rc": 1, "outcome": "focus-fail", "stage": "initial", "diagnostic": "wrong-focus"},
        {"rc": 1, "outcome": "focus-fail", "stage": "final", "diagnostic": "collection-error"},
        {"rc": 1, "outcome": "focus-fail", "stage": "final", "diagnostic": "setup-error"},
        {"rc": 1, "outcome": "focus-fail", "stage": "final", "diagnostic": "timeout"},
        {"rc": 0, "outcome": "focus-fail", "stage": "final", "diagnostic": "wrong-focus"},
        {"rc": 1, "outcome": "pass", "stage": "final", "diagnostic": "ok"},
        {"rc": None, "outcome": "other-fail", "stage": "final", "diagnostic": "other"},
    ],
)
def test_test_check_invalid_combinations_rejected(kwargs: dict[str, Any]) -> None:
    base = {
        "file_hash": H_C,
        "build_hash": H_A,
        "trial": 1,
        "node_id": "test_focus.py::test_focus_return",
        "duration_ms": 100,
    }
    base.update(kwargs)
    with pytest.raises(ValidationError):
        ContractTestCheck(**base)


@pytest.mark.unit
def test_execution_trace_and_replay_result_invariants() -> None:
    events = _make_trace_events()
    # Jumping initial -> final with complete=True rejected
    with pytest.raises(ValidationError):
        ExecutionTrace(
            run_id=U_1,
            build_hash=H_A,
            context_id="ctx1",
            events=(events[0], events[-1]),
            faults=(),
            complete=True,
        )
    # Non-monotonic seq rejected
    bad_seq = events[1].model_copy(update={"seq": 0})
    with pytest.raises(ValidationError):
        ExecutionTrace(
            run_id=U_1,
            build_hash=H_A,
            context_id="ctx1",
            events=(events[0], bad_seq),
            faults=(),
            complete=False,
        )
    # Non-monotonic elapsed_ms rejected
    bad_time = events[2].model_copy(update={"elapsed_ms": 5})
    with pytest.raises(ValidationError):
        ExecutionTrace(
            run_id=U_1,
            build_hash=H_A,
            context_id="ctx1",
            events=(events[0], events[1], bad_time),
            faults=(),
            complete=False,
        )

    # ReplayResult FOCUS_MISMATCH at open rejected; PASS with unequal actual/expected rejected
    with pytest.raises(ValidationError):
        _make_replay_result(status="FOCUS_MISMATCH", stage="open")
    with pytest.raises(ValidationError):
        _make_replay_result(status="FOCUS_MISMATCH", stable=False)
    with pytest.raises(ValidationError):
        _make_replay_result(status="FOCUS_MISMATCH", trace_id=None)
    with pytest.raises(ValidationError):
        _make_replay_result(
            status="PASS",
            actual=_make_target(anchor=_make_anchor(name="Alpha")),
        )
    with pytest.raises(ValidationError):
        _make_replay_result(status="UNREACHED", stage="final", actual=None, stable=False)


@pytest.mark.unit
def test_manifest_approval_export_and_benchmark_invariants() -> None:
    # EvidenceManifest duplicate paths, manifest.json, missing result_path, started > finished
    with pytest.raises(ValidationError):
        _make_evidence_manifest(
            files=(
                EvidenceFileEntry(path="result.json", size=10, sha256=H_A),
                EvidenceFileEntry(path="result.json", size=10, sha256=H_A),
            )
        )
    with pytest.raises(ValidationError):
        _make_evidence_manifest(
            files=(
                EvidenceFileEntry(path="result.json", size=10, sha256=H_A),
                EvidenceFileEntry(path="manifest.json", size=20, sha256=H_B),
            )
        )
    with pytest.raises(ValidationError):
        _make_evidence_manifest(result_path="absent.json")
    with pytest.raises(ValidationError):
        _make_evidence_manifest(started=T_2, finished=T_1)
    with pytest.raises(ValidationError):
        _make_evidence_manifest(parent=U_1)

    # Approval TTL > 5 min and binding checks
    app = _make_approval()
    validate_approval_binding(
        app,
        run_id=U_1,
        artifact_hash=H_A,
        basename="test_delta.py",
        destination_id=H_B,
        now=datetime(2026, 12, 13, 8, 1, 0, tzinfo=timezone.utc),
    )
    with pytest.raises(ValidationError):
        _make_approval(expires_at="2026-12-13T08:06:00Z")
    with pytest.raises(ValidationError):
        _make_approval(issued_at=T_2, expires_at=T_1)
    with pytest.raises(FocusWitnessError):
        validate_approval_binding(
            app,
            run_id=U_1,
            artifact_hash=H_A,
            basename="test_delta.py",
            destination_id=H_B,
            now=datetime(2026, 12, 13, 8, 1, 0),  # naive
        )
    with pytest.raises(FocusWitnessError):
        validate_approval_binding(
            app,
            run_id=U_1,
            artifact_hash=H_A,
            basename="test_delta.py",
            destination_id=H_B,
            now=datetime(2026, 12, 13, 8, 4, 0, tzinfo=timezone.utc),  # expired
        )
    with pytest.raises(FocusWitnessError):
        validate_approval_binding(
            app,
            run_id=U_1,
            artifact_hash=H_C,  # mismatched digest
            basename="test_delta.py",
            destination_id=H_B,
            now=datetime(2026, 12, 13, 8, 1, 0, tzinfo=timezone.utc),
        )

    # ExportResult denied+written rejected
    with pytest.raises(ValidationError):
        ExportResult(
            transaction=U_2,
            run_id=U_1,
            artifact_hash=H_A,
            basename="test_delta.py",
            destination_id=H_B,
            decision="denied",
            status="written",
            reason="user-denied",
            at=T_3,
        )

    # BenchmarkResult error + valid_export=True rejected
    with pytest.raises(ValidationError):
        BenchmarkResult(
            attempt=U_2,
            case_id="h3",
            arm="C",
            rep=1,
            config_hash=H_D,
            run_id=U_1,
            terminal="error",
            selected=None,
            valid_export=True,
            elapsed_ms=100,
            failure="timeout",
            evidence_ref="r1/res.json",
        )
    with pytest.raises(ValidationError):
        BenchmarkResult(
            attempt=U_2,
            case_id="h3",
            arm="C",
            rep=1,
            config_hash=H_D,
            run_id=U_1,
            terminal="error",
            selected=None,
            valid_export=False,
            elapsed_ms=100,
            failure=None,
            evidence_ref="r1/res.json",
        )


# ---------------------------------------------------------------------------
# 6. config.py: caps, secret guards, SDK profile validation, intake resolution
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_runtime_caps_tighten_only() -> None:
    tighter = DEFAULT_CAPS.tighten(max_tool_calls=4, max_try_path_calls=2)
    assert tighter.max_tool_calls == 4
    assert tighter.max_try_path_calls == 2

    with pytest.raises((PolicyViolationError, ContractValidationError, ValidationError)):
        DEFAULT_CAPS.tighten(max_tool_calls=DEFAULT_CAPS.max_tool_calls + 1)

    with pytest.raises((PolicyViolationError, ContractValidationError, ValidationError)):
        RuntimeCaps(max_build_assets=DEFAULT_CAPS.max_build_assets + 1)

    with pytest.raises((PolicyViolationError, ContractValidationError, ValidationError)):
        DEFAULT_CAPS.tighten(max_tool_calls=2, max_try_path_calls=4)


@pytest.mark.unit
def test_secret_detection_and_sdk_profile_validation(tmp_path: Path) -> None:
    profile_summary = validate_sdk_profile_file(REPO_ROOT / "examples" / "groq.json")
    assert profile_summary.profile_hash
    assert len(profile_summary.profile_hash) == 64

    # Normal hyphenated strings MUST NOT trigger SecretDetectedError
    assert_no_secrets(
        {
            "reason": "task-failed",
            "note": "ask-about-delta mask-input desk-item",
            "api_key_env": "GROQ_API_KEY",
        }
    )

    for bad_payload in (
        {"api_key": "inline-value"},
        {"nested": {"secret": "val"}},
        {"text": "leak gsk_abcdefghijklmnop"},
        {"text": "leak sk-abcdefghijklmnop"},
        {"text": "Authorization: Bearer abcdefghijklmnop"},
        {"text": "GROQ_API_KEY=something"},
        {"url": "https://user:pass@example.com/"},
    ):
        with pytest.raises(SecretDetectedError):
            assert_no_secrets(bad_payload)

    # Profile with unsafe flag or inline key rejected
    bad_profile = json.loads((REPO_ROOT / "examples" / "groq.json").read_text(encoding="utf-8"))
    bad_profile["providers"]["groq"]["api_key"] = "gsk_1234567890abcdef"
    bad_path = tmp_path / "bad_groq.json"
    bad_path.write_text(json.dumps(bad_profile), encoding="utf-8")
    with pytest.raises(SecretDetectedError):
        validate_sdk_profile_file(bad_path)

    unsafe_profile = json.loads((REPO_ROOT / "examples" / "groq.json").read_text(encoding="utf-8"))
    unsafe_profile["runtime"]["memory_enabled"] = True
    unsafe_path = tmp_path / "unsafe_groq.json"
    unsafe_path.write_text(json.dumps(unsafe_profile), encoding="utf-8")
    with pytest.raises((PolicyViolationError, ContractValidationError)):
        validate_sdk_profile_file(unsafe_path)


@pytest.mark.unit
def test_intake_resolution_accepts_safe_and_rejects_unsafe_builds(tmp_path: Path) -> None:
    project_root = tmp_path / "proj"
    cand_dir = _write_static_build(project_root / "fixtures" / "cand")
    ref_dir = _write_static_build(project_root / "fixtures" / "ref")

    intake_dict = {
        "schema_version": 1,
        "case_id": "booking-delta",
        "report": "Closing Edit for Delta loses my place.",
        "candidate": {"root": "fixtures/cand", "entry": "index.html"},
        "reference": {"root": "fixtures/ref", "entry": "index.html"},
    }
    intake = load_case_intake(json.dumps(intake_dict))
    assert intake.case_id == "booking-delta"

    spec, cand_manifest, ref_manifest = load_case_spec(
        json.dumps(intake_dict),
        project_root=project_root,
    )
    assert spec.candidate.id != spec.reference.id  # type: ignore[union-attr]
    assert cand_manifest.entry == "index.html"
    assert ref_manifest is not None

    # Registered literal loopback URLs (IPv4 and IPv6) accepted
    reg = {
        "http://127.0.0.1:8123": cand_dir,
        "http://[::1]:8124": ref_dir,
    }
    b_v4, _, _ = resolve_build_ref(
        "url-v4",
        IntakeBuildInput(url="http://127.0.0.1:8123"),
        project_root=project_root,
        registered_urls=reg,
    )
    b_v6, _, _ = resolve_build_ref(
        "url-v6",
        IntakeBuildInput(url="http://[::1]:8124"),
        project_root=project_root,
        registered_urls=reg,
    )
    assert b_v4.asset_count == 2
    assert b_v6.asset_count == 2

    # Rejection cases for URLs via load_case_spec and resolve_build_ref
    for bad_url in (
        "http://localhost:8123",
        "http://0.0.0.0:8123",
        "http://example.com:8123",
        "http://user:pass@127.0.0.1:8123",
        "http://127.0.0.1:8123?x=1",
        "http://127.0.0.1:8123#frag",
        "http://127.0.0.1:9999",  # unknown/unregistered port
        "https://127.0.0.1:8123",
    ):
        bad_intake = {
            "schema_version": 1,
            "case_id": "bad-url",
            "report": "Focus fails.",
            "candidate": {"url": bad_url},
        }
        with pytest.raises(FocusWitnessError):
            load_case_spec(
                json.dumps(bad_intake),
                project_root=project_root,
                registered_urls=reg,
            )

    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "bad-port",
            IntakeBuildInput(url="http://127.0.0.1:9999"),
            project_root=project_root,
            registered_urls=reg,
        )

    # Traversal outside project_root (both load_case_spec and resolve_build_ref)
    with pytest.raises(FocusWitnessError):
        load_case_spec(
            json.dumps(
                {
                    "schema_version": 1,
                    "case_id": "trav",
                    "report": "Focus fails.",
                    "candidate": {"root": "../secrets"},
                }
            ),
            project_root=project_root,
        )
    with pytest.raises((FocusWitnessError, ValidationError)):
        resolve_build_ref(
            "trav",
            IntakeBuildInput(root="../secrets"),
            project_root=project_root,
        )

    # Hidden files
    hidden_dir = _write_static_build(
        project_root / "fixtures" / "hidden",
        {"index.html": b"<html/>", ".env": b"SECRET=1"},
    )
    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "hid",
            IntakeBuildInput(root=str(hidden_dir.relative_to(project_root))),
            project_root=project_root,
        )

    # Symlink inside build root
    sym_dir = _write_static_build(project_root / "fixtures" / "sym")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    os.symlink(outside, sym_dir / "leak.txt")
    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "sym",
            IntakeBuildInput(root="fixtures/sym"),
            project_root=project_root,
        )

    # Source map (.map) rejected
    map_dir = _write_static_build(
        project_root / "fixtures" / "maps",
        {"index.html": b"<html/>", "app.js.map": b"{}"},
    )
    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "maps",
            IntakeBuildInput(root=str(map_dir.relative_to(project_root))),
            project_root=project_root,
        )

    # > 100 assets rejected
    many_files = {f"f{i}.txt": b"x" for i in range(101)}
    many_files["index.html"] = b"<html/>"
    _write_static_build(project_root / "fixtures" / "many", many_files)
    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "many",
            IntakeBuildInput(root="fixtures/many"),
            project_root=project_root,
        )

    # > 10 MiB rejected
    _write_static_build(
        project_root / "fixtures" / "big",
        {"index.html": b"<html/>", "blob.txt": b"a" * (10 * 1024 * 1024 + 1)},
    )
    with pytest.raises(FocusWitnessError):
        resolve_build_ref(
            "big",
            IntakeBuildInput(root="fixtures/big"),
            project_root=project_root,
        )


@pytest.mark.unit
def test_project_case_view_strips_routing_and_build_fields() -> None:
    case = CaseSpec(
        case_id="booking-delta",
        report="Closing Edit for Delta loses my place.",
        candidate=_make_build_ref("cand-b1", H_A),
        reference=_make_build_ref("ref-b2", H_B),
        parent_run=U_1,
    )
    expected = _make_expected()
    view = project_case_view(case, expected)
    assert isinstance(view, AgentCaseView)
    dumped = view.model_dump(mode="json")
    assert set(dumped.keys()) == {"report", "locale", "expected"}
    assert "case_id" not in dumped
    assert "candidate" not in dumped
    assert "reference" not in dumped
    assert "parent_run" not in dumped


# ---------------------------------------------------------------------------
# 7. errors.py: sanitize_summary & Failure validation
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_sanitize_summary_and_failure_validation() -> None:
    raw = (
        "<script>alert('x')</script>\x00\x07 "
        "key=gsk_1234567890abcd sk-1234567890abcd "
        "Bearer tok_1234567890abcd task-failed"
    )
    cleaned = sanitize_summary(raw)
    assert "<" not in cleaned
    assert ">" not in cleaned
    assert "&lt;script&gt;" in cleaned
    assert "\x00" not in cleaned
    assert "\x07" not in cleaned
    assert "gsk_1234567890abcd" not in cleaned
    assert "sk-1234567890abcd" not in cleaned
    assert "tok_1234567890abcd" not in cleaned
    assert "task-failed" in cleaned
    assert len(cleaned) <= 200

    long_cleaned = sanitize_summary("a" * 350)
    assert len(long_cleaned) <= 200

    # Failure allows safe caller-supplied punctuation (', ", &) but rejects raw <, >, control, secrets
    ok_failure = Failure(
        owner="verifier",
        stage="final",
        code="wrong-focus",
        retryable=False,
        summary='Delta\'s "Edit" & Close check failed',
    )
    assert ok_failure.summary is not None

    for bad_summary in (
        "<script>bad</script>",
        "line\x00break",
        "secret gsk_1234567890abcd",
        "x" * 201,
    ):
        with pytest.raises(ValidationError):
            Failure(
                owner="verifier",
                stage="final",
                code="wrong-focus",
                retryable=False,
                summary=bad_summary,
            )

    err = ContractValidationError(
        stage="intake",
        code="invalid-input",
        retryable=False,
        summary="Bad input",
    )
    assert isinstance(err, FocusWitnessError)
    assert err.failure.owner == "intake"
    assert "invalid-input" in str(err)
