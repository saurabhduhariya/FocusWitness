"""Structured errors, failure records, and safe summary sanitization."""

from __future__ import annotations

import html
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, StrictBool, field_validator

SCHEMA_VERSION: Literal[1] = 1


def _require_exact_int_1(value: Any) -> int:
    if type(value) is not int or value != 1:
        raise ValueError("schema_version must be exact integer 1")
    return value


StrictSchemaVersion = Annotated[Literal[1], BeforeValidator(_require_exact_int_1)]

FailureOwner = Literal["intake", "sdk", "policy", "browser", "verifier", "export", "io"]

FailureStage = Literal[
    "intake",
    "intent",
    "explore",
    "validate",
    "initial",
    "navigate",
    "activate",
    "open",
    "dismiss",
    "closed",
    "final",
    "replay",
    "export",
    "publish",
    "evidence",
    "benchmark",
]

FailureCode = Literal[
    "scope-denied",
    "ambiguous-subject",
    "target-missing",
    "cycle",
    "action-limit",
    "dialog-not-open",
    "subject-unverified",
    "dialog-not-closed",
    "wrong-focus",
    "different-mismatch",
    "reference-invalid",
    "page-error",
    "identity-unstable",
    "budget-exhausted",
    "provider-unavailable",
    "invalid-output",
    "export-disagreement",
    "integrity-error",
    "stale-ref",
    "off-target-activation",
    "focus-indicator-missing",
    "focus-not-inside-dialog",
    "multiple-dialogs",
    "application-error",
    "preexisting-dialog",
    "blocked-request",
    "unexpected-popup",
    "unexpected-download",
    "page-crash",
    "document-not-ready",
    "unsupported-target",
    "control-mismatch",
    "shared-mismatch",
    "candidate-pass",
    "both-pass",
    "reference-absent",
    "candidate-only-failure",
    "user-denied",
    "user-cancelled",
    "expired-approval",
    "invalid-input",
    "secret-detected",
    "state-conflict",
    "timeout",
    "path-conflict",
]

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")
_SPACE_CONTROL_RE = re.compile(r"[\t\n\r]+")
_OTHER_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

_TOKEN_SECRET_RE = re.compile(r"(?<![A-Za-z0-9])(?:gsk_|sk-)[A-Za-z0-9_-]{10,}")
_BEARER_SECRET_RE = re.compile(r"Bearer\s+[A-Za-z0-9._-]{10,}", re.IGNORECASE)
_ENV_SECRET_RE = re.compile(r"(?:GROQ_API_KEY|OPENAI_API_KEY)\s*=\s*\S+", re.IGNORECASE)
_USERINFO_URL_RE = re.compile(r"https?://[^/\s:@]+:[^@\s]+@", re.IGNORECASE)


def _redact_secrets(text: str) -> str:
    text = _TOKEN_SECRET_RE.sub("[REDACTED]", text)
    text = _BEARER_SECRET_RE.sub("Bearer [REDACTED]", text)
    text = _ENV_SECRET_RE.sub("[REDACTED]", text)
    text = _USERINFO_URL_RE.sub("http://[REDACTED]@", text)
    return text


def _has_secret_pattern(text: str) -> bool:
    return bool(
        _TOKEN_SECRET_RE.search(text)
        or _BEARER_SECRET_RE.search(text)
        or _ENV_SECRET_RE.search(text)
        or _USERINFO_URL_RE.search(text)
    )


def sanitize_summary(text: str, *, max_len: int = 200) -> str:
    """Strip control characters, redact secrets, escape markup, and bound length."""
    if not isinstance(text, str):
        raise TypeError("summary text must be a str")
    if max_len < 0:
        raise ValueError("max_len must be >= 0")

    redacted = _redact_secrets(text)
    cleaned = _SURROGATE_RE.sub("", redacted)
    cleaned = _SPACE_CONTROL_RE.sub(" ", cleaned)
    cleaned = _OTHER_CONTROL_RE.sub("", cleaned).strip()
    escaped = html.escape(cleaned, quote=True)
    if len(escaped) > max_len:
        return escaped[:max_len]
    return escaped


class Failure(BaseModel):
    """Structured operational or stage fault record."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        validate_default=True,
    )

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    owner: FailureOwner
    stage: FailureStage
    code: FailureCode
    retryable: StrictBool
    summary: str | None = None

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if len(value) > 200:
            raise ValueError("Failure summary must be <= 200 characters")
        if "<" in value or ">" in value:
            raise ValueError("Failure summary must not contain raw '<' or '>'")
        if _CONTROL_CHARS_RE.search(value):
            raise ValueError("Failure summary must not contain control characters")
        if _SURROGATE_RE.search(value):
            raise ValueError("Failure summary must not contain unpaired surrogates")
        if _has_secret_pattern(value):
            raise ValueError("Failure summary must not contain secret tokens")
        return value


class FocusWitnessError(Exception):
    """Base exception carrying an immutable Failure record."""

    default_owner: FailureOwner = "io"
    default_stage: FailureStage = "intake"
    default_code: FailureCode = "invalid-input"
    default_retryable: bool = False

    def __init__(
        self,
        failure_or_summary: Failure | str | None = None,
        *,
        owner: FailureOwner | None = None,
        stage: FailureStage | None = None,
        code: FailureCode | None = None,
        retryable: bool | None = None,
        summary: str | None = None,
    ) -> None:
        if isinstance(failure_or_summary, Failure):
            if any(arg is not None for arg in (owner, stage, code, retryable, summary)):
                raise ValueError("Cannot pass Failure overrides when providing a Failure object")
            failure = failure_or_summary
        else:
            raw_summary = summary if summary is not None else failure_or_summary
            safe_summary: str | None = None
            if raw_summary is not None:
                safe = sanitize_summary(raw_summary)
                safe_summary = safe if safe else None
            failure = Failure(
                owner=self.default_owner if owner is None else owner,
                stage=self.default_stage if stage is None else stage,
                code=self.default_code if code is None else code,
                retryable=self.default_retryable if retryable is None else retryable,
                summary=safe_summary,
            )

        self.failure: Failure = failure
        if failure.summary:
            msg = f"{failure.code} at {failure.stage}: {failure.summary}"
        else:
            msg = f"{failure.code} at {failure.stage}"
        super().__init__(msg)


class IntakeError(FocusWitnessError):
    """Invalid or unreadable intake specification or asset."""

    default_owner: FailureOwner = "intake"
    default_stage: FailureStage = "intake"
    default_code: FailureCode = "invalid-input"


class ContractValidationError(FocusWitnessError):
    """Schema, JSON boundary, or cross-record contract validation error."""

    default_owner: FailureOwner = "intake"
    default_stage: FailureStage = "validate"
    default_code: FailureCode = "invalid-input"


class PolicyViolationError(FocusWitnessError):
    """Violation of host runtime caps, path/URL scope, or security policy."""

    default_owner: FailureOwner = "policy"
    default_stage: FailureStage = "intake"
    default_code: FailureCode = "scope-denied"


class SecretDetectedError(PolicyViolationError):
    """Credential or secret material detected in untrusted input or config."""

    default_owner: FailureOwner = "policy"
    default_stage: FailureStage = "intake"
    default_code: FailureCode = "secret-detected"


class IntegrityError(FocusWitnessError):
    """Hash, manifest, or durable artifact integrity check failure."""

    default_owner: FailureOwner = "io"
    default_stage: FailureStage = "evidence"
    default_code: FailureCode = "integrity-error"


class StateConflictError(FocusWitnessError):
    """Invalid state transition, revision mismatch, or stale approval."""

    default_owner: FailureOwner = "io"
    default_stage: FailureStage = "evidence"
    default_code: FailureCode = "state-conflict"


StateConflict = StateConflictError


class SdkBoundaryError(FocusWitnessError):
    """Error raised across the OpenMinion SDK boundary."""

    default_owner: FailureOwner = "sdk"
    default_stage: FailureStage = "explore"
    default_code: FailureCode = "provider-unavailable"


class BrowserBoundaryError(FocusWitnessError):
    """Error raised across the isolated browser boundary."""

    default_owner: FailureOwner = "browser"
    default_stage: FailureStage = "initial"
    default_code: FailureCode = "page-error"


class VerifierError(FocusWitnessError):
    """Error in deterministic replay or verification classification."""

    default_owner: FailureOwner = "verifier"
    default_stage: FailureStage = "replay"
    default_code: FailureCode = "invalid-input"


class ExportError(FocusWitnessError):
    """Error during generated test rendering, checking, or publication."""

    default_owner: FailureOwner = "export"
    default_stage: FailureStage = "export"
    default_code: FailureCode = "export-disagreement"
