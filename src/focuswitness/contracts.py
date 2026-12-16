"""Versioned wire contracts, strict parsing, canonical serialization, and validators."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Collection, Sequence
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any, Literal, TypeVar
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Field,
    StrictBool,
    StrictInt,
    Tag,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from focuswitness.errors import (
    SCHEMA_VERSION,
    ContractValidationError,
    PolicyViolationError,
    StrictSchemaVersion,
)

TModel = TypeVar("TModel", bound=BaseModel)


def _require_exact_true(value: Any) -> bool:
    if type(value) is not bool or value is not True:
        raise ValueError("value must be exact boolean True")
    return value


def _require_exact_false(value: Any) -> bool:
    if type(value) is not bool or value is not False:
        raise ValueError("value must be exact boolean False")
    return value


StrictLiteralTrue = Annotated[Literal[True], BeforeValidator(_require_exact_true)]
StrictLiteralFalse = Annotated[Literal[False], BeforeValidator(_require_exact_false)]


class CanonicalModel(BaseModel):
    """Base contract model with strict typing, immutability, and no extra fields."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        validate_default=True,
    )


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude_none=False)
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(item) for item in value]
    return value


def canonical_json_str(value: BaseModel | Any) -> str:
    """Serialize a model or JSON-compatible value to canonical compact UTF-8 JSON."""
    payload = _to_jsonable(value)
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def canonical_json_bytes(value: BaseModel | Any) -> bytes:
    """Serialize a model or JSON-compatible value to canonical UTF-8 bytes."""
    try:
        return canonical_json_str(value).encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ContractValidationError(
            "Output contains invalid UTF-8 or unpaired surrogates",
            stage="validate",
            code="invalid-input",
        ) from exc


def sha256_bytes(data: bytes) -> str:
    """Return lowercase 64-character SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_canonical(value: BaseModel | Any) -> str:
    """Return lowercase 64-character SHA-256 hex digest of canonical JSON bytes."""
    return sha256_bytes(canonical_json_bytes(value))


def _reject_nan_constant(constant: str) -> Any:
    raise ContractValidationError(
        f"Non-standard JSON constant not permitted: {constant}",
        stage="validate",
        code="invalid-input",
    )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, val in pairs:
        if "\x00" in key:
            raise ContractValidationError(
                "NUL byte not permitted in JSON object keys",
                stage="validate",
                code="invalid-input",
            )
        if _SURROGATE_RE.search(key):
            raise ContractValidationError(
                "Unpaired surrogate codepoint not permitted in JSON object keys",
                stage="validate",
                code="invalid-input",
            )
        if key in obj:
            raise ContractValidationError(
                f"Duplicate JSON object key: {key}",
                stage="validate",
                code="invalid-input",
            )
        obj[key] = val
    return obj


def _check_json_depth_and_nul(value: Any, depth: int, max_depth: int) -> None:
    if isinstance(value, (dict, list)):
        next_depth = depth + 1
        if next_depth > max_depth:
            raise ContractValidationError(
                f"JSON nesting depth exceeds maximum of {max_depth}",
                stage="validate",
                code="invalid-input",
            )
        if isinstance(value, dict):
            for item in value.values():
                _check_json_depth_and_nul(item, next_depth, max_depth)
        else:
            for item in value:
                _check_json_depth_and_nul(item, next_depth, max_depth)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ContractValidationError(
            "Non-finite JSON number",
            stage="validate",
            code="invalid-input",
        )
    elif isinstance(value, str):
        if "\x00" in value:
            raise ContractValidationError(
                "NUL byte not permitted in JSON strings",
                stage="validate",
                code="invalid-input",
            )
        if _SURROGATE_RE.search(value):
            raise ContractValidationError(
                "Unpaired surrogate codepoint not permitted in JSON strings",
                stage="validate",
                code="invalid-input",
            )


def _lists_to_tuples(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_lists_to_tuples(item) for item in value)
    if isinstance(value, dict):
        return {k: _lists_to_tuples(v) for k, v in value.items()}
    return value


def parse_strict_json(
    raw: bytes | str,
    *,
    max_bytes: int = 65_536,
    max_depth: int = 12,
) -> Any:
    """Strictly parse UTF-8 JSON enforcing byte size, depth, NUL, NaN, and unique-key guards."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be > 0")
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")

    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise ContractValidationError(
                f"JSON payload exceeds {max_bytes} bytes",
                stage="validate",
                code="invalid-input",
            )
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ContractValidationError(
                "Invalid UTF-8 in JSON payload",
                stage="validate",
                code="invalid-input",
            ) from exc
    elif isinstance(raw, str):
        try:
            encoded_len = len(raw.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise ContractValidationError(
                "Input contains invalid UTF-8 or unpaired surrogates",
                stage="validate",
                code="invalid-input",
            ) from exc
        if encoded_len > max_bytes:
            raise ContractValidationError(
                f"JSON payload exceeds {max_bytes} bytes",
                stage="validate",
                code="invalid-input",
            )
        text = raw
    else:
        raise ContractValidationError(
            "JSON input must be bytes or str",
            stage="validate",
            code="invalid-input",
        )

    try:
        parsed = json.loads(
            text,
            parse_constant=_reject_nan_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except ContractValidationError:
        raise
    except json.JSONDecodeError as exc:
        raise ContractValidationError(
            f"Malformed JSON: {exc.msg}",
            stage="validate",
            code="invalid-input",
        ) from exc
    except (RecursionError, ValueError) as exc:
        raise ContractValidationError(
            "JSON exceeds parser limits",
            stage="validate",
            code="invalid-input",
        ) from exc

    _check_json_depth_and_nul(parsed, 0, max_depth)
    return parsed


def validate_model_json(
    model_cls: type[TModel] | Any,
    raw: bytes | str,
    *,
    max_bytes: int = 65_536,
    max_depth: int = 12,
) -> TModel:
    """Strictly parse JSON object and validate it into a strict Pydantic model."""
    return validate_model_object(
        model_cls, parse_strict_json(raw, max_bytes=max_bytes, max_depth=max_depth)
    )


def validate_model_object(model_cls: type[TModel] | Any, parsed: Any) -> TModel:
    """Validate an object already checked by the strict JSON parser."""
    if not isinstance(parsed, dict):
        raise ContractValidationError(
            "Top-level JSON value must be an object",
            stage="validate",
            code="invalid-input",
        )
    converted = _lists_to_tuples(parsed)
    try:
        if isinstance(model_cls, type) and issubclass(model_cls, BaseModel):
            return model_cls.model_validate(converted, strict=True)
        return TypeAdapter(model_cls).validate_python(converted, strict=True)
    except ValidationError as exc:
        raise ContractValidationError(
            f"Contract validation failed: {exc.errors(include_input=False)[0]['msg']}",
            stage="validate",
            code="invalid-input",
        ) from exc


# ---------------------------------------------------------------------------
# Scalar patterns, validators, and aliases
# ---------------------------------------------------------------------------

_SHA256_RE = re.compile(r"\A[0-9a-f]{64}\Z")
_UUID4_RE = re.compile(r"\A[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z")
_UTC_TS_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|\+00:00)\Z")
_SLUG_RE = re.compile(r"\A[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}[A-Za-z0-9])?\Z")
_IDENTIFIER_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_TOKEN_RE = re.compile(r"\A[A-Za-z0-9_-]{1,64}\Z")
_SAFE_PY_BASENAME_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9_-]{0,59}\.py\Z")
_SHORT_TEXT_CTRL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_REPORT_TEXT_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_ASCII_WS_RE = re.compile(r"[ \t\r\n\f\v]+")


def normalize_accessible_name(name: str) -> str:
    """Collapse internal ASCII whitespace runs to single spaces and strip outer whitespace."""
    if not isinstance(name, str):
        raise TypeError("accessible name must be a str")
    return _ASCII_WS_RE.sub(" ", name).strip(" \t\r\n\f\v")


def contains_delimited_subject(
    observed_name: str,
    subject: str,
    *,
    known_subjects: Collection[str] = (),
) -> bool:
    """Return True if subject appears as a unique delimited token in observed_name."""
    norm_observed = normalize_accessible_name(observed_name)
    norm_subject = normalize_accessible_name(subject)
    if not norm_subject:
        return False

    def _matches_delimited(text: str, token: str) -> bool:
        pattern = rf"(?<![A-Za-z0-9_]){re.escape(token)}(?![A-Za-z0-9_])"
        return re.search(pattern, text) is not None

    if not _matches_delimited(norm_observed, norm_subject):
        return False

    for item in known_subjects:
        norm_other = normalize_accessible_name(item)
        if not norm_other or norm_other == norm_subject:
            continue
        if _matches_delimited(norm_observed, norm_other):
            return False

    return True


def parse_utc_timestamp(value: str) -> datetime:
    """Parse and validate a strict UTC RFC 3339 timestamp string."""
    if not isinstance(value, str) or not _UTC_TS_RE.match(value):
        raise ValueError("Invalid UTC RFC 3339 timestamp format")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo != timezone.utc:
        raise ValueError("Timestamp must be in UTC")
    return dt


def _validate_sha256(value: str) -> str:
    if not _SHA256_RE.match(value):
        raise ValueError("Must be 64 lowercase hex characters")
    return value


def _validate_uuid4(value: str) -> str:
    if not _UUID4_RE.match(value):
        raise ValueError("Must be canonical lowercase UUID4")
    return value


def _validate_utc_ts(value: str) -> str:
    parse_utc_timestamp(value)
    return value


def _validate_slug(value: str) -> str:
    if not _SLUG_RE.match(value):
        raise ValueError("Must be 1..64 ASCII alphanumeric/hyphen slug without edge hyphens")
    return value


def _validate_identifier(value: str) -> str:
    if not _IDENTIFIER_RE.match(value):
        raise ValueError("Must be 1..64 identifier starting with ASCII alphanumeric")
    return value


def _validate_token(value: str) -> str:
    if not _TOKEN_RE.match(value):
        raise ValueError("Must be 1..64 opaque token [A-Za-z0-9_-]")
    return value


def _validate_short_text(value: str) -> str:
    if not (1 <= len(value) <= 96):
        raise ValueError("ShortText length must be 1..96")
    if value != value.strip():
        raise ValueError("ShortText must not have leading or trailing whitespace")
    if _SHORT_TEXT_CTRL_RE.search(value):
        raise ValueError("ShortText must not contain control characters")
    if _SURROGATE_RE.search(value):
        raise ValueError("ShortText must not contain unpaired surrogates")
    return value


def _validate_report_text(value: str) -> str:
    if not (1 <= len(value) <= 1600):
        raise ValueError("ReportText length must be 1..1600")
    if value.strip() == "":
        raise ValueError("ReportText must not be blank")
    if _REPORT_TEXT_CTRL_RE.search(value):
        raise ValueError("ReportText must not contain disallowed control characters")
    if _SURROGATE_RE.search(value):
        raise ValueError("ReportText must not contain unpaired surrogates")
    return value


def _validate_relative_asset_path(value: str) -> str:
    if not (1 <= len(value) <= 256):
        raise ValueError("RelativeAssetPath length must be 1..256")
    if _SHORT_TEXT_CTRL_RE.search(value):
        raise ValueError("RelativeAssetPath must not contain control characters")
    if _SURROGATE_RE.search(value):
        raise ValueError("RelativeAssetPath must not contain unpaired surrogates")
    if "\\" in value or "?" in value or "#" in value:
        raise ValueError("RelativeAssetPath must not contain backslashes, '?', or '#'")
    if value.startswith("/") or value.endswith("/"):
        raise ValueError("RelativeAssetPath must be relative without leading or trailing '/'")
    segments = value.split("/")
    for seg in segments:
        if not seg or seg in (".", "..") or seg.startswith("."):
            raise ValueError("RelativeAssetPath contains empty, traversal, or hidden segment")
    return value


def _validate_safe_py_basename(value: str) -> str:
    if not _SAFE_PY_BASENAME_RE.match(value):
        raise ValueError("SafePyBasename must be a safe single .py filename")
    return value


Sha256Hex = Annotated[str, AfterValidator(_validate_sha256)]
Uuid4Str = Annotated[str, AfterValidator(_validate_uuid4)]
UtcTimestamp = Annotated[str, AfterValidator(_validate_utc_ts)]
Slug = Annotated[str, AfterValidator(_validate_slug)]
IdentifierName = Annotated[str, AfterValidator(_validate_identifier)]
Token = Annotated[str, AfterValidator(_validate_token)]
ShortText = Annotated[str, AfterValidator(_validate_short_text)]
ReportText = Annotated[str, AfterValidator(_validate_report_text)]
RelativeAssetPath = Annotated[str, AfterValidator(_validate_relative_asset_path)]
SafePyBasename = Annotated[str, AfterValidator(_validate_safe_py_basename)]
NonNegInt = Annotated[StrictInt, Field(ge=0)]
PosInt = Annotated[StrictInt, Field(ge=1)]


# ---------------------------------------------------------------------------
# Enumerations / Literals
# ---------------------------------------------------------------------------

AnchorKind = Literal["group_name", "row_header", "dialog_name"]
TargetRole = Literal["button"]
ActivationMode = Literal["Enter", "Space", "either"]
ActivationKey = Literal["Enter", "Space"]
DismissalMode = Literal["escape", "button"]
DismissKey = Literal["Escape", "Enter", "Space"]
ReturnRule = Literal["invoker", "invoker_or_alternative"]
ObservationStage = Literal["initial", "open", "closed"]
SentinelKind = Literal["body", "other", "none"]
KeyboardOp = Literal["key", "tab_until"]
NavigationKey = Literal["Tab", "Shift+Tab"]
AllowedKey = Literal["Tab", "Shift+Tab", "Enter", "Space", "Escape"]
ProposalKind = Literal["plan", "clarify"]
SubjectProofKind = Literal["title_with_subject", "heading_exact_subject"]
TraceStage = Literal["initial", "navigate", "activate", "open", "dismiss", "closed", "final"]
ReplayStatus = Literal["PASS", "FOCUS_MISMATCH", "AMBIGUOUS", "REMOVED", "UNREACHED", "ERROR"]
TestCheckOutcome = Literal["pass", "focus-fail", "other-fail", "error"]
Verdict = Literal[
    "WITNESSED",
    "OBSERVED_MISMATCH",
    "NO_MISMATCH",
    "NEEDS_CLARIFICATION",
    "INCONCLUSIVE",
]
RunMode = Literal["live", "replay", "benchmark", "mock"]
ExportDecision = Literal["approved", "denied", "cancelled"]
ExportStatus = Literal["written", "identical", "skipped", "error"]
BenchmarkSplit = Literal["dev", "heldout"]
BenchmarkArm = Literal["A", "B", "C"]
ToolPhase = Literal["requested", "denied", "entered", "returned", "raised", "cancelled"]
ToolSource = Literal["sdk", "provider", "host"]
IntentActor = Literal["human", "fixture"]
IntentFieldName = Literal[
    "subject",
    "trigger_name",
    "activation",
    "dialog_name",
    "dismissal",
    "dismiss_name",
    "return_rule",
    "alternative",
    "reported_wrong",
]


# ---------------------------------------------------------------------------
# Semantic Targets, Intent, and Confirmation Contracts
# ---------------------------------------------------------------------------


class Anchor(CanonicalModel):
    """Semantic container anchor (group, rowheader, or dialog)."""

    kind: AnchorKind
    name: ShortText


class SemanticTarget(CanonicalModel):
    """Host-grounded accessible actionable target."""

    role: TargetRole
    name: ShortText
    anchor: Anchor | None = None


class SubjectBinding(CanonicalModel):
    """Browser-issued proof binding an open dialog to the confirmed subject."""

    kind: SubjectProofKind
    observed_name: ShortText
    subject: ShortText

    @model_validator(mode="after")
    def _validate_binding(self) -> SubjectBinding:
        if self.kind == "heading_exact_subject":
            if self.observed_name != self.subject:
                raise ValueError("heading_exact_subject requires observed_name == subject")
        elif self.kind == "title_with_subject":
            if not contains_delimited_subject(self.observed_name, self.subject):
                raise ValueError("title_with_subject requires delimited subject match")
        return self


class ExpectedBehavior(CanonicalModel):
    """Human-confirmed immutable expectation contract."""

    subject: Anchor
    trigger_name: ShortText
    activation: ActivationMode
    dialog_name: ShortText | None = None
    dismissal: DismissalMode
    dismiss_name: ShortText | None = None
    return_rule: ReturnRule
    alternative: SemanticTarget | None = None
    reported_wrong: SemanticTarget | None = None
    confirmed_at: UtcTimestamp

    @model_validator(mode="after")
    def _validate_expected(self) -> ExpectedBehavior:
        if self.dismissal == "escape" and self.dismiss_name is not None:
            raise ValueError("dismiss_name is only allowed when dismissal == 'button'")
        if self.return_rule == "invoker" and self.alternative is not None:
            raise ValueError("alternative must be None when return_rule == 'invoker'")
        if self.return_rule == "invoker_or_alternative" and self.alternative is None:
            raise ValueError("alternative is required when return_rule == 'invoker_or_alternative'")
        if self.reported_wrong is not None:
            invoker = SemanticTarget(role="button", name=self.trigger_name, anchor=self.subject)
            if self.reported_wrong == invoker:
                raise ValueError("reported_wrong must differ from the confirmed trigger target")
        return self


class IntentDraft(CanonicalModel):
    """Pre-confirmation draft of expected behavior."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    subject: Anchor | None = None
    trigger_name: ShortText | None = None
    activation: ActivationMode | None = None
    dialog_name: ShortText | None = None
    dismissal: DismissalMode | None = None
    dismiss_name: ShortText | None = None
    return_rule: ReturnRule | None = None
    alternative: SemanticTarget | None = None
    reported_wrong: SemanticTarget | None = None
    uncertain_fields: tuple[IntentFieldName, ...] = ()
    question: ShortText | None = None

    @model_validator(mode="after")
    def _validate_draft(self) -> IntentDraft:
        if len(set(self.uncertain_fields)) != len(self.uncertain_fields):
            raise ValueError("uncertain_fields must contain unique field names")
        if self.dismissal == "escape" and self.dismiss_name is not None:
            raise ValueError("dismiss_name must be None when dismissal == 'escape'")
        if self.return_rule == "invoker" and self.alternative is not None:
            raise ValueError("alternative must be None when return_rule == 'invoker'")
        return self


class ProviderDisclosure(CanonicalModel):
    """Consent record for disclosing case fields to an authorized model provider."""

    provider_id: IdentifierName
    model_id: ShortText
    disclosed_fields: Annotated[tuple[ShortText, ...], Field(min_length=1)]
    consented: StrictLiteralTrue


def compute_intent_hash(expected: ExpectedBehavior) -> Sha256Hex:
    """Compute canonical SHA-256 digest over ExpectedBehavior only."""
    return sha256_canonical(expected)


def compute_consent_digest(
    case_id: str,
    actor: IntentActor,
    approved_build_ids: tuple[str, ...],
    provider_disclosure: ProviderDisclosure,
    issued_at: str,
    intent_hash: str,
) -> Sha256Hex:
    """Compute canonical SHA-256 digest over the authorization envelope."""
    return sha256_canonical(
        {
            "case_id": case_id,
            "actor": actor,
            "approved_build_ids": approved_build_ids,
            "provider_disclosure": provider_disclosure.model_dump(mode="json", exclude_none=False),
            "issued_at": issued_at,
            "intent_hash": intent_hash,
        }
    )


class ConfirmedIntent(CanonicalModel):
    """Host-frozen confirmed intent with integrity and consent digests."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    case_id: Slug
    expected: ExpectedBehavior
    actor: IntentActor
    approved_build_ids: Annotated[tuple[Slug, ...], Field(min_length=1, max_length=2)]
    provider_disclosure: ProviderDisclosure
    issued_at: UtcTimestamp
    intent_hash: Sha256Hex
    consent_digest: Sha256Hex

    @model_validator(mode="after")
    def _validate_digests(self) -> ConfirmedIntent:
        if len(set(self.approved_build_ids)) != len(self.approved_build_ids):
            raise ValueError("approved_build_ids must be unique")
        expected_intent_hash = compute_intent_hash(self.expected)
        if self.intent_hash != expected_intent_hash:
            raise ValueError("intent_hash does not match canonical ExpectedBehavior digest")
        expected_consent = compute_consent_digest(
            self.case_id,
            self.actor,
            self.approved_build_ids,
            self.provider_disclosure,
            self.issued_at,
            self.intent_hash,
        )
        if self.consent_digest != expected_consent:
            raise ValueError("consent_digest does not match authorization envelope")
        return self

    @classmethod
    def from_expected(
        cls,
        *,
        case_id: str,
        expected: ExpectedBehavior,
        actor: IntentActor,
        approved_build_ids: tuple[str, ...],
        provider_disclosure: ProviderDisclosure,
        issued_at: str,
    ) -> ConfirmedIntent:
        """Construct a ConfirmedIntent with computed canonical digests."""
        intent_hash = compute_intent_hash(expected)
        consent_digest = compute_consent_digest(
            case_id,
            actor,
            approved_build_ids,
            provider_disclosure,
            issued_at,
            intent_hash,
        )
        return cls(
            case_id=case_id,
            expected=expected,
            actor=actor,
            approved_build_ids=approved_build_ids,
            provider_disclosure=provider_disclosure,
            issued_at=issued_at,
            intent_hash=intent_hash,
            consent_digest=consent_digest,
        )


# ---------------------------------------------------------------------------
# Intake, Build, and Case Contracts
# ---------------------------------------------------------------------------


class BuildRef(CanonicalModel):
    """Opaque host reference to a validated static build."""

    id: Slug
    tree_hash: Sha256Hex
    entry: RelativeAssetPath
    asset_count: Annotated[StrictInt, Field(ge=1, le=100)]


class IntakeBuildInput(CanonicalModel):
    """User on-disk intake build specification (either local root or registered loopback URL)."""

    root: str | None = None
    url: str | None = None
    entry: RelativeAssetPath = "index.html"

    @model_validator(mode="after")
    def _validate_build_input(self) -> IntakeBuildInput:
        if (self.root is None) == (self.url is None):
            raise ValueError("Exactly one of 'root' or 'url' must be provided")

        if self.root is not None:
            if not self.root or self.root.strip() == "":
                raise ValueError("root must be non-empty")
            if _SHORT_TEXT_CTRL_RE.search(self.root) or _SURROGATE_RE.search(self.root):
                raise ValueError("root must not contain control characters or unpaired surrogates")
            if "\\" in self.root:
                raise ValueError("root must use POSIX separators")
            if ".." in self.root.split("/"):
                raise ValueError("root must not contain '..' traversal segments")

        if self.url is not None:
            if not self.url or _SHORT_TEXT_CTRL_RE.search(self.url):
                raise ValueError("url must be non-empty and free of control characters")
            if "?" in self.url or "#" in self.url:
                raise ValueError("url must not contain query or fragment")
            parsed = urlsplit(self.url)
            if parsed.scheme != "http":
                raise ValueError("url scheme must be http")
            if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
                raise ValueError("url must not contain credentials or userinfo")
            if parsed.hostname not in {"127.0.0.1", "::1"}:
                raise ValueError("url hostname must be literal loopback 127.0.0.1 or [::1]")
            try:
                port = parsed.port
            except ValueError as exc:
                raise ValueError("url contains invalid port") from exc
            if port is None or not (1 <= port <= 65535):
                raise ValueError("url must specify an explicit valid numeric port")
        return self


class CaseIntake(CanonicalModel):
    """User on-disk intake JSON specification."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    case_id: Slug
    report: ReportText
    candidate: IntakeBuildInput
    reference: IntakeBuildInput | None = None
    draft: IntentDraft | None = None
    parent_run: Uuid4Str | None = None
    locale: Literal["en"] = "en"


class CaseSpec(CanonicalModel):
    """Host-resolved case specification with opaque BuildRefs."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    case_id: Slug
    report: ReportText
    candidate: BuildRef
    reference: BuildRef | None = None
    parent_run: Uuid4Str | None = None
    locale: Literal["en"] = "en"

    @model_validator(mode="after")
    def _validate_pair(self) -> CaseSpec:
        if self.reference is not None and self.reference.id == self.candidate.id:
            raise ValueError("reference build id must differ from candidate build id")
        return self


class AgentCaseView(CanonicalModel):
    """Projected view exposed to the SDK/agent without paths, IDs, or oracle fields."""

    report: ReportText
    locale: Literal["en"] = "en"
    expected: ExpectedBehavior


class BuildAssetEntry(CanonicalModel):
    """Single static file entry inside a BuildManifest."""

    path: RelativeAssetPath
    mime: ShortText
    size: NonNegInt
    sha256: Sha256Hex


def compute_build_tree_hash(assets: Sequence[BuildAssetEntry], entry: str) -> Sha256Hex:
    """Compute canonical tree_hash over sorted build assets and entry."""
    return sha256_canonical(
        {
            "assets": [asset.model_dump(mode="json", exclude_none=False) for asset in assets],
            "entry": entry,
        }
    )


class BuildManifest(CanonicalModel):
    """Immutable inventory of static assets in an authorized build."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    build_id: Slug
    entry: RelativeAssetPath
    assets: Annotated[tuple[BuildAssetEntry, ...], Field(min_length=1, max_length=100)]
    tree_hash: Sha256Hex

    @model_validator(mode="after")
    def _validate_manifest(self) -> BuildManifest:
        paths = [asset.path for asset in self.assets]
        for idx in range(len(paths) - 1):
            if not (paths[idx] < paths[idx + 1]):
                raise ValueError("assets paths must be strictly sorted ascending and unique")
        if self.entry not in paths:
            raise ValueError("entry must exist in assets")
        if sum(asset.size for asset in self.assets) > 10 * 1024 * 1024:
            raise ValueError("total build asset size must be <= 10 MiB")
        expected_hash = compute_build_tree_hash(self.assets, self.entry)
        if self.tree_hash != expected_hash:
            raise ValueError("tree_hash does not match canonical assets and entry digest")
        return self


# ---------------------------------------------------------------------------
# Browser Observation, Tool Envelope, Proposal, and ActionPlan Contracts
# ---------------------------------------------------------------------------


class ControlObservation(CanonicalModel):
    """Visible control observed in a browser snapshot page."""

    id: Token
    target: SemanticTarget
    visible: StrictLiteralTrue
    enabled: StrictBool
    focused: StrictBool
    matches: PosInt


class BrowserObservation(CanonicalModel):
    """Bounded browser observation page returned to the host and SDK."""

    obs_id: Token
    snapshot_id: Token
    stage: ObservationStage
    controls: Annotated[tuple[ControlObservation, ...], Field(max_length=4)]
    active: SemanticTarget | SentinelKind
    dialog: ShortText | None = None
    subject_binding: SubjectBinding | None = None
    inside_dialog: StrictBool
    next_cursor: Token | None = None
    complete: StrictBool

    @model_validator(mode="after")
    def _validate_observation(self) -> BrowserObservation:
        if self.inside_dialog:
            if self.dialog is None or self.stage != "open":
                raise ValueError("inside_dialog=True requires stage='open' and non-null dialog")
        if self.stage in ("initial", "closed"):
            if (
                self.dialog is not None
                or self.subject_binding is not None
                or self.inside_dialog is not False
            ):
                raise ValueError(
                    "initial/closed stage requires dialog=None, subject_binding=None, inside_dialog=False"
                )
        if self.stage == "open" and self.dialog is None:
            raise ValueError("open stage requires non-null dialog")
        if self.complete and self.next_cursor is not None:
            raise ValueError("next_cursor must be None when complete is True")
        if not self.complete and self.next_cursor is None:
            raise ValueError("next_cursor is required when complete is False")
        control_ids = [ctrl.id for ctrl in self.controls]
        if len(set(control_ids)) != len(control_ids):
            raise ValueError("control IDs within a page must be unique")
        return self


class DescribeControlsArgs(CanonicalModel):
    """Arguments to describe_controls tool."""

    cursor: Token | None = None


class KeyboardAction(CanonicalModel):
    """Model-proposed keyboard action (either physical key or bounded tab_until)."""

    op: KeyboardOp
    key: AllowedKey | None = None
    ref: Token | None = None

    @model_validator(mode="after")
    def _validate_action(self) -> KeyboardAction:
        if self.op == "key":
            if self.key is None or self.ref is not None:
                raise ValueError("op='key' requires key and forbids ref")
        elif self.op == "tab_until":
            if self.ref is None or self.key is not None:
                raise ValueError("op='tab_until' requires ref and forbids key")
        return self


class TryPathArgs(CanonicalModel):
    """Arguments to try_path tool."""

    actions: Annotated[tuple[KeyboardAction, ...], Field(min_length=1, max_length=12)]


class ToolSuccessEnvelope(CanonicalModel):
    """Successful compact tool response envelope."""

    ok: StrictLiteralTrue = True
    obs: BrowserObservation
    trace_id: Token | None = None


class ToolErrorEnvelope(CanonicalModel):
    """Application-level tool error envelope."""

    ok: StrictLiteralFalse = False
    code: Slug
    retryable: StrictBool
    obs: BrowserObservation | None = None


def _tool_response_discriminator(value: Any) -> str | None:
    if isinstance(value, BaseModel):
        ok_val = getattr(value, "ok", None)
    elif isinstance(value, dict):
        ok_val = value.get("ok")
    else:
        return None
    if ok_val is True:
        return "true"
    if ok_val is False:
        return "false"
    return None


ToolResponse = Annotated[
    Annotated[ToolSuccessEnvelope, Tag("true")] | Annotated[ToolErrorEnvelope, Tag("false")],
    Discriminator(_tool_response_discriminator),
]


def serialize_tool_response(
    resp: ToolSuccessEnvelope | ToolErrorEnvelope,
    *,
    max_bytes: int = 960,
) -> str:
    """Serialize tool response to canonical JSON and enforce UTF-8 byte ceiling."""
    text = canonical_json_str(resp)
    if len(text.encode("utf-8")) > max_bytes:
        raise PolicyViolationError(
            f"Tool response exceeds {max_bytes} UTF-8 bytes",
            stage="explore",
            code="scope-denied",
        )
    return text


class Proposal(CanonicalModel):
    """Terminal SDK output proposing either an interaction plan or clarification."""

    kind: ProposalKind
    trigger_ref: Token | None = None
    dialog_obs: Token | None = None
    before: tuple[KeyboardAction, ...] | None = None
    activate: ActivationKey | None = None
    inside: tuple[KeyboardAction, ...] | None = None
    dismiss: DismissKey | None = None
    question: ShortText | None = None
    candidates: tuple[Token, ...] | None = None

    @model_validator(mode="after")
    def _validate_proposal(self) -> Proposal:
        if self.kind == "plan":
            if (
                self.trigger_ref is None
                or self.dialog_obs is None
                or self.before is None
                or self.activate is None
                or self.inside is None
                or self.dismiss is None
            ):
                raise ValueError("kind='plan' requires all plan fields to be non-null")
            if self.question is not None or self.candidates is not None:
                raise ValueError("kind='plan' forbids question and candidates")
            if len(self.before) + 1 + len(self.inside) + 1 > 12:
                raise ValueError("Total logical operations in Proposal must be <= 12")
            for act in (*self.before, *self.inside):
                if act.op == "key" and act.key not in ("Tab", "Shift+Tab"):
                    raise ValueError(
                        "Navigation sequences may only contain 'Tab', 'Shift+Tab', or 'tab_until'"
                    )
        elif self.kind == "clarify":
            if self.question is None:
                raise ValueError("kind='clarify' requires question")
            if any(
                val is not None
                for val in (
                    self.trigger_ref,
                    self.dialog_obs,
                    self.before,
                    self.activate,
                    self.inside,
                    self.dismiss,
                )
            ):
                raise ValueError("kind='clarify' forbids all plan fields")
            if self.candidates is not None:
                if len(self.candidates) < 2:
                    raise ValueError("clarify candidates must contain at least 2 tokens")
                if len(set(self.candidates)) != len(self.candidates):
                    raise ValueError("clarify candidates must be unique")
        return self


class CompiledNavigationAction(CanonicalModel):
    """Host-compiled navigation step with semantic target replacing opaque ref."""

    op: KeyboardOp
    key: NavigationKey | None = None
    target: SemanticTarget | None = None

    @model_validator(mode="after")
    def _validate_compiled_action(self) -> CompiledNavigationAction:
        if self.op == "key":
            if self.key is None or self.target is not None:
                raise ValueError("op='key' requires key and forbids target")
        elif self.op == "tab_until":
            if self.target is None or self.key is not None:
                raise ValueError("op='tab_until' requires target and forbids key")
        return self


class ActionPlan(CanonicalModel):
    """Host-compiled, portable, grounded keyboard plan."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    intent_hash: Sha256Hex
    trigger: SemanticTarget
    dialog_name: ShortText
    subject_proof: SubjectProofKind
    before: tuple[CompiledNavigationAction, ...]
    activate: ActivationKey
    inside: tuple[CompiledNavigationAction, ...]
    dismiss: DismissKey
    dismiss_target: SemanticTarget | None = None
    evidence_ids: Annotated[tuple[Token, ...], Field(min_length=1, max_length=12)]

    @model_validator(mode="after")
    def _validate_plan(self) -> ActionPlan:
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("evidence_ids must be unique")
        if len(self.before) + 1 + len(self.inside) + 1 > 12:
            raise ValueError("Total logical operations in ActionPlan must be <= 12")
        if self.dismiss == "Escape":
            if self.dismiss_target is not None:
                raise ValueError("dismiss_target must be None when dismiss == 'Escape'")
        else:
            if self.dismiss_target is None:
                raise ValueError("dismiss_target is required for button dismissal")
            expected_anchor = Anchor(kind="dialog_name", name=self.dialog_name)
            if self.dismiss_target.anchor != expected_anchor:
                raise ValueError("dismiss_target.anchor must match dialog_name")
        return self


def validate_action_plan(
    plan: ActionPlan,
    intent: ConfirmedIntent,
    observations: Sequence[BrowserObservation] | None = None,
) -> None:
    """Validate an ActionPlan against a frozen ConfirmedIntent and optional browser observations."""
    if plan.intent_hash != intent.intent_hash:
        raise ContractValidationError(
            "ActionPlan intent_hash does not match ConfirmedIntent",
            stage="validate",
            code="invalid-input",
        )
    if plan.trigger.name != intent.expected.trigger_name or (
        plan.trigger.anchor != intent.expected.subject
    ):
        raise ContractValidationError(
            "ActionPlan trigger does not match confirmed subject and trigger_name",
            stage="validate",
            code="invalid-input",
        )
    if intent.expected.dialog_name is not None and plan.dialog_name != intent.expected.dialog_name:
        raise ContractValidationError(
            "ActionPlan dialog_name does not match confirmed dialog_name",
            stage="validate",
            code="invalid-input",
        )
    if intent.expected.activation != "either" and plan.activate != intent.expected.activation:
        raise ContractValidationError(
            "ActionPlan activation key is not permitted by ConfirmedIntent",
            stage="validate",
            code="invalid-input",
        )
    if intent.expected.dismissal == "escape":
        if plan.dismiss != "Escape" or plan.dismiss_target is not None:
            raise ContractValidationError(
                "ActionPlan dismissal must be Escape per ConfirmedIntent",
                stage="validate",
                code="invalid-input",
            )
    else:
        if plan.dismiss not in ("Enter", "Space") or plan.dismiss_target is None:
            raise ContractValidationError(
                "ActionPlan dismissal must be button Enter/Space per ConfirmedIntent",
                stage="validate",
                code="invalid-input",
            )
        if intent.expected.dismiss_name is not None:
            if plan.dismiss_target.name != intent.expected.dismiss_name:
                raise ContractValidationError(
                    "ActionPlan dismiss_target name does not match confirmed dismiss_name",
                    stage="validate",
                    code="invalid-input",
                )
        elif plan.dismiss_target.name not in ("Close", "Cancel"):
            raise ContractValidationError(
                "Unqualified button dismissal only permits 'Close' or 'Cancel'",
                stage="validate",
                code="invalid-input",
            )

    if observations is None:
        return

    obs_by_id = {obs.obs_id: obs for obs in observations}
    referenced: list[BrowserObservation] = []
    for obs_id in plan.evidence_ids:
        obs = obs_by_id.get(obs_id)
        if obs is None:
            raise ContractValidationError(
                f"ActionPlan references missing observation ID: {obs_id}",
                stage="validate",
                code="stale-ref",
            )
        referenced.append(obs)

    initial_obs = [obs for obs in referenced if obs.stage == "initial"]
    open_obs = [obs for obs in referenced if obs.stage == "open"]

    initial_targets = {ctrl.target for obs in initial_obs for ctrl in obs.controls}
    open_targets = {ctrl.target for obs in open_obs for ctrl in obs.controls}

    if plan.trigger not in initial_targets:
        raise ContractValidationError(
            "ActionPlan trigger was not observed in referenced initial observations",
            stage="validate",
            code="target-missing",
        )

    matching_open = [
        obs
        for obs in open_obs
        if obs.dialog == plan.dialog_name
        and obs.subject_binding is not None
        and obs.subject_binding.kind == plan.subject_proof
        and obs.subject_binding.subject == intent.expected.subject.name
    ]
    if not matching_open:
        raise ContractValidationError(
            "ActionPlan lacks referenced open observation proving dialog and subject binding",
            stage="validate",
            code="subject-unverified",
        )

    for action in plan.before:
        if action.op == "tab_until" and action.target not in initial_targets:
            raise ContractValidationError(
                "ActionPlan before target not found in referenced initial observations",
                stage="validate",
                code="target-missing",
            )

    for action in plan.inside:
        if action.op == "tab_until" and action.target not in open_targets:
            raise ContractValidationError(
                "ActionPlan inside target not found in referenced open observations",
                stage="validate",
                code="target-missing",
            )

    if plan.dismiss_target is not None and plan.dismiss_target not in open_targets:
        raise ContractValidationError(
            "ActionPlan dismiss_target not found in referenced open observations",
            stage="validate",
            code="target-missing",
        )


# ---------------------------------------------------------------------------
# Trace, Replay, Verification, and TestCheck Contracts
# ---------------------------------------------------------------------------

_STAGE_ORDER: dict[TraceStage, int] = {
    "initial": 0,
    "navigate": 1,
    "activate": 2,
    "open": 3,
    "dismiss": 4,
    "closed": 5,
    "final": 6,
}

_REQUIRED_COMPLETE_STAGES = frozenset({"initial", "activate", "open", "dismiss", "closed", "final"})


class TraceEvent(CanonicalModel):
    """Single browser lifecycle event emitted during replay or prefix execution."""

    seq: NonNegInt
    elapsed_ms: NonNegInt
    stage: TraceStage
    key: AllowedKey | None = None
    active: SemanticTarget | SentinelKind
    visible_dialog: ShortText | None = None
    subject_binding: SubjectBinding | None = None
    inside: StrictBool
    invoker_connected: StrictBool | None = None
    code: Slug | None = None

    @model_validator(mode="after")
    def _validate_event(self) -> TraceEvent:
        if self.visible_dialog is None:
            if self.inside is not False or self.subject_binding is not None:
                raise ValueError(
                    "When visible_dialog is None, inside must be False and subject_binding None"
                )
        if self.stage == "open" and self.code is None:
            if self.visible_dialog is None or not self.inside or self.subject_binding is None:
                raise ValueError(
                    "Clean open stage requires visible_dialog, inside=True, and subject_binding"
                )
        if self.stage in ("closed", "final") and self.code is None:
            if (
                self.visible_dialog is not None
                or self.inside is not False
                or self.subject_binding is not None
            ):
                raise ValueError(
                    "Clean closed/final stage requires visible_dialog=None, inside=False, subject_binding=None"
                )
        return self


class ExecutionTrace(CanonicalModel):
    """Complete or partial ordered trace of keyboard replay on one build."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    run_id: Uuid4Str
    build_hash: Sha256Hex
    context_id: Token
    events: Annotated[tuple[TraceEvent, ...], Field(min_length=1, max_length=160)]
    faults: Annotated[tuple[Slug, ...], Field(max_length=8)] = ()
    complete: StrictBool

    @model_validator(mode="after")
    def _validate_trace(self) -> ExecutionTrace:
        for idx in range(len(self.events) - 1):
            curr = self.events[idx]
            nxt = self.events[idx + 1]
            if not (curr.seq < nxt.seq):
                raise ValueError("TraceEvent seq must be strictly increasing")
            if not (curr.elapsed_ms <= nxt.elapsed_ms):
                raise ValueError("TraceEvent elapsed_ms must be monotonically non-decreasing")
            if _STAGE_ORDER[curr.stage] > _STAGE_ORDER[nxt.stage]:
                raise ValueError("TraceEvent stage order must be non-decreasing")

        if self.complete:
            if self.events[0].stage != "initial" or self.events[-1].stage != "final":
                raise ValueError("Complete trace must start at 'initial' and end at 'final'")
            observed_stages = {evt.stage for evt in self.events}
            if not _REQUIRED_COMPLETE_STAGES.issubset(observed_stages):
                raise ValueError("Complete trace is missing required lifecycle stages")
        return self


class VerificationBinding(CanonicalModel):
    """Identity shared by a run's replay and detached verification records."""

    model_config = ConfigDict(revalidate_instances="always")

    run_id: Uuid4Str
    intent_hash: Sha256Hex
    plan_hash: Sha256Hex


class ReplayResult(CanonicalModel):
    """Deterministic replay outcome on a single build."""

    model_config = ConfigDict(revalidate_instances="always")

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    build_hash: Sha256Hex
    binding: VerificationBinding | None = None
    trace_id: Token | None = None
    status: ReplayStatus
    stage: TraceStage
    reason: Slug
    actual: SemanticTarget | SentinelKind | None = None
    expected: SemanticTarget | None = None
    stable: StrictBool

    @model_validator(mode="after")
    def _validate_replay(self) -> ReplayResult:
        if self.status in ("PASS", "FOCUS_MISMATCH"):
            if (
                self.trace_id is None
                or self.stage != "final"
                or not self.stable
                or self.actual is None
                or self.expected is None
            ):
                raise ValueError(
                    "PASS/FOCUS_MISMATCH requires trace_id, stage='final', stable=True, actual, and expected"
                )
        if self.status == "PASS" and self.actual != self.expected:
            raise ValueError("PASS requires actual == expected")
        if self.status == "FOCUS_MISMATCH" and (
            self.actual == self.expected or self.actual == "other"
        ):
            raise ValueError(
                "FOCUS_MISMATCH requires a supported actual identity differing from expected"
            )
        if self.status == "UNREACHED" and self.stage == "final":
            raise ValueError("UNREACHED cannot have stage='final'")
        return self


_INVALID_FOCUS_FAIL_DIAGNOSTICS = frozenset(
    {"collection-error", "setup-error", "teardown-error", "import-error", "timeout"}
)


class TestCheck(CanonicalModel):
    """Single isolated subprocess execution outcome of generated pytest file."""

    model_config = ConfigDict(revalidate_instances="always")

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    file_hash: Sha256Hex
    build_hash: Sha256Hex
    binding: VerificationBinding | None = None
    execution_id: Uuid4Str | None = None
    actual: SemanticTarget | SentinelKind | None = None
    expected: SemanticTarget | None = None
    trial: PosInt
    rc: StrictInt | None = None
    node_id: ShortText
    outcome: TestCheckOutcome
    stage: TraceStage | None = None
    duration_ms: NonNegInt
    diagnostic: Slug

    @model_validator(mode="after")
    def _validate_check(self) -> TestCheck:
        if self.outcome == "pass":
            if self.rc != 0 or self.stage != "final":
                raise ValueError("outcome='pass' requires rc == 0 and stage == 'final'")
        elif self.rc == 0:
            raise ValueError("rc == 0 requires outcome == 'pass'")

        if self.outcome == "focus-fail":
            if (
                self.rc != 1
                or self.stage != "final"
                or self.diagnostic in _INVALID_FOCUS_FAIL_DIAGNOSTICS
            ):
                raise ValueError(
                    "outcome='focus-fail' requires rc == 1, stage == 'final', and non-infra diagnostic"
                )
        if self.rc is None and self.outcome != "error":
            raise ValueError("rc=None requires outcome == 'error'")
        return self


def replay_matches_expectation(replay: ReplayResult, expected: ExpectedBehavior) -> bool:
    """Check a reached outcome against the complete confirmed focus relation."""
    invoker = SemanticTarget(role="button", name=expected.trigger_name, anchor=expected.subject)
    if replay.status == "PASS":
        return replay.expected == invoker or replay.expected == expected.alternative
    if replay.status == "FOCUS_MISMATCH":
        return (
            replay.expected == invoker
            and replay.actual != expected.alternative
            and replay.actual != "other"
            and (expected.reported_wrong is None or replay.actual == expected.reported_wrong)
        )
    return True


def detached_checks_agree(
    binding: VerificationBinding,
    candidate: ReplayResult,
    reference: ReplayResult | None,
    checks: Sequence[TestCheck],
) -> bool:
    """Check the fixed trial set, executable identity and independently observed focus."""
    replays = (candidate,) if reference is None else (candidate, reference)
    if (
        len(checks) != 3 * len(replays)
        or len({check.file_hash for check in checks}) != 1
        or len({check.node_id for check in checks}) != 1
        or len({check.execution_id for check in checks}) != len(checks)
        or len({replay.build_hash for replay in replays}) != len(replays)
        or any(replay.binding != binding for replay in replays)
    ):
        return False
    for replay, outcome, rc, diagnostics in (
        (candidate, "focus-fail", 1, {"wrong-focus"}),
        (reference, "pass", 0, {"ok", "focus-restored", "alternative-restored"}),
    ):
        if replay is None:
            continue
        build_checks = [check for check in checks if check.build_hash == replay.build_hash]
        if {check.trial for check in build_checks} != {1, 2, 3} or not all(
            check.binding == binding
            and check.execution_id is not None
            and check.node_id.endswith("::test_focus_return")
            and check.outcome == outcome
            and check.rc == rc
            and check.stage == "final"
            and check.diagnostic in diagnostics
            and check.actual == replay.actual
            and check.expected == replay.expected
            for check in build_checks
        ):
            return False
    return True


class VerificationResult(CanonicalModel):
    """Classified final verification verdict across candidate, reference, and test checks."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    run_id: Uuid4Str
    intent_hash: Sha256Hex | None = None
    plan_hash: Sha256Hex | None = None
    expected_behavior: ExpectedBehavior | None = None
    candidate: ReplayResult | None = None
    reference: ReplayResult | None = None
    reference_requested: StrictBool
    checks: tuple[TestCheck, ...] = ()
    verdict: Verdict
    reason: Slug

    @model_validator(mode="after")
    def _validate_verification(self) -> VerificationResult:
        if not self.reference_requested and self.reference is not None:
            raise ValueError("reference must be None when reference_requested is False")

        if self.verdict in ("WITNESSED", "OBSERVED_MISMATCH"):
            if len({(c.build_hash, c.trial) for c in self.checks}) != len(self.checks):
                raise ValueError("Verification checks must have distinct trials per build")
            if len({c.node_id for c in self.checks}) != 1:
                raise ValueError("Verification checks must execute a single test node")

        if self.expected_behavior is not None:
            if compute_intent_hash(self.expected_behavior) != self.intent_hash:
                raise ValueError("Verification expected behavior differs from intent_hash")
            if self.verdict in ("WITNESSED", "OBSERVED_MISMATCH", "NO_MISMATCH"):
                for replay in (self.candidate, self.reference):
                    if replay is not None and not replay_matches_expectation(
                        replay, self.expected_behavior
                    ):
                        raise ValueError("Replay outcome differs from the confirmed focus relation")

        if self.verdict in ("WITNESSED", "OBSERVED_MISMATCH"):
            if self.intent_hash is None or self.plan_hash is None or self.expected_behavior is None:
                raise ValueError(
                    "A verified mismatch requires the confirmed behavior and intent/plan hashes"
                )
            if self.candidate is None or self.candidate.status != "FOCUS_MISMATCH":
                raise ValueError("A verified mismatch requires candidate FOCUS_MISMATCH")

            if self.verdict == "WITNESSED":
                if (
                    not self.reference_requested
                    or self.reference is None
                    or self.reference.status != "PASS"
                ):
                    raise ValueError("WITNESSED requires a requested, passing reference")
                if self.reason != "candidate-only-failure":
                    raise ValueError("WITNESSED requires reason='candidate-only-failure'")
            elif (
                self.reference_requested
                or self.reference is not None
                or self.reason != "reference-absent"
            ):
                raise ValueError("OBSERVED_MISMATCH requires an absent reference")

            binding = VerificationBinding(
                run_id=self.run_id, intent_hash=self.intent_hash, plan_hash=self.plan_hash
            )
            if not detached_checks_agree(binding, self.candidate, self.reference, self.checks):
                raise ValueError("Verification requires three matching detached checks per build")

        elif self.verdict == "NO_MISMATCH":
            if self.candidate is None or self.candidate.status != "PASS":
                raise ValueError("NO_MISMATCH requires candidate status PASS")
            if self.reference_requested:
                if self.reference is None or self.reference.status != "PASS":
                    raise ValueError(
                        "NO_MISMATCH with reference_requested=True requires reference PASS"
                    )
                if self.reason != "both-pass":
                    raise ValueError(
                        "NO_MISMATCH with reference_requested=True requires reason='both-pass'"
                    )
            else:
                if self.reason != "candidate-pass":
                    raise ValueError(
                        "NO_MISMATCH with reference_requested=False requires reason='candidate-pass'"
                    )

        return self


# ---------------------------------------------------------------------------
# Telemetry, Manifest, Approval, Export, and Benchmark Contracts
# ---------------------------------------------------------------------------

_PROVIDER_URL_RE = re.compile(r"(?:https?|wss?)://|://", re.IGNORECASE)
_PROVIDER_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:gsk_|sk-)[A-Za-z0-9_-]{10,}|Bearer\s+|api_key|@",
    re.IGNORECASE,
)
_PROVIDER_HOST_RE = re.compile(
    r"\blocalhost\b|(?<![A-Za-z0-9])127\.0\.0\.1(?![A-Za-z0-9])|\[::1\]",
    re.IGNORECASE,
)


class ProviderMeta(CanonicalModel):
    """Public redacted provider metadata (never exposes URLs, IPs, or credentials)."""

    provider_id: IdentifierName
    model_id: ShortText
    revision: ShortText | None = None
    adapter: IdentifierName | None = None
    server_version: ShortText | None = None
    profile_hash: Sha256Hex
    live: StrictBool
    usage_source: IdentifierName | None = None

    @model_validator(mode="after")
    def _validate_redaction(self) -> ProviderMeta:
        for val in (
            self.provider_id,
            self.model_id,
            self.revision,
            self.adapter,
            self.server_version,
            self.usage_source,
        ):
            if val is None:
                continue
            if (
                _PROVIDER_URL_RE.search(val)
                or _PROVIDER_SECRET_RE.search(val)
                or _PROVIDER_HOST_RE.search(val)
            ):
                raise ValueError("ProviderMeta must not contain URLs, hosts/IPs, or credentials")
        return self


class ToolEvent(CanonicalModel):
    """Host-issued tool dispatch lifecycle event."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    seq: NonNegInt
    run_id: Uuid4Str
    session_id: Token
    call_id: Token
    source: ToolSource
    phase: ToolPhase
    name: IdentifierName
    validated_args_hash: Sha256Hex | None = None
    obs_id: Token | None = None
    result_hash: Sha256Hex | None = None
    bytes: NonNegInt | None = None
    elapsed_ms: NonNegInt | None = None
    code: Slug | None = None

    @model_validator(mode="after")
    def _validate_tool_event(self) -> ToolEvent:
        if self.phase == "returned" and self.obs_id is not None and self.result_hash is None:
            raise ValueError("returned phase with obs_id requires result_hash")
        if self.phase == "denied":
            if self.code is None or self.obs_id is not None:
                raise ValueError("denied phase requires code and forbids obs_id")
        return self


class ToolVersions(CanonicalModel):
    """Allowlisted runtime dependency versions recorded in EvidenceManifest."""

    focuswitness: ShortText
    python: ShortText
    pydantic: ShortText
    playwright: ShortText | None = None
    chromium: ShortText | None = None
    openminion: ShortText | None = None
    pytest: ShortText | None = None


class EvidenceFileEntry(CanonicalModel):
    """File digest entry recorded in EvidenceManifest."""

    path: RelativeAssetPath
    size: NonNegInt
    sha256: Sha256Hex


class EvidenceManifest(CanonicalModel):
    """Sealed evidence manifest for a completed or terminated run."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    run_id: Uuid4Str
    case_id: Slug
    mode: RunMode
    started: UtcTimestamp
    finished: UtcTimestamp
    parent: Uuid4Str | None = None
    versions: ToolVersions
    provider: ProviderMeta | None = None
    files: Annotated[tuple[EvidenceFileEntry, ...], Field(min_length=1, max_length=128)]
    result_path: RelativeAssetPath

    @model_validator(mode="after")
    def _validate_evidence(self) -> EvidenceManifest:
        paths = [entry.path for entry in self.files]
        if len(set(paths)) != len(paths):
            raise ValueError("EvidenceManifest files must have unique paths")
        if "manifest.json" in paths:
            raise ValueError("EvidenceManifest must exclude manifest.json from files")
        if self.result_path not in paths:
            raise ValueError("result_path must exist in files")
        if parse_utc_timestamp(self.started) > parse_utc_timestamp(self.finished):
            raise ValueError("started timestamp must be <= finished timestamp")
        if self.parent is not None and self.parent == self.run_id:
            raise ValueError("parent run ID must differ from run_id")
        return self


class Approval(CanonicalModel):
    """Single-use bounded human approval binding exact artifact bytes and destination."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    transaction: Uuid4Str
    run_id: Uuid4Str
    artifact_hash: Sha256Hex
    basename: SafePyBasename
    destination_id: Sha256Hex
    decision: ExportDecision
    issued_at: UtcTimestamp
    expires_at: UtcTimestamp

    @model_validator(mode="after")
    def _validate_window(self) -> Approval:
        issued_dt = parse_utc_timestamp(self.issued_at)
        expires_dt = parse_utc_timestamp(self.expires_at)
        if not (issued_dt < expires_dt):
            raise ValueError("issued_at must be strictly earlier than expires_at")
        if (expires_dt - issued_dt) > timedelta(minutes=5):
            raise ValueError("Approval TTL must not exceed 5 minutes")
        return self


def validate_approval_binding(
    approval: Approval,
    *,
    run_id: str,
    artifact_hash: str,
    basename: str,
    destination_id: str,
    now: datetime,
) -> None:
    """Validate single-use approval binding, decision, and UTC expiry window."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ContractValidationError(
            "now timestamp must be timezone-aware",
            stage="publish",
            code="invalid-input",
        )
    now_utc = now.astimezone(timezone.utc)
    if (
        approval.run_id != run_id
        or approval.artifact_hash != artifact_hash
        or approval.basename != basename
        or approval.destination_id != destination_id
    ):
        raise ContractValidationError(
            "Approval does not match target run, artifact, basename, or destination",
            stage="publish",
            code="invalid-input",
        )
    if approval.decision != "approved":
        code = "user-cancelled" if approval.decision == "cancelled" else "user-denied"
        raise PolicyViolationError(
            f"Export was not approved (decision={approval.decision})",
            stage="publish",
            code=code,
        )
    issued_dt = parse_utc_timestamp(approval.issued_at)
    expires_dt = parse_utc_timestamp(approval.expires_at)
    if not (issued_dt <= now_utc <= expires_dt):
        raise PolicyViolationError(
            "Approval is outside its valid UTC time window",
            stage="publish",
            code="expired-approval",
        )


class ExportResult(CanonicalModel):
    """Publication receipt independent of verification verdict."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    transaction: Uuid4Str
    run_id: Uuid4Str
    artifact_hash: Sha256Hex
    basename: SafePyBasename
    destination_id: Sha256Hex
    decision: ExportDecision
    status: ExportStatus
    reason: Slug
    at: UtcTimestamp

    @model_validator(mode="after")
    def _validate_export(self) -> ExportResult:
        if self.decision in ("denied", "cancelled") and self.status not in ("skipped", "error"):
            raise ValueError("denied/cancelled decision requires skipped or error status")
        if self.status in ("written", "identical") and self.decision != "approved":
            raise ValueError("written/identical status requires approved decision")
        return self


class WireToolShape(CanonicalModel):
    """Canonical parameter shape captured from either local tool decl or provider payload."""

    name: IdentifierName
    properties: tuple[str, ...] = ()
    required: tuple[str, ...] = ()


class SdkDiagnostic(CanonicalModel):
    """Bounded host telemetry independent of HTTP receipts and usage accounting."""

    category: Literal[
        "request-started",
        "dns-failure",
        "connection-failure",
        "connection-timeout",
        "tls-failure",
        "tls-timeout",
        "read-timeout",
        "transport-failure",
        "http-503",
        "sdk-timeout",
        "investigation-deadline",
        "user-cancelled",
    ]
    request_index: PosInt | None = None


class WireRequestCapture(CanonicalModel):
    """Redacted per-request wire payload telemetry emitted toward provider."""

    request_index: PosInt
    model: ShortText
    tool_names: tuple[str, ...] = ()
    declared_tools: tuple[WireToolShape, ...] = ()
    response_format_name: str | None = None
    has_legacy_functions: bool = False
    parallel_tool_calls: bool | None = None
    input_bytes: NonNegInt
    request_id_sha256: Sha256Hex | None = None
    prompt_tokens: NonNegInt | None = None
    completion_tokens: NonNegInt | None = None
    thinking_tokens: NonNegInt | None = None
    total_tokens: NonNegInt | None = None
    http_status: int | None = None
    rate_limit: Literal["TPM", "TPD", "unspecified"] | None = None
    provider_error: Literal["tool_use_failed", "json_validate_failed", "other"] | None = None
    retry_after_seconds: NonNegInt | None = None


class BenchmarkCase(CanonicalModel):
    """Frozen benchmark case descriptor (oracle_ref stays private from agent views)."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    case_id: Slug
    split: BenchmarkSplit
    input_ref: RelativeAssetPath
    build_pair: tuple[BuildRef, BuildRef | None]
    seed: StrictInt
    oracle_ref: RelativeAssetPath
    family: Slug

    @model_validator(mode="after")
    def _validate_pair(self) -> BenchmarkCase:
        if self.build_pair[1] is not None and self.build_pair[1].id == self.build_pair[0].id:
            raise ValueError("build_pair second BuildRef id must differ from first")
        return self


class BenchmarkResult(CanonicalModel):
    """Single benchmark trial outcome across arm A, B, or C."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    attempt: Uuid4Str
    case_id: Slug
    arm: BenchmarkArm
    rep: PosInt
    config_hash: Sha256Hex
    run_id: Uuid4Str | None = None
    terminal: Verdict | Literal["error", "cancelled"]
    selected: SemanticTarget | None = None
    valid_export: StrictBool
    elapsed_ms: NonNegInt
    requests: NonNegInt | None = None
    tokens_in: NonNegInt | None = None
    tokens_out: NonNegInt | None = None
    bytes: NonNegInt | None = None
    failure: Slug | None = None
    evidence_ref: RelativeAssetPath

    @model_validator(mode="after")
    def _validate_benchmark_result(self) -> BenchmarkResult:
        if self.valid_export and self.terminal not in ("WITNESSED", "OBSERVED_MISMATCH"):
            raise ValueError("valid_export=True requires terminal WITNESSED or OBSERVED_MISMATCH")
        if (
            self.terminal in ("error", "cancelled", "INCONCLUSIVE", "NEEDS_CLARIFICATION")
            and self.failure is None
        ):
            raise ValueError(f"terminal={self.terminal} requires non-null failure reason")
        return self
