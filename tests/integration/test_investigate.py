"""Step 6.2 boundary checks. Synthetic receipts are explicitly test doubles."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from focuswitness import investigate as module
from focuswitness import sdk
from focuswitness.config import project_case_view
from focuswitness.contracts import (
    Anchor,
    BrowserObservation,
    CaseSpec,
    ControlObservation,
    ExecutionTrace,
    IntentDraft,
    KeyboardAction,
    Proposal,
    SemanticTarget,
    SubjectBinding,
    ToolEvent,
    TraceEvent,
    TryPathArgs,
    canonical_json_str,
    sha256_canonical,
)
from focuswitness.errors import ContractValidationError, IntegrityError
from focuswitness.evidence import create_run
from focuswitness.fixtures import snapshot
from focuswitness.intent import confirm

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "examples/groq.json"
BEFORE = (KeyboardAction(op="tab_until", ref="c_trigger"),)
PROPOSAL = Proposal(
    kind="plan",
    trigger_ref="c_trigger",
    dialog_obs="obs_open",
    before=BEFORE,
    activate="Enter",
    inside=(KeyboardAction(op="tab_until", ref="c_cancel"),),
    dismiss="Space",
)


@pytest.fixture
def intake(tmp_path):
    build = snapshot(ROOT / "fixtures/heldout/h2-candidate", build_id="example", project_root=ROOT)
    case = CaseSpec(
        case_id="step62-test",
        report="Closing Spruce's configuration loses focus.",
        candidate=build.build_ref,
    )
    run = create_run(tmp_path / "runs", case_id=case.case_id, mode="mock")
    supplied = IntentDraft(
        subject=Anchor(kind="row_header", name="Spruce"),
        trigger_name="Configure",
        activation="Enter",
        dismissal="button",
        dismiss_name="Cancel",
        return_rule="invoker",
    )
    confirmed = confirm(
        case, PROFILE, run, supplied_draft=supplied, ask=lambda _: "yes", show=lambda _: None
    )
    assert confirmed
    return build, case, run, confirmed


@pytest.fixture
def session(intake):
    build, _, run, confirmed = intake
    trigger = SemanticTarget(role="button", name="Configure", anchor=confirmed.expected.subject)
    close = SemanticTarget(
        role="button", name="Cancel", anchor=Anchor(kind="dialog_name", name="Configure slot")
    )
    binding = SubjectBinding(kind="heading_exact_subject", subject="Spruce", observed_name="Spruce")
    initial = BrowserObservation(
        obs_id="obs_initial",
        snapshot_id="snapshot_initial",
        stage="initial",
        controls=(
            ControlObservation(
                id="c_trigger", target=trigger, visible=True, enabled=True, focused=False, matches=1
            ),
        ),
        active="body",
        inside_dialog=False,
        complete=True,
    )
    opened = BrowserObservation(
        obs_id="obs_open",
        snapshot_id="snapshot_open",
        stage="open",
        dialog="Configure slot",
        controls=(
            ControlObservation(
                id="c_cancel", target=close, visible=True, enabled=True, focused=True, matches=1
            ),
        ),
        active=close,
        inside_dialog=True,
        subject_binding=binding,
        complete=True,
    )
    prefix = TryPathArgs(actions=(*BEFORE, KeyboardAction(op="key", key="Enter")))
    events = []
    for name, obs, args_hash in (
        ("describe_controls", initial, "b" * 64),
        ("try_path", opened, sha256_canonical(prefix)),
    ):
        for phase in ("entered", "returned"):
            events.append(
                ToolEvent(
                    seq=len(events),
                    run_id=run.run_id,
                    session_id="session_current",
                    call_id=f"call_{name}",
                    source="host",
                    phase=phase,
                    name=name,
                    validated_args_hash=args_hash,
                    obs_id=obs.obs_id if phase == "returned" else None,
                    result_hash="a" * 64 if phase == "returned" else None,
                )
            )
    trace = ExecutionTrace(
        run_id=run.run_id,
        build_hash=build.build_ref.tree_hash,
        context_id="context_current",
        events=(
            TraceEvent(
                seq=0,
                elapsed_ms=1,
                stage="open",
                active=close,
                key="Enter",
                visible_dialog="Configure slot",
                subject_binding=binding,
                inside=True,
            ),
        ),
        complete=False,
    )
    return SimpleNamespace(
        events=tuple(events),
        observations={initial.obs_id: initial, opened.obs_id: opened},
        traces=(
            SimpleNamespace(
                call_id="call_try_path",
                observation=opened,
                reached_stage="open",
                trace=trace,
                trace_id="trace_open",
                physical_keys_used=2,
            ),
        ),
        server=SimpleNamespace(snapshot=build),
        run_id=run.run_id,
        session_id="session_current",
        caps=module.DEFAULT_CAPS,
        cancel_event=threading.Event(),
        expected=confirmed.expected,
    )


def test_compact_gemini_proposal_expands_only_matching_opening_receipt(session):
    compact = module.GeminiPlan.model_validate(
        PROPOSAL.model_dump(exclude={"before", "activate"}, exclude_none=True)
    )
    assert module._expand_gemini_proposal(compact, session) == PROPOSAL
    wrong_target = compact.model_copy(update={"trigger_ref": "c_other"})
    with pytest.raises(ContractValidationError) as bad:
        module._expand_gemini_proposal(wrong_target, session)
    assert bad.value.failure.code == "stale-ref"


def test_compile_only_with_current_observations_prefix_and_receipts(intake, session):
    _, _, _, confirmed = intake
    result = module._ground(PROPOSAL, confirmed, session)
    assert result.plan is not None
    assert result.plan.dismiss_target.name == "Cancel"
    assert result.plan.intent_hash == confirmed.intent_hash
    assert result.evidence_ids == ("obs_initial", "obs_open")
    stale = PROPOSAL.model_copy(update={"trigger_ref": "foreign_control"})
    with pytest.raises(ContractValidationError):
        module._ground(stale, confirmed, session)
    original_receipts = session.events
    session.events = original_receipts[:-1]
    with pytest.raises(ContractValidationError):
        module._ground(PROPOSAL, confirmed, session)
    session.events = tuple(
        e.model_copy(update={"session_id": "foreign_session"}) for e in original_receipts
    )
    with pytest.raises(ContractValidationError):
        module._ground(PROPOSAL, confirmed, session)


def test_open_dismissal_ambiguity_needs_a_grounded_clarification(intake, session):
    _, _, _, confirmed = intake
    opened = session.observations["obs_open"]
    duplicate = opened.controls[0].model_copy(update={"matches": 2})
    opened = opened.model_copy(update={"controls": (duplicate,)})
    session.observations["obs_open"] = opened
    session.traces[0].observation = opened
    question = Proposal(kind="clarify", question="Which Cancel button?")
    result = module._ground(question, confirmed, session)
    assert result.reason == "ambiguous-dismissal"
    assert result.evidence_ids == ("obs_open",)
    assert result.plan is None
    with pytest.raises(ContractValidationError):
        module._ground(PROPOSAL, confirmed, session)
    session.events = session.events[:-1]
    with pytest.raises(ContractValidationError):
        module._ground(question, confirmed, session)


@pytest.mark.parametrize("recovers", [True, False])
def test_one_revision_for_malformed_output(intake, session, monkeypatch, recovers):
    _, case, _, confirmed = intake
    messages = []

    def sdk_double(**kwargs):
        assert kwargs["tool_session"] is session
        assert kwargs["output_type"] is Proposal
        assert kwargs["cancel_event"] is session.cancel_event
        correction = kwargs["revision"]("Fabricated plan")
        assert '"last_observation"' in correction and '"code":"invalid-input"' in correction
        assert kwargs["revision"](canonical_json_str(PROPOSAL) if recovers else "{}") is None
        return SimpleNamespace(
            provider_meta=SimpleNamespace(live=False),
            wire_captures=(),
            dispatch_records=(),
            timed_out=False,
            cancelled=False,
        )

    monkeypatch.setattr(sdk, "run_sdk_turn", sdk_double)
    result = module._run_attempt(
        session,
        project_case_view(case, confirmed.expected),
        confirmed,
        PROFILE,
        time.monotonic() + 10,
        False,
        object(),
        lambda kind, data: messages.append((kind, data)),
    )
    assert bool(result.plan) == recovers
    assert [kind for kind, _ in messages].count("revision") == 1


def test_tampered_intent_fails_before_start(intake):
    build, case, run, confirmed = intake
    path = run.run_dir / "intent.json"
    path.write_bytes(path.read_bytes().replace(b"Spruce", b"Other"))
    with pytest.raises(IntegrityError):
        module.investigate(
            case,
            confirmed,
            time.monotonic() + 3,
            run=run,
            candidate=build,
            profile=PROFILE,
            transport=_uncooperative,
        )
    assert run.state.investigation_state == "INTENT_CONFIRMED"


@pytest.mark.parametrize("change", ["report", "candidate"])
def test_different_case_requires_new_hosted_consent(intake, change):
    build, case, run, confirmed = intake
    value = "Different report after hosted authorization."
    if change == "candidate":
        build = snapshot(
            ROOT / "fixtures/heldout/h3-candidate",
            build_id=case.candidate.id,
            project_root=ROOT,
        )
        value = build.build_ref
    changed = case.model_copy(update={change: value})
    with pytest.raises(module.PolicyViolationError, match="recorded consent"):
        module.investigate(
            changed,
            confirmed,
            time.monotonic() + 3,
            run=run,
            candidate=build,
            profile=PROFILE,
            transport=_uncooperative,
        )
    assert run.state.investigation_state == "INTENT_CONFIRMED"


def _uncooperative(_index, _payload):
    time.sleep(20)
    raise AssertionError("Supervisor left an uncooperative attempt running")


def test_supervisor_ends_at_original_deadline(intake):
    build, case, run, confirmed = intake
    started = time.monotonic()
    result = module.investigate(
        case,
        confirmed,
        started + 1,
        run=run,
        candidate=build,
        profile=PROFILE,
        transport=_uncooperative,
    )
    assert result.reason == "timeout"
    assert run.state.investigation_state == "INCONCLUSIVE"
    assert time.monotonic() - started < 5
    assert not (run.run_dir / "plan.json").exists()


@pytest.mark.browser
def test_grounding_accepts_real_sandboxed_open_prefix(intake):
    from focuswitness.contracts import ToolSuccessEnvelope, validate_model_json
    from focuswitness.server import SnapshotHttpServer, StaticServerRegistry
    from focuswitness.tools import BrowserToolSession

    build, _, run, confirmed = intake
    expected = confirmed.expected.model_copy(update={"dismiss_name": "Close"})
    confirmed = type(confirmed).from_expected(
        case_id=confirmed.case_id,
        expected=expected,
        actor=confirmed.actor,
        approved_build_ids=confirmed.approved_build_ids,
        provider_disclosure=confirmed.provider_disclosure,
        issued_at=confirmed.issued_at,
    )
    reg = StaticServerRegistry()
    with SnapshotHttpServer(build, registry=reg, role="candidate") as server:
        with BrowserToolSession(server, reg, expected, run_id=run.run_id) as tools:
            initial = validate_model_json(ToolSuccessEnvelope, tools.invoke_describe_controls()).obs
            ref = next(c.id for c in initial.controls if c.target.anchor == expected.subject)
            before = (KeyboardAction(op="tab_until", ref=ref),)
            opened = validate_model_json(
                ToolSuccessEnvelope,
                tools.invoke_try_path((*before, KeyboardAction(op="key", key="Enter"))),
            ).obs
            close = next(c.id for c in opened.controls if c.target.name == "Close")
            proposal = Proposal(
                kind="plan",
                trigger_ref=ref,
                dialog_obs=opened.obs_id,
                before=before,
                activate="Enter",
                inside=(KeyboardAction(op="tab_until", ref=close),),
                dismiss="Space",
            )
            accepted = module._ground(proposal, confirmed, tools)
            assert accepted.plan.dismiss_target.name == "Close"
            assert accepted.evidence_ids == (initial.obs_id, opened.obs_id)


def _browser_transport(_index, payload):
    import json

    from test_exposure import _control_json_response, _unwrap_tool_msg

    terminal = (payload.get("response_format") or {}).get("json_schema", {}).get(
        "name"
    ) == "ProposalReply"
    if terminal:
        assert all(
            item["role"] != "tool" and not item.get("tool_calls") for item in payload["messages"]
        )
        messages = [
            {"content": json.loads(item["content"])["tool_result"]}
            for item in payload["messages"]
            if item["content"] and item["content"].startswith('{"tool_result":')
        ]
    else:
        messages = [item for item in payload["messages"] if item["role"] == "tool"]
    observations = [
        BrowserObservation.model_validate(_unwrap_tool_msg(item)["obs"], strict=False)
        for item in messages
    ]
    opened = next((obs for obs in observations if obs.stage == "open"), None)
    initial = next((obs for obs in observations if obs.stage == "initial"), None)
    trigger = (
        next((c.id for c in initial.controls if c.target.anchor.name == "Spruce"), None)
        if initial
        else None
    )
    before = [{"op": "tab_until", "ref": trigger}]
    text = ""
    if opened:
        dismissal = next(c.id for c in opened.controls if c.target.name == "Close")
        text = json.dumps(
            {
                "kind": "plan",
                "trigger_ref": trigger,
                "dialog_obs": opened.obs_id,
                "before": before,
                "activate": "Enter",
                "inside": [{"op": "tab_until", "ref": dismissal}],
                "dismiss": "Enter",
            }
        )
    if control := _control_json_response(payload, text):
        return control
    message = {"role": "assistant", "content": text}
    finish = "stop"
    if not opened:
        name = "try_path" if initial else "describe_controls"
        if initial is None:
            assert payload["tool_choice"] == {"type": "function", "function": {"name": name}}
            assert len(payload["tools"]) == 1
            parameters = payload["tools"][0]["function"]["parameters"]
            assert parameters["properties"] == {} and parameters["additionalProperties"] is False
        args = {"actions": [*before, {"op": "key", "key": "Enter"}]} if initial else {}
        finish = "tool_calls"
        message.update(
            content=None,
            tool_calls=[
                {
                    "id": f"call_{name}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ],
        )
    else:
        assert not payload.get("tools")
        assert payload["response_format"]["json_schema"]["name"] == "ProposalReply"
        message["content"] = json.dumps(
            {
                "proposal": json.loads(text),
                "finalization_status": {
                    "status": "final_answer",
                    "reasoning": "Scoped mock complete.",
                    "remaining_work": "",
                    "blocking_reason": "",
                },
            }
        )
    return {
        "model": "openai/gpt-oss-120b",
        "choices": [{"message": message, "finish_reason": finish}],
    }


@pytest.mark.browser
def test_supervised_investigation_stores_a_plan_with_real_browser_receipts(intake, tmp_path):
    from focuswitness.evidence import load_events

    build, case, _, old = intake
    draft = IntentDraft.model_validate(
        old.expected.model_dump(exclude={"confirmed_at"}) | {"dismiss_name": "Close"}
    )
    run = create_run(tmp_path / "fresh-runs", case_id=case.case_id, mode="mock")
    confirmed = confirm(
        case, PROFILE, run, supplied_draft=draft, ask=lambda _: "yes", show=lambda _: None
    )
    assert confirmed
    result = module.investigate(
        case,
        confirmed,
        time.monotonic() + 40,
        run=run,
        candidate=build,
        profile=PROFILE,
        transport=_browser_transport,
    )
    assert result.plan is not None, result
    assert run.state.investigation_state == "PLAN_VALIDATED"
    assert result.plan.dismiss_target.name == "Close"
    assert (run.run_dir / "plan.json").stat().st_mode & 0o777 == 0o600
    events = load_events(run.run_dir)[0]
    assert any(e.event_type == "exploration.sdk" and e.payload["mode"] == "mock" for e in events)
    assert any(
        e.event_type == "exploration.prefix" and "open" in e.payload["stages"] for e in events
    )


@pytest.mark.parametrize("typed_failure", [False, True])
def test_sdk_revision_reuses_the_agent_and_session(monkeypatch, typed_failure):
    from openminion import AgentOutputValidationError

    calls = []

    class AgentDouble:
        def __init__(self, **kwargs):
            assert kwargs["output_type"] is Proposal
            assert kwargs["tools"] == []

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def run(self, message, **kwargs):
            calls.append((message, kwargs))
            if len(calls) == 1 and typed_failure:
                raise AgentOutputValidationError("synthetic typed failure", raw_text="first")
            return SimpleNamespace(
                text="first" if len(calls) == 1 else "second",
                thread_id="thread-original",
                run_state="completed",
                output=None,
                metadata={},
            )

    monkeypatch.setattr(sdk, "Agent", AgentDouble)
    turn = sdk.run_sdk_turn(
        profile_path=PROFILE,
        instructions="Synthetic test",
        user_message="new turn",
        output_type=Proposal,
        timeout_seconds=10,
        transport=lambda *_: pytest.fail("unexpected HTTP"),
        revision=lambda text: "correction" if text == "first" else None,
    )
    assert [message for message, _ in calls] == ["new turn", "correction"]
    first, second = [kwargs for _, kwargs in calls]
    assert first["thread_id"] is None and first["resume"] is False
    assert second["thread_id"] == (None if typed_failure else "thread-original")
    assert second["resume"] is typed_failure
    assert second["timeout_seconds"] <= first["timeout_seconds"]
    assert turn.clean_text == "second"
