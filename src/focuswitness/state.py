"""Run state machines, guarded transitions, and central error-to-state mapping."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal, Protocol, runtime_checkable

from pydantic import Discriminator, StrictBool, Tag, ValidationError, model_validator

from focuswitness.contracts import (
    Approval,
    CanonicalModel,
    ExportResult,
    IntentActor,
    NonNegInt,
    RunMode,
    Sha256Hex,
    ShortText,
    Slug,
    UtcTimestamp,
    Uuid4Str,
    VerificationResult,
    parse_utc_timestamp,
    validate_approval_binding,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    ExportError,
    Failure,
    FocusWitnessError,
    StateConflictError,
    StrictSchemaVersion,
    sanitize_summary,
)

StateConflict = StateConflictError

InvestigationState = Literal[
    "CREATED",
    "INTENT_PENDING",
    "INTENT_CONFIRMED",
    "EXPLORING",
    "PLAN_VALIDATED",
    "REPLAYING",
    "CHECKING_TEST",
    "WITNESSED",
    "OBSERVED_MISMATCH",
    "NO_MISMATCH",
    "NEEDS_CLARIFICATION",
    "INCONCLUSIVE",
    "CANCELLED",
    "FAILED",
]

ExportState = Literal[
    "UNAVAILABLE",
    "PENDING",
    "APPROVED",
    "EXPORTED",
    "DENIED",
    "CANCELLED",
    "ERROR",
]

EventActor = Literal["host", "human", "sdk", "browser", "verifier", "export", "fixture"]

VERDICT_STATES: frozenset[InvestigationState] = frozenset(
    {
        "WITNESSED",
        "OBSERVED_MISMATCH",
        "NO_MISMATCH",
        "NEEDS_CLARIFICATION",
        "INCONCLUSIVE",
    }
)

OPERATIONAL_TERMINAL_STATES: frozenset[InvestigationState] = frozenset({"CANCELLED", "FAILED"})

TERMINAL_INVESTIGATION_STATES: frozenset[InvestigationState] = (
    VERDICT_STATES | OPERATIONAL_TERMINAL_STATES
)

NONTERMINAL_INVESTIGATION_STATES: frozenset[InvestigationState] = frozenset(
    {
        "CREATED",
        "INTENT_PENDING",
        "INTENT_CONFIRMED",
        "EXPLORING",
        "PLAN_VALIDATED",
        "REPLAYING",
        "CHECKING_TEST",
    }
)

EXPORT_ELIGIBLE_VERDICTS: frozenset[InvestigationState] = frozenset(
    {"WITNESSED", "OBSERVED_MISMATCH"}
)

TERMINAL_EXPORT_STATES: frozenset[ExportState] = frozenset({"EXPORTED", "CANCELLED"})

ALLOWED_INVESTIGATION_TRANSITIONS: dict[InvestigationState, frozenset[InvestigationState]] = {
    "CREATED": frozenset({"INTENT_PENDING", "PLAN_VALIDATED", "CANCELLED", "FAILED"}),
    "INTENT_PENDING": frozenset({"INTENT_CONFIRMED", "NEEDS_CLARIFICATION", "CANCELLED", "FAILED"}),
    "INTENT_CONFIRMED": frozenset({"EXPLORING", "CANCELLED", "FAILED"}),
    "EXPLORING": frozenset(
        {
            "EXPLORING",
            "NEEDS_CLARIFICATION",
            "PLAN_VALIDATED",
            "INCONCLUSIVE",
            "CANCELLED",
            "FAILED",
        }
    ),
    "PLAN_VALIDATED": frozenset({"REPLAYING", "CANCELLED", "FAILED"}),
    "REPLAYING": frozenset(
        {
            "NEEDS_CLARIFICATION",
            "INCONCLUSIVE",
            "NO_MISMATCH",
            "CHECKING_TEST",
            "CANCELLED",
            "FAILED",
        }
    ),
    "CHECKING_TEST": frozenset(
        {"INCONCLUSIVE", "WITNESSED", "OBSERVED_MISMATCH", "CANCELLED", "FAILED"}
    ),
    "WITNESSED": frozenset(),
    "OBSERVED_MISMATCH": frozenset(),
    "NO_MISMATCH": frozenset(),
    "NEEDS_CLARIFICATION": frozenset(),
    "INCONCLUSIVE": frozenset(),
    "CANCELLED": frozenset(),
    "FAILED": frozenset(),
}

ALLOWED_EXPORT_TRANSITIONS: dict[ExportState, frozenset[ExportState]] = {
    "UNAVAILABLE": frozenset({"PENDING"}),
    "PENDING": frozenset({"APPROVED", "DENIED", "CANCELLED", "ERROR"}),
    "APPROVED": frozenset({"EXPORTED", "CANCELLED", "ERROR"}),
    "DENIED": frozenset({"PENDING"}),
    "ERROR": frozenset({"PENDING"}),
    "CANCELLED": frozenset(),
    "EXPORTED": frozenset(),
}


class RunState(CanonicalModel):
    """Immutable run state spanning independent investigation and export axes."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    run_id: Uuid4Str
    case_id: Slug
    mode: RunMode
    parent_run: Uuid4Str | None = None
    reference_requested: StrictBool = False
    revision: NonNegInt = 0
    investigation_state: InvestigationState = "CREATED"
    export_state: ExportState = "UNAVAILABLE"
    intent_hash: Sha256Hex | None = None
    consent_digest: Sha256Hex | None = None
    plan_hash: Sha256Hex | None = None
    pending_artifact_hash: Sha256Hex | None = None
    eligible_artifact_hash: Sha256Hex | None = None
    exploring_correction_used: StrictBool = False
    verdict: InvestigationState | None = None
    active_export_transaction: Uuid4Str | None = None
    active_approval: Approval | None = None
    used_export_transactions: tuple[Uuid4Str, ...] = ()
    export_result: ExportResult | None = None
    last_reason: Slug | None = None
    last_failure: Failure | None = None

    @model_validator(mode="after")
    def _validate_run_state(self) -> RunState:
        if self.parent_run is not None and self.parent_run == self.run_id:
            raise ValueError("parent_run must differ from run_id")
        if self.investigation_state in VERDICT_STATES:
            if self.verdict != self.investigation_state:
                raise ValueError("verdict must equal terminal verdict investigation_state")
        elif self.verdict is not None:
            raise ValueError("verdict must be None unless investigation_state is a verdict")

        if self.investigation_state in ("INTENT_CONFIRMED", "EXPLORING"):
            if self.intent_hash is None or self.consent_digest is None:
                raise ValueError(
                    "INTENT_CONFIRMED and EXPLORING require intent_hash and consent_digest"
                )
        if self.investigation_state in (
            "PLAN_VALIDATED",
            "REPLAYING",
            "CHECKING_TEST",
            "WITNESSED",
            "OBSERVED_MISMATCH",
        ):
            if self.intent_hash is None or self.plan_hash is None:
                raise ValueError(f"{self.investigation_state} requires intent_hash and plan_hash")
        if self.investigation_state == "CHECKING_TEST" and self.pending_artifact_hash is None:
            raise ValueError("CHECKING_TEST requires pending_artifact_hash")
        if self.investigation_state == "WITNESSED":
            if not self.reference_requested or self.eligible_artifact_hash is None:
                raise ValueError("WITNESSED requires reference_requested=True and artifact hash")
        if self.investigation_state == "OBSERVED_MISMATCH":
            if self.reference_requested or self.eligible_artifact_hash is None:
                raise ValueError(
                    "OBSERVED_MISMATCH requires reference_requested=False and artifact hash"
                )

        if len(set(self.used_export_transactions)) != len(self.used_export_transactions):
            raise ValueError("used_export_transactions must be unique")

        if self.export_state != "UNAVAILABLE":
            if (
                self.investigation_state not in EXPORT_ELIGIBLE_VERDICTS
                or self.eligible_artifact_hash is None
            ):
                raise ValueError(
                    "export_state cannot leave UNAVAILABLE without eligible finalized verdict"
                )
        if self.export_state == "PENDING":
            if (
                self.active_export_transaction is None
                or self.active_approval is not None
                or self.active_export_transaction in self.used_export_transactions
            ):
                raise ValueError(
                    "PENDING export requires fresh active transaction without approval"
                )
        elif self.export_state == "APPROVED":
            if (
                self.active_export_transaction is None
                or self.active_approval is None
                or self.active_approval.transaction != self.active_export_transaction
                or self.active_approval.run_id != self.run_id
                or self.active_approval.artifact_hash != self.eligible_artifact_hash
                or self.active_approval.decision != "approved"
                or self.active_export_transaction in self.used_export_transactions
            ):
                raise ValueError("APPROVED export requires matching unused Approval")
        elif self.export_state == "EXPORTED":
            if (
                self.active_export_transaction is not None
                or self.active_approval is not None
                or self.export_result is None
                or self.export_result.run_id != self.run_id
                or self.export_result.artifact_hash != self.eligible_artifact_hash
                or self.export_result.decision != "approved"
                or self.export_result.status not in ("written", "identical")
                or self.export_result.transaction not in self.used_export_transactions
            ):
                raise ValueError("EXPORTED state requires matching finalized ExportResult")
        elif self.export_state in ("DENIED", "CANCELLED", "ERROR"):
            if self.active_export_transaction is not None or self.active_approval is not None:
                raise ValueError(
                    f"Export state {self.export_state} must clear active transaction and approval"
                )
        return self


# ---------------------------------------------------------------------------
# Typed State Transition Events
# ---------------------------------------------------------------------------


class _BaseStateEvent(CanonicalModel):
    actor: EventActor | None = None


class BeginIntentEvent(_BaseStateEvent):
    kind: Literal["begin_intent"] = "begin_intent"


class ConfirmIntentEvent(_BaseStateEvent):
    kind: Literal["confirm_intent"] = "confirm_intent"
    intent_hash: Sha256Hex
    consent_digest: Sha256Hex
    confirmed_by: IntentActor = "human"


class StartExploringEvent(_BaseStateEvent):
    kind: Literal["start_exploring"] = "start_exploring"


class RetryExploringEvent(_BaseStateEvent):
    kind: Literal["retry_exploring"] = "retry_exploring"
    reason: Slug


class ValidatePlanEvent(_BaseStateEvent):
    kind: Literal["validate_plan"] = "validate_plan"
    intent_hash: Sha256Hex
    plan_hash: Sha256Hex
    consent_digest: Sha256Hex | None = None


class StartReplayEvent(_BaseStateEvent):
    kind: Literal["start_replay"] = "start_replay"


class StartCheckingTestEvent(_BaseStateEvent):
    kind: Literal["start_checking_test"] = "start_checking_test"
    artifact_hash: Sha256Hex


class RequestClarificationEvent(_BaseStateEvent):
    kind: Literal["request_clarification"] = "request_clarification"
    reason: Slug
    question: ShortText | None = None


class CompleteNoMismatchEvent(_BaseStateEvent):
    kind: Literal["complete_no_mismatch"] = "complete_no_mismatch"
    reason: Literal["candidate-pass", "both-pass"]


class CompleteInconclusiveEvent(_BaseStateEvent):
    kind: Literal["complete_inconclusive"] = "complete_inconclusive"
    reason: Slug
    failure: Failure | None = None


class CompleteObservedMismatchEvent(_BaseStateEvent):
    kind: Literal["complete_observed_mismatch"] = "complete_observed_mismatch"
    reason: Literal["reference-absent"] = "reference-absent"
    artifact_hash: Sha256Hex
    verification: VerificationResult | None = None


class CompleteWitnessedEvent(_BaseStateEvent):
    kind: Literal["complete_witnessed"] = "complete_witnessed"
    reason: Literal["candidate-only-failure"] = "candidate-only-failure"
    artifact_hash: Sha256Hex
    verification: VerificationResult | None = None


class CancelInvestigationEvent(_BaseStateEvent):
    kind: Literal["cancel_investigation"] = "cancel_investigation"
    reason: Slug = "user-cancelled"
    failure: Failure | None = None


class FailInvestigationEvent(_BaseStateEvent):
    kind: Literal["fail_investigation"] = "fail_investigation"
    reason: Slug
    failure: Failure | None = None


class StageExportEvent(_BaseStateEvent):
    kind: Literal["stage_export"] = "stage_export"
    transaction: Uuid4Str
    artifact_hash: Sha256Hex


class ApproveExportEvent(_BaseStateEvent):
    kind: Literal["approve_export"] = "approve_export"
    approval: Approval
    now: UtcTimestamp


class CompleteExportEvent(_BaseStateEvent):
    kind: Literal["complete_export"] = "complete_export"
    export_result: ExportResult
    now: UtcTimestamp


class DenyExportEvent(_BaseStateEvent):
    kind: Literal["deny_export"] = "deny_export"
    transaction: Uuid4Str
    reason: Slug = "user-denied"


class CancelExportEvent(_BaseStateEvent):
    kind: Literal["cancel_export"] = "cancel_export"
    transaction: Uuid4Str
    reason: Slug = "user-cancelled"


class FailExportEvent(_BaseStateEvent):
    kind: Literal["fail_export"] = "fail_export"
    transaction: Uuid4Str
    reason: Slug
    failure: Failure | None = None


def _event_discriminator(value: Any) -> str | None:
    if isinstance(value, CanonicalModel):
        return getattr(value, "kind", None)
    if isinstance(value, dict):
        kind = value.get("kind")
        return kind if isinstance(kind, str) else None
    return None


StateEvent = Annotated[
    Annotated[BeginIntentEvent, Tag("begin_intent")]
    | Annotated[ConfirmIntentEvent, Tag("confirm_intent")]
    | Annotated[StartExploringEvent, Tag("start_exploring")]
    | Annotated[RetryExploringEvent, Tag("retry_exploring")]
    | Annotated[ValidatePlanEvent, Tag("validate_plan")]
    | Annotated[StartReplayEvent, Tag("start_replay")]
    | Annotated[StartCheckingTestEvent, Tag("start_checking_test")]
    | Annotated[RequestClarificationEvent, Tag("request_clarification")]
    | Annotated[CompleteNoMismatchEvent, Tag("complete_no_mismatch")]
    | Annotated[CompleteInconclusiveEvent, Tag("complete_inconclusive")]
    | Annotated[CompleteObservedMismatchEvent, Tag("complete_observed_mismatch")]
    | Annotated[CompleteWitnessedEvent, Tag("complete_witnessed")]
    | Annotated[CancelInvestigationEvent, Tag("cancel_investigation")]
    | Annotated[FailInvestigationEvent, Tag("fail_investigation")]
    | Annotated[StageExportEvent, Tag("stage_export")]
    | Annotated[ApproveExportEvent, Tag("approve_export")]
    | Annotated[CompleteExportEvent, Tag("complete_export")]
    | Annotated[DenyExportEvent, Tag("deny_export")]
    | Annotated[CancelExportEvent, Tag("cancel_export")]
    | Annotated[FailExportEvent, Tag("fail_export")],
    Discriminator(_event_discriminator),
]

_DEFAULT_EVENT_ACTORS: dict[str, EventActor] = {
    "begin_intent": "host",
    "confirm_intent": "human",
    "start_exploring": "host",
    "retry_exploring": "sdk",
    "validate_plan": "host",
    "start_replay": "verifier",
    "start_checking_test": "verifier",
    "request_clarification": "host",
    "complete_no_mismatch": "verifier",
    "complete_inconclusive": "verifier",
    "complete_observed_mismatch": "verifier",
    "complete_witnessed": "verifier",
    "cancel_investigation": "human",
    "fail_investigation": "host",
    "stage_export": "export",
    "approve_export": "human",
    "complete_export": "export",
    "deny_export": "human",
    "cancel_export": "human",
    "fail_export": "export",
}


def resolve_event_actor(event: StateEvent) -> EventActor:
    """Return explicit event actor or deterministic default actor for the event kind."""
    if isinstance(event, ConfirmIntentEvent):
        return event.actor or event.confirmed_by
    if event.actor is not None:
        return event.actor
    return _DEFAULT_EVENT_ACTORS[event.kind]


@runtime_checkable
class SupportsRunTransition(Protocol):
    """Protocol implemented by serialized stateful run controllers."""

    def apply_transition(self, expected_revision: int, event: StateEvent) -> RunState: ...


def _conflict(
    message: str,
    *,
    stage: Literal[
        "intake",
        "intent",
        "explore",
        "validate",
        "replay",
        "export",
        "publish",
        "evidence",
    ] = "evidence",
) -> StateConflictError:
    return StateConflictError(message, stage=stage, code="state-conflict")


def _validate_verification_payload(
    verification: VerificationResult | None,
    *,
    run: RunState,
    expected_verdict: Literal["WITNESSED", "OBSERVED_MISMATCH"],
    artifact_hash: str,
) -> None:
    if verification is None:
        raise _conflict("Final verdict requires VerificationResult", stage="export")
    try:
        verification = VerificationResult.model_validate(verification.model_dump(mode="python"))
    except ValidationError as exc:
        raise _conflict("Invalid final verification evidence", stage="export") from exc
    if verification.run_id != run.run_id:
        raise _conflict("VerificationResult run_id does not match run", stage="export")
    if verification.intent_hash != run.intent_hash or verification.plan_hash != run.plan_hash:
        raise _conflict("VerificationResult intent/plan hash mismatch", stage="export")
    if verification.verdict != expected_verdict:
        raise _conflict(
            f"VerificationResult verdict {verification.verdict} != {expected_verdict}",
            stage="export",
        )
    if verification.reference_requested != run.reference_requested:
        raise _conflict("VerificationResult reference_requested mismatch", stage="export")
    if not verification.checks or any(c.file_hash != artifact_hash for c in verification.checks):
        raise _conflict(
            "VerificationResult check hashes do not match artifact_hash", stage="export"
        )


def _apply_investigation_event(run: RunState, event: StateEvent) -> RunState:
    cur = run.investigation_state
    if cur in TERMINAL_INVESTIGATION_STATES:
        raise _conflict(f"Cannot transition investigation out of terminal state {cur}")

    next_rev = run.revision + 1

    if isinstance(event, BeginIntentEvent):
        if "INTENT_PENDING" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> INTENT_PENDING", stage="intent")
        return run.model_copy(
            update={"revision": next_rev, "investigation_state": "INTENT_PENDING"}
        )

    if isinstance(event, ConfirmIntentEvent):
        if "INTENT_CONFIRMED" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> INTENT_CONFIRMED", stage="intent")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "INTENT_CONFIRMED",
                "intent_hash": event.intent_hash,
                "consent_digest": event.consent_digest,
            }
        )

    if isinstance(event, StartExploringEvent):
        if "EXPLORING" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> EXPLORING", stage="explore")
        return run.model_copy(update={"revision": next_rev, "investigation_state": "EXPLORING"})

    if isinstance(event, RetryExploringEvent):
        if cur != "EXPLORING":
            raise _conflict(f"Cannot retry exploration from state {cur}", stage="explore")
        if run.exploring_correction_used:
            raise _conflict(
                "Only one schema/path correction retry is permitted within EXPLORING",
                stage="explore",
            )
        return run.model_copy(
            update={
                "revision": next_rev,
                "exploring_correction_used": True,
                "last_reason": event.reason,
            }
        )

    if isinstance(event, ValidatePlanEvent):
        if "PLAN_VALIDATED" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> PLAN_VALIDATED", stage="validate")
        if cur == "CREATED":
            if run.mode != "replay" or run.parent_run is None:
                raise _conflict(
                    "Direct CREATED -> PLAN_VALIDATED requires linked mode='replay' run",
                    stage="validate",
                )
            if run.intent_hash is not None and run.intent_hash != event.intent_hash:
                raise _conflict("Cannot mutate committed intent_hash", stage="validate")
        else:
            if run.intent_hash != event.intent_hash or event.consent_digest is not None:
                raise _conflict("Plan intent_hash must match confirmed intent", stage="validate")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "PLAN_VALIDATED",
                "intent_hash": event.intent_hash,
                "plan_hash": event.plan_hash,
                "consent_digest": event.consent_digest or run.consent_digest,
            }
        )

    if isinstance(event, StartReplayEvent):
        if "REPLAYING" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> REPLAYING", stage="replay")
        return run.model_copy(update={"revision": next_rev, "investigation_state": "REPLAYING"})

    if isinstance(event, StartCheckingTestEvent):
        if "CHECKING_TEST" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> CHECKING_TEST", stage="export")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "CHECKING_TEST",
                "pending_artifact_hash": event.artifact_hash,
            }
        )

    if isinstance(event, RequestClarificationEvent):
        if "NEEDS_CLARIFICATION" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> NEEDS_CLARIFICATION")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "NEEDS_CLARIFICATION",
                "verdict": "NEEDS_CLARIFICATION",
                "last_reason": event.reason,
            }
        )

    if isinstance(event, CompleteNoMismatchEvent):
        if "NO_MISMATCH" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> NO_MISMATCH", stage="replay")
        if run.reference_requested and event.reason != "both-pass":
            raise _conflict(
                "NO_MISMATCH with reference_requested=True requires reason='both-pass'",
                stage="replay",
            )
        if not run.reference_requested and event.reason != "candidate-pass":
            raise _conflict(
                "NO_MISMATCH with reference_requested=False requires reason='candidate-pass'",
                stage="replay",
            )
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "NO_MISMATCH",
                "verdict": "NO_MISMATCH",
                "last_reason": event.reason,
            }
        )

    if isinstance(event, CompleteInconclusiveEvent):
        if "INCONCLUSIVE" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> INCONCLUSIVE")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "INCONCLUSIVE",
                "verdict": "INCONCLUSIVE",
                "pending_artifact_hash": None,
                "last_reason": event.reason,
                "last_failure": event.failure,
            }
        )

    if isinstance(event, CompleteObservedMismatchEvent):
        if "OBSERVED_MISMATCH" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> OBSERVED_MISMATCH", stage="export")
        if run.reference_requested:
            raise _conflict(
                "Cannot classify OBSERVED_MISMATCH when reference_requested=True",
                stage="export",
            )
        if run.pending_artifact_hash != event.artifact_hash:
            raise _conflict(
                "artifact_hash does not match pending CHECKING_TEST artifact",
                stage="export",
            )
        _validate_verification_payload(
            event.verification,
            run=run,
            expected_verdict="OBSERVED_MISMATCH",
            artifact_hash=event.artifact_hash,
        )
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "OBSERVED_MISMATCH",
                "verdict": "OBSERVED_MISMATCH",
                "pending_artifact_hash": None,
                "eligible_artifact_hash": event.artifact_hash,
                "last_reason": event.reason,
            }
        )

    if isinstance(event, CompleteWitnessedEvent):
        if "WITNESSED" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> WITNESSED", stage="export")
        if not run.reference_requested:
            raise _conflict(
                "Cannot classify WITNESSED when reference_requested=False",
                stage="export",
            )
        if run.pending_artifact_hash != event.artifact_hash:
            raise _conflict(
                "artifact_hash does not match pending CHECKING_TEST artifact",
                stage="export",
            )
        _validate_verification_payload(
            event.verification,
            run=run,
            expected_verdict="WITNESSED",
            artifact_hash=event.artifact_hash,
        )
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "WITNESSED",
                "verdict": "WITNESSED",
                "pending_artifact_hash": None,
                "eligible_artifact_hash": event.artifact_hash,
                "last_reason": event.reason,
            }
        )

    if isinstance(event, CancelInvestigationEvent):
        if "CANCELLED" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> CANCELLED")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "CANCELLED",
                "pending_artifact_hash": None,
                "last_reason": event.reason,
                "last_failure": event.failure,
            }
        )

    if isinstance(event, FailInvestigationEvent):
        if "FAILED" not in ALLOWED_INVESTIGATION_TRANSITIONS[cur]:
            raise _conflict(f"Invalid transition {cur} -> FAILED")
        return run.model_copy(
            update={
                "revision": next_rev,
                "investigation_state": "FAILED",
                "pending_artifact_hash": None,
                "last_reason": event.reason,
                "last_failure": event.failure,
            }
        )

    raise _conflict(f"Unsupported investigation event: {event.kind}")


def _apply_export_event(run: RunState, event: StateEvent) -> RunState:
    cur_export = run.export_state
    next_rev = run.revision + 1

    if (
        run.investigation_state not in EXPORT_ELIGIBLE_VERDICTS
        or run.eligible_artifact_hash is None
    ):
        raise _conflict(
            f"Export transitions require eligible finalized verdict, got {run.investigation_state}",
            stage="publish",
        )

    if isinstance(event, StageExportEvent):
        if "PENDING" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> PENDING", stage="publish")
        if event.artifact_hash != run.eligible_artifact_hash:
            raise _conflict(
                "Staged artifact_hash does not match run eligible_artifact_hash",
                stage="publish",
            )
        if event.transaction in run.used_export_transactions:
            raise _conflict("Export transaction UUID has already been consumed", stage="publish")
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "PENDING",
                "active_export_transaction": event.transaction,
                "active_approval": None,
            }
        )

    if isinstance(event, ApproveExportEvent):
        if "APPROVED" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> APPROVED", stage="publish")
        approval = event.approval
        if approval.transaction != run.active_export_transaction:
            raise _conflict(
                "Approval transaction does not match active export transaction",
                stage="publish",
            )
        if approval.transaction in run.used_export_transactions:
            raise _conflict("Approval transaction has already been consumed", stage="publish")
        try:
            validate_approval_binding(
                approval,
                run_id=run.run_id,
                artifact_hash=run.eligible_artifact_hash,
                basename=approval.basename,
                destination_id=approval.destination_id,
                now=parse_utc_timestamp(event.now),
            )
        except FocusWitnessError as exc:
            raise _conflict(exc.failure.summary or str(exc), stage="publish") from exc
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "APPROVED",
                "active_approval": approval,
            }
        )

    if isinstance(event, CompleteExportEvent):
        if "EXPORTED" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> EXPORTED", stage="publish")
        res = event.export_result
        if (
            run.active_approval is None
            or run.active_export_transaction is None
            or res.transaction != run.active_export_transaction
            or res.decision != "approved"
            or res.status not in ("written", "identical")
        ):
            raise _conflict(
                "ExportResult does not match active approval binding",
                stage="publish",
            )
        try:
            validate_approval_binding(
                run.active_approval,
                run_id=res.run_id,
                artifact_hash=res.artifact_hash,
                basename=res.basename,
                destination_id=res.destination_id,
                now=parse_utc_timestamp(event.now),
            )
        except FocusWitnessError as exc:
            raise _conflict(exc.failure.summary or str(exc), stage="publish") from exc
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "EXPORTED",
                "active_export_transaction": None,
                "active_approval": None,
                "used_export_transactions": (*run.used_export_transactions, res.transaction),
                "export_result": res,
                "last_reason": res.reason,
            }
        )

    if isinstance(event, DenyExportEvent):
        if "DENIED" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> DENIED", stage="publish")
        if event.transaction != run.active_export_transaction:
            raise _conflict(
                "DenyExportEvent transaction does not match active transaction",
                stage="publish",
            )
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "DENIED",
                "active_export_transaction": None,
                "active_approval": None,
                "used_export_transactions": (*run.used_export_transactions, event.transaction),
                "last_reason": event.reason,
            }
        )

    if isinstance(event, CancelExportEvent):
        if "CANCELLED" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> CANCELLED", stage="publish")
        if event.transaction != run.active_export_transaction:
            raise _conflict(
                "CancelExportEvent transaction does not match active transaction",
                stage="publish",
            )
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "CANCELLED",
                "active_export_transaction": None,
                "active_approval": None,
                "used_export_transactions": (*run.used_export_transactions, event.transaction),
                "last_reason": event.reason,
            }
        )

    if isinstance(event, FailExportEvent):
        if "ERROR" not in ALLOWED_EXPORT_TRANSITIONS[cur_export]:
            raise _conflict(f"Invalid export transition {cur_export} -> ERROR", stage="publish")
        if event.transaction != run.active_export_transaction:
            raise _conflict(
                "FailExportEvent transaction does not match active transaction",
                stage="publish",
            )
        return run.model_copy(
            update={
                "revision": next_rev,
                "export_state": "ERROR",
                "active_export_transaction": None,
                "active_approval": None,
                "used_export_transactions": (*run.used_export_transactions, event.transaction),
                "last_reason": event.reason,
                "last_failure": event.failure,
            }
        )

    raise _conflict(f"Unsupported export event: {event.kind}", stage="publish")


_EXPORT_EVENT_KINDS = frozenset(
    {
        "stage_export",
        "approve_export",
        "complete_export",
        "deny_export",
        "cancel_export",
        "fail_export",
    }
)


def transition_state(run: RunState, expected_revision: int, event: StateEvent) -> RunState:
    """Purely validate and compute the next immutable RunState for one event."""
    if not isinstance(run, RunState):
        raise TypeError("run must be a RunState")
    if type(expected_revision) is not int or expected_revision < 0:
        raise _conflict("expected_revision must be a non-negative integer")
    if expected_revision != run.revision:
        raise _conflict(f"Revision mismatch: expected {expected_revision}, actual {run.revision}")

    actor = resolve_event_actor(event)
    if isinstance(event, ConfirmIntentEvent) and actor != event.confirmed_by:
        raise _conflict("Intent confirmation must be attributed to its confirming actor")
    if isinstance(event, ApproveExportEvent) and actor != "human":
        raise _conflict("Export approval requires the human actor", stage="publish")
    if isinstance(event, (CompleteWitnessedEvent, CompleteObservedMismatchEvent)) and actor != (
        "verifier"
    ):
        raise _conflict("Final verification requires the verifier actor", stage="export")

    if event.kind in _EXPORT_EVENT_KINDS:
        next_state = _apply_export_event(run, event)
        assert next_state.investigation_state == run.investigation_state
        assert next_state.verdict == run.verdict
        return next_state

    next_state = _apply_investigation_event(run, event)
    assert next_state.export_state == run.export_state
    return next_state


def transition(
    run: RunState | SupportsRunTransition,
    expected_revision: int,
    event: StateEvent,
) -> RunState:
    """Execute a guarded transition on a RunState or serialized RunController."""
    if isinstance(run, RunState):
        return transition_state(run, expected_revision, event)
    if isinstance(run, SupportsRunTransition):
        return run.apply_transition(expected_revision, event)
    raise TypeError("run must be a RunState or serialized RunController")


# ---------------------------------------------------------------------------
# Central Error -> State & Exit Code Mapping
# ---------------------------------------------------------------------------


class ErrorDisposition(CanonicalModel):
    """Deterministic mapping of a FocusWitness error/failure to state axis and exit code."""

    axis: Literal["investigation", "export", "none"]
    target_state: InvestigationState | ExportState | None = None
    failure: Failure
    cli_exit_code: int


def failure_from_exception(exc: BaseException) -> Failure:
    """Convert any FocusWitness or operational exception into a sanitized Failure record."""
    if isinstance(exc, FocusWitnessError):
        return exc.failure
    if isinstance(exc, KeyboardInterrupt):
        return Failure(
            owner="intake",
            stage="intake",
            code="user-cancelled",
            retryable=False,
            summary="Interrupted by user",
        )
    return Failure(
        owner="io",
        stage="evidence",
        code="application-error",
        retryable=False,
        summary=sanitize_summary(type(exc).__name__) or "internal-error",
    )


def map_error_to_disposition(
    error: FocusWitnessError | Failure | BaseException,
    *,
    investigation_state: InvestigationState = "CREATED",
    export_state: ExportState = "UNAVAILABLE",
) -> ErrorDisposition:
    """Map an error or Failure to target investigation/export state and CLI exit code."""
    failure = error if isinstance(error, Failure) else failure_from_exception(error)

    if isinstance(error, StateConflictError) or failure.code == "state-conflict":
        return ErrorDisposition(
            axis="none",
            target_state=None,
            failure=failure,
            cli_exit_code=7,
        )

    is_checking_export_disagreement = (
        investigation_state == "CHECKING_TEST" and failure.code == "export-disagreement"
    )
    is_export_context = not is_checking_export_disagreement and (
        failure.stage in ("export", "publish")
        or (
            isinstance(error, ExportError)
            and (
                investigation_state in EXPORT_ELIGIBLE_VERDICTS
                or export_state in ("PENDING", "APPROVED")
            )
        )
    )

    if is_export_context:
        exit_code = (
            130
            if failure.code == "user-cancelled"
            else (7 if failure.code == "integrity-error" else 6)
        )
        if export_state in ("PENDING", "APPROVED"):
            if failure.code == "user-denied" and export_state == "PENDING":
                target: ExportState = "DENIED"
            elif failure.code in ("user-cancelled", "user-denied"):
                target = "CANCELLED"
            else:
                target = "ERROR"
            return ErrorDisposition(
                axis="export",
                target_state=target,
                failure=failure,
                cli_exit_code=exit_code,
            )
        return ErrorDisposition(
            axis="none",
            target_state=None,
            failure=failure,
            cli_exit_code=exit_code,
        )

    if investigation_state in TERMINAL_INVESTIGATION_STATES:
        return ErrorDisposition(
            axis="none",
            target_state=None,
            failure=failure,
            cli_exit_code=_exit_code_for_failure(failure),
        )

    if failure.code == "user-cancelled":
        return ErrorDisposition(
            axis="investigation",
            target_state="CANCELLED",
            failure=failure,
            cli_exit_code=130,
        )

    if failure.stage in ("intake", "intent") and failure.code == "user-denied":
        return ErrorDisposition(
            axis="investigation",
            target_state="CANCELLED",
            failure=failure,
            cli_exit_code=6,
        )

    if (
        failure.code in ("integrity-error", "secret-detected")
        or failure.owner == "io"
        or failure.stage == "evidence"
    ):
        exit_code = 2 if (failure.stage == "intake" and failure.code == "secret-detected") else 7
        return ErrorDisposition(
            axis="investigation",
            target_state="FAILED",
            failure=failure,
            cli_exit_code=exit_code,
        )

    if investigation_state == "INTENT_PENDING" and failure.code == "ambiguous-subject":
        return ErrorDisposition(
            axis="investigation",
            target_state="NEEDS_CLARIFICATION",
            failure=failure,
            cli_exit_code=3,
        )

    if investigation_state in ("CREATED", "INTENT_PENDING", "INTENT_CONFIRMED", "PLAN_VALIDATED"):
        return ErrorDisposition(
            axis="investigation",
            target_state="FAILED",
            failure=failure,
            cli_exit_code=_exit_code_for_failure(failure, pre_run=True),
        )

    if investigation_state in ("EXPLORING", "REPLAYING") and failure.code == "ambiguous-subject":
        return ErrorDisposition(
            axis="investigation",
            target_state="NEEDS_CLARIFICATION",
            failure=failure,
            cli_exit_code=3,
        )

    return ErrorDisposition(
        axis="investigation",
        target_state="INCONCLUSIVE",
        failure=failure,
        cli_exit_code=4,
    )


def _exit_code_for_failure(failure: Failure, *, pre_run: bool = False) -> int:
    if failure.code == "user-cancelled":
        return 130
    if failure.code == "user-denied" and failure.stage in ("intent", "export", "publish"):
        return 6
    if failure.code == "ambiguous-subject":
        return 3
    if (
        pre_run
        and failure.owner in ("intake", "policy")
        and failure.code in ("invalid-input", "scope-denied", "secret-detected")
    ):
        return 2
    if failure.stage == "intake" and failure.code in (
        "invalid-input",
        "scope-denied",
        "secret-detected",
    ):
        return 2
    if failure.code == "integrity-error" or failure.owner == "io":
        return 7
    if pre_run:
        return 7
    return 4


def disposition_to_event(
    disposition: ErrorDisposition,
    *,
    active_transaction: str | None = None,
) -> StateEvent | None:
    """Convert an ErrorDisposition into a concrete StateEvent when a transition applies."""
    if disposition.axis == "none" or disposition.target_state is None:
        return None
    failure = disposition.failure
    if disposition.axis == "investigation":
        if disposition.target_state == "CANCELLED":
            return CancelInvestigationEvent(reason=failure.code, failure=failure)
        if disposition.target_state == "FAILED":
            return FailInvestigationEvent(reason=failure.code, failure=failure)
        if disposition.target_state == "NEEDS_CLARIFICATION":
            return RequestClarificationEvent(reason=failure.code)
        if disposition.target_state == "INCONCLUSIVE":
            return CompleteInconclusiveEvent(reason=failure.code, failure=failure)
        return None

    if active_transaction is None:
        return None
    if disposition.target_state == "DENIED":
        return DenyExportEvent(transaction=active_transaction, reason=failure.code)
    if disposition.target_state == "CANCELLED":
        return CancelExportEvent(transaction=active_transaction, reason=failure.code)
    if disposition.target_state == "ERROR":
        return FailExportEvent(
            transaction=active_transaction,
            reason=failure.code,
            failure=failure,
        )
    return None


def resolve_cli_exit_code(state: RunState, *, failure: Failure | None = None) -> int:
    """Return the documented CLI exit code for a RunState."""
    eff_failure = failure if failure is not None else state.last_failure
    inv = state.investigation_state

    if inv == "WITNESSED":
        if state.export_state == "CANCELLED":
            return 130
        if state.export_state in ("DENIED", "ERROR"):
            return 6
        return 0
    if inv == "OBSERVED_MISMATCH":
        if state.export_state == "CANCELLED":
            return 130
        if state.export_state in ("DENIED", "ERROR"):
            return 6
        return 5
    if inv == "NO_MISMATCH":
        return 0
    if inv == "NEEDS_CLARIFICATION":
        return 3
    if inv == "INCONCLUSIVE":
        return 4
    if inv == "CANCELLED":
        if eff_failure is not None and eff_failure.code == "user-denied":
            return 6
        return 130
    if inv == "FAILED":
        if (
            eff_failure is not None
            and eff_failure.owner in ("intake", "policy")
            and eff_failure.stage == "intake"
            and eff_failure.code in ("invalid-input", "scope-denied", "secret-detected")
        ):
            return 2
        return 7
    if eff_failure is not None:
        return _exit_code_for_failure(eff_failure, pre_run=(inv in ("CREATED", "INTENT_PENDING")))
    return 7


def utc_now_rfc3339() -> str:
    """Return current UTC timestamp formatted as strict RFC 3339."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
