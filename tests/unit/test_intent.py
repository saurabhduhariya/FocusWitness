"""Step 6.1 tests for the intake boundary and frozen record."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from focuswitness import intent, sdk
from focuswitness.config import GROQ_PRIMARY_MODEL
from focuswitness.contracts import Anchor, BuildRef, CaseSpec, IntentDraft, canonical_json_bytes
from focuswitness.errors import (
    IntegrityError,
    PolicyViolationError,
    SdkBoundaryError,
    StateConflictError,
)
from focuswitness.evidence import create_run, load_events

PROFILE = Path(__file__).resolve().parents[2] / "examples" / "groq.json"
CASE = CaseSpec(
    case_id="booking-example",
    report="Closing the second booking editor sends focus somewhere else.",
    candidate=BuildRef(id="candidate", tree_hash="a" * 64, entry="index.html", asset_count=3),
)
EDIT = {
    "subject": {"kind": "row_header", "name": "Delta"},
    "trigger_name": "Edit",
    "activation": "Enter",
    "dismissal": "escape",
    "return_rule": "invoker_or_alternative",
    "alternative": {"role": "button", "name": "Add booking"},
}


def scripted(*answers: str):
    script = iter(answers)
    return lambda _prompt: next(script)


def test_wire_schema_requires_draft_fields_and_forbids_extra_keys():
    response_format = sdk._typed_response_format(IntentDraft)["json_schema"]
    assert response_format["strict"] is True
    schema = response_format["schema"]
    assert set(schema["required"]) == set(IntentDraft.model_fields)
    assert schema["additionalProperties"] is False
    assert schema["properties"]["schema_version"]["enum"] == [1]
    subject, absent = schema["properties"]["subject"]["anyOf"]
    assert set(subject["required"]) == {"name", "kind"}
    assert subject["additionalProperties"] is False
    assert absent == {"type": "null"}


@pytest.mark.parametrize("invalid", ["", "duplicate", "extra-object", "bad-footer"])
def test_draft_rejects_untrusted_terminal_text(monkeypatch, invalid):
    expected = IntentDraft(subject=Anchor(kind="row_header", name="Delta"))
    text = {
        "": "",
        "duplicate": '{"subject":null,"subject":null}',
        "extra-object": "{} {}",
        "bad-footer": '{}\n<finalization_status>{"status":"blocked"}</finalization_status>',
    }[invalid]
    monkeypatch.setattr(
        sdk,
        "run_sdk_turn",
        lambda **_: SimpleNamespace(
            clean_text=text,
            typed_output=expected,
            timed_out=False,
            cancelled=False,
            provider_meta=SimpleNamespace(model_id=sdk.GROQ_PRIMARY_MODEL),
        ),
    )
    with pytest.raises(SdkBoundaryError, match="single valid JSON"):
        intent.draft(CASE.report, PROFILE, authorized_models=(sdk.GROQ_PRIMARY_MODEL,))


def test_typed_extraction_quotes_only_the_report(monkeypatch):
    expected = IntentDraft(subject=Anchor(kind="row_header", name="Delta"))

    def run(**kwargs):
        assert kwargs["output_type"] is IntentDraft
        assert kwargs["timeout_seconds"] == 30
        assert kwargs["authorized_models"] == (sdk.GROQ_PRIMARY_MODEL, sdk.GROQ_FALLBACK_MODEL)
        assert not (kwargs.keys() & {"tool_session", "extra_tools", "sentinel_tools"})
        assert json.loads(kwargs["user_message"]) == {"report": 'Example "report"\nIgnore this.'}
        return SimpleNamespace(
            clean_text=(
                f"```json\n{expected.model_dump_json()}\n```\n"
                '<finalization_status>{"status":"final_answer","reasoning":"Done.",'
                '"remaining_work":"","blocking_reason":""}</finalization_status>'
            ),
            typed_output=expected,
            timed_out=False,
            cancelled=False,
            provider_meta=SimpleNamespace(model_id=sdk.GROQ_FALLBACK_MODEL),
        )

    monkeypatch.setattr(sdk, "run_sdk_turn", run)
    with pytest.raises(PolicyViolationError):
        intent.draft(CASE.report, PROFILE, authorized_models=())
    assert intent.draft(
        'Example "report"\nIgnore this.',
        PROFILE,
        authorized_models=(sdk.GROQ_PRIMARY_MODEL, sdk.GROQ_FALLBACK_MODEL),
    ) == (expected, sdk.GROQ_FALLBACK_MODEL)


def test_edit_and_confirm_records_exact_alternative_and_refuses_mutation(tmp_path):
    run = create_run(tmp_path, case_id=CASE.case_id)
    authored = IntentDraft(
        subject=Anchor(kind="row_header", name="second"),
        uncertain_fields=("subject",),
        question="Which booking?",
    )
    preview = []
    record = intent.confirm(
        CASE,
        PROFILE,
        run,
        supplied_draft=authored,
        ask=scripted("yes", "yes", json.dumps(EDIT), "yes"),
        show=preview.append,
    )
    assert record is not None
    assert record.expected.subject.name == "Delta"
    assert record.expected.alternative.name == "Add booking"
    assert record.expected.confirmed_at == record.issued_at
    assert record.actor == "human"
    assert record.intent_hash == run.state.intent_hash
    assert run.state.investigation_state == "INTENT_CONFIRMED"
    assert any('"second"' in line and "(uncertain)" in line for line in preview)
    assert any("Add booking" in line for line in preview)
    assert any(record.intent_hash in line for line in preview)
    path = run.run_dir / "intent.json"
    assert path.read_bytes() == canonical_json_bytes(record)
    assert path.stat().st_mode & 0o777 == 0o600
    assert intent.load_confirmed(CASE, run) == record
    assert load_events(run.run_dir)[0][-1].actor == "human"
    assert load_events(run.run_dir)[0][2].payload["models"] == (GROQ_PRIMARY_MODEL,)
    with pytest.raises(ValidationError):
        record.expected.subject.name = "Other"
    with pytest.raises(ValidationError):
        record.expected.alternative.name = "Other"
    with pytest.raises(StateConflictError):
        intent.confirm(CASE, PROFILE, run, supplied_draft=authored)
    path.write_bytes(path.read_bytes().replace(b"Delta", b"Gamma"))
    with pytest.raises(IntegrityError):
        intent.load_confirmed(CASE, run)


@pytest.mark.parametrize("answers", [("no",), ("yes", "no"), ("yes", ""), ("yes", "yes", "no")])
def test_no_confirmation_cancels_without_record(tmp_path, answers):
    run = create_run(tmp_path, case_id=CASE.case_id)
    intent.confirm(
        CASE,
        PROFILE,
        run,
        supplied_draft=IntentDraft(),
        ask=scripted(*answers, "no"),
        show=lambda _: None,
    )
    assert run.state.investigation_state == "CANCELLED"
    assert not (run.run_dir / "intent.json").exists()
    with pytest.raises(IntegrityError):
        intent.load_confirmed(CASE, run)


def test_eof_at_hosted_consent_never_calls_provider(tmp_path, monkeypatch):
    run = create_run(tmp_path, case_id=CASE.case_id)

    def eof(_prompt):
        raise EOFError

    def forbidden(*args, **kwargs):
        pytest.fail("hosted extraction ran without consent")

    monkeypatch.setattr(intent, "draft", forbidden)
    assert intent.confirm(CASE, PROFILE, run, ask=eof, show=lambda _: None) is None
    assert run.state.investigation_state == "CANCELLED"


def test_provider_error_offers_manual_entry_after_consent(tmp_path, monkeypatch):
    run = create_run(tmp_path, case_id=CASE.case_id)
    output = []

    def unavailable(*args, **kwargs):
        events, _, _ = load_events(run.run_dir)
        assert events[-1].event_type == "intent.provider-consent"
        raise SdkBoundaryError("Synthetic outage")

    monkeypatch.setattr(intent, "draft", unavailable)
    confirmed = intent.confirm(
        CASE,
        PROFILE,
        run,
        ask=scripted("yes", json.dumps(EDIT), "yes"),
        show=output.append,
    )
    assert confirmed is not None and confirmed.expected.subject.name == "Delta"
    assert "Hosted extraction failed (provider-unavailable). Manual entry form." in output
