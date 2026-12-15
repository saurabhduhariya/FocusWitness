"""Corpus manifest loading, freeze verification, and blind single-root projection."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, StrictBool, StrictInt, model_validator

from focuswitness.config import (
    DEFAULT_CAPS,
    RuntimeCaps,
    load_case_intake,
    load_case_spec,
    project_case_view,
    resolve_build_ref,
)
from focuswitness.contracts import (
    ActionPlan,
    AgentCaseView,
    BenchmarkCase,
    BenchmarkSplit,
    BuildManifest,
    CanonicalModel,
    CaseIntake,
    CaseSpec,
    ExpectedBehavior,
    IntakeBuildInput,
    KeyboardAction,
    Proposal,
    RelativeAssetPath,
    ReplayStatus,
    Sha256Hex,
    Slug,
    TraceStage,
    UtcTimestamp,
    Verdict,
    VerificationResult,
    canonical_json_str,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.errors import (
    SCHEMA_VERSION,
    ContractValidationError,
    FocusWitnessError,
    IntegrityError,
    PolicyViolationError,
    StrictSchemaVersion,
)

EXPECTED_DEV_CASE_COUNT: int = 2
EXPECTED_HELDOUT_CASE_COUNT: int = 6
CORPUS_SEED: int = 17

_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")


def _validate_note_text(value: str) -> str:
    if not (1 <= len(value) <= 400):
        raise ValueError("Note length must be 1..400 characters")
    if value != value.strip():
        raise ValueError("Note must not have leading or trailing whitespace")
    if _CTRL_RE.search(value):
        raise ValueError("Note must not contain disallowed control chars or surrogates")
    return value


NoteText = Annotated[str, AfterValidator(_validate_note_text)]


def compute_grammar_hash() -> Sha256Hex:
    """Compute canonical SHA-256 over the frozen FocusWitness contract/grammar schemas."""
    grammar_payload = {
        "schema_version": SCHEMA_VERSION,
        "ExpectedBehavior": ExpectedBehavior.model_json_schema(),
        "KeyboardAction": KeyboardAction.model_json_schema(),
        "Proposal": Proposal.model_json_schema(),
        "ActionPlan": ActionPlan.model_json_schema(),
        "VerificationResult": VerificationResult.model_json_schema(),
    }
    return sha256_canonical(grammar_payload)


class CorpusOracleRecord(CanonicalModel):
    """Private ground-truth oracle expectation and verdict record for one benchmark case."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    case_id: Slug
    split: BenchmarkSplit
    family: Slug
    expected: ExpectedBehavior
    expected_verdict: Verdict
    expected_reason: Slug
    expected_candidate_status: ReplayStatus
    expected_reference_status: ReplayStatus | None = None
    expected_failed_stage: TraceStage | None = None
    supports_reorder: StrictBool = True
    notes: NoteText

    @model_validator(mode="after")
    def _validate_pair_outcome(self) -> CorpusOracleRecord:
        if self.expected_verdict == "WITNESSED" and (
            self.expected_candidate_status,
            self.expected_reference_status,
            self.expected_failed_stage,
            self.expected_reason,
        ) != ("FOCUS_MISMATCH", "PASS", "final", "candidate-only-failure"):
            raise ValueError(
                "Paired witness label requires a final candidate mismatch and passing reference"
            )
        if self.expected_verdict == "NO_MISMATCH" and (
            self.expected_candidate_status != "PASS"
            or self.expected_failed_stage is not None
            or (self.expected_reference_status, self.expected_reason)
            not in {("PASS", "both-pass"), (None, "candidate-pass")}
        ):
            raise ValueError("Clean label requires passing expected replays and no failed stage")
        if (
            self.expected_verdict == "NEEDS_CLARIFICATION"
            and self.expected_reason == ("ambiguous-subject")
            and (self.expected_candidate_status, self.expected_failed_stage)
            != ("AMBIGUOUS", "initial")
        ):
            raise ValueError("Ambiguous subject label requires the initial ambiguity guard")
        if (
            self.expected_verdict == "INCONCLUSIVE"
            and self.expected_reason == ("dialog-not-open")
            and (self.expected_candidate_status, self.expected_failed_stage)
            != ("UNREACHED", "open")
        ):
            raise ValueError("Dialog-not-open label requires an unreachable open stage")
        return self


class CorpusCaseDigest(CanonicalModel):
    """Frozen input, oracle, and build tree digests for a single benchmark case."""

    case_id: Slug
    split: BenchmarkSplit
    input_sha256: Sha256Hex
    oracle_sha256: Sha256Hex
    candidate_tree_hash: Sha256Hex
    reference_tree_hash: Sha256Hex | None = None


def compute_split_manifest_hash(
    split: BenchmarkSplit,
    seed: int,
    grammar_hash: str,
    frozen_at: str,
    cases: tuple[BenchmarkCase, ...],
    digests: tuple[CorpusCaseDigest, ...],
) -> Sha256Hex:
    """Compute canonical SHA-256 digest over a SplitManifest body."""
    return sha256_canonical(
        {
            "schema_version": SCHEMA_VERSION,
            "split": split,
            "seed": seed,
            "grammar_hash": grammar_hash,
            "frozen_at": frozen_at,
            "cases": [c.model_dump(mode="json", exclude_none=False) for c in cases],
            "digests": [d.model_dump(mode="json", exclude_none=False) for d in digests],
        }
    )


class SplitManifest(CanonicalModel):
    """Frozen manifest for either dev or heldout corpus split."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    split: BenchmarkSplit
    seed: StrictInt
    grammar_hash: Sha256Hex
    frozen_at: UtcTimestamp
    cases: Annotated[tuple[BenchmarkCase, ...], Field(min_length=1, max_length=16)]
    digests: Annotated[tuple[CorpusCaseDigest, ...], Field(min_length=1, max_length=16)]
    manifest_hash: Sha256Hex

    @model_validator(mode="after")
    def _validate_manifest(self) -> SplitManifest:
        if len(self.cases) != len(self.digests):
            raise ValueError("cases and digests lengths must match")
        case_ids = [c.case_id for c in self.cases]
        if len(set(case_ids)) != len(case_ids):
            raise ValueError("case_ids in split manifest must be unique")
        if len({c.input_ref for c in self.cases}) != len(self.cases):
            raise ValueError("input_refs in split manifest must be unique")
        if len({c.oracle_ref for c in self.cases}) != len(self.cases):
            raise ValueError("oracle_refs in split manifest must be unique")

        for case, digest in zip(self.cases, self.digests, strict=True):
            if case.split != self.split or digest.split != self.split:
                raise ValueError(f"All entries must belong to split '{self.split}'")
            if case.case_id != digest.case_id:
                raise ValueError("digests must align 1-to-1 with cases by case_id")
            if case.seed != self.seed:
                raise ValueError("All cases in split manifest must match split seed")
            if case.build_pair[0].tree_hash != digest.candidate_tree_hash:
                raise ValueError("digest candidate_tree_hash mismatches build_pair[0]")
            ref_hash = None if case.build_pair[1] is None else case.build_pair[1].tree_hash
            if ref_hash != digest.reference_tree_hash:
                raise ValueError("digest reference_tree_hash mismatches build_pair[1]")

        expected_hash = compute_split_manifest_hash(
            self.split,
            self.seed,
            self.grammar_hash,
            self.frozen_at,
            self.cases,
            self.digests,
        )
        if self.manifest_hash != expected_hash:
            raise ValueError("manifest_hash does not match canonical split manifest body")
        return self


class ExposureRecord(CanonicalModel):
    """Explicit disclosure of solo-author exposure vs independent authoring."""

    solo_authored: StrictBool
    heldout_from_tuning: StrictBool
    independently_authored: StrictBool
    summary: NoteText


def compute_corpus_freeze_hash(
    *,
    corpus_version: str,
    seed: int,
    grammar_hash: str,
    frozen_at: str,
    dev_manifest: str,
    dev_manifest_sha256: str,
    heldout_manifest: str,
    heldout_manifest_sha256: str,
    exposure: ExposureRecord,
) -> Sha256Hex:
    """Compute canonical SHA-256 digest over CorpusFreezeManifest body."""
    return sha256_canonical(
        {
            "schema_version": SCHEMA_VERSION,
            "corpus_version": corpus_version,
            "seed": seed,
            "grammar_hash": grammar_hash,
            "frozen_at": frozen_at,
            "dev_manifest": dev_manifest,
            "dev_manifest_sha256": dev_manifest_sha256,
            "heldout_manifest": heldout_manifest,
            "heldout_manifest_sha256": heldout_manifest_sha256,
            "exposure": exposure.model_dump(mode="json", exclude_none=False),
        }
    )


class CorpusFreezeManifest(CanonicalModel):
    """Top-level sealed corpus freeze binding dev, heldout, grammar, seed, and exposure."""

    schema_version: StrictSchemaVersion = SCHEMA_VERSION
    corpus_version: Slug
    seed: StrictInt
    grammar_hash: Sha256Hex
    frozen_at: UtcTimestamp
    dev_manifest: RelativeAssetPath
    dev_manifest_sha256: Sha256Hex
    heldout_manifest: RelativeAssetPath
    heldout_manifest_sha256: Sha256Hex
    exposure: ExposureRecord
    freeze_hash: Sha256Hex

    @model_validator(mode="after")
    def _validate_freeze_hash(self) -> CorpusFreezeManifest:
        if self.dev_manifest == self.heldout_manifest:
            raise ValueError("dev_manifest and heldout_manifest paths must differ")
        expected = compute_corpus_freeze_hash(
            corpus_version=self.corpus_version,
            seed=self.seed,
            grammar_hash=self.grammar_hash,
            frozen_at=self.frozen_at,
            dev_manifest=self.dev_manifest,
            dev_manifest_sha256=self.dev_manifest_sha256,
            heldout_manifest=self.heldout_manifest,
            heldout_manifest_sha256=self.heldout_manifest_sha256,
            exposure=self.exposure,
        )
        if self.freeze_hash != expected:
            raise ValueError("freeze_hash does not match canonical corpus freeze body")
        return self


class OpaqueRootView(CanonicalModel):
    """Neutral build handle with no stable fingerprint or asset metadata."""

    build_id: Slug


def _safe_project_file(project_root: Path, rel_path: str) -> Path:
    if not project_root.is_dir():
        raise IntegrityError("project_root must be an existing directory", stage="intake")
    proj_resolved = project_root.resolve(strict=True)
    cur = project_root
    for part in rel_path.split("/"):
        if not part or part in (".", "..") or part.startswith("."):
            raise PolicyViolationError(
                f"Disallowed project relative path: {rel_path}",
                stage="intake",
                code="scope-denied",
            )
        cur = cur / part
        if cur.is_symlink():
            raise PolicyViolationError(
                f"Symlink not permitted in project path: {rel_path}",
                stage="intake",
                code="scope-denied",
            )
    if not cur.exists() or not cur.is_file():
        raise IntegrityError(f"Required corpus file missing: {rel_path}", stage="intake")
    if not cur.resolve(strict=True).is_relative_to(proj_resolved):
        raise PolicyViolationError(
            f"Path escapes project_root: {rel_path}",
            stage="intake",
            code="scope-denied",
        )
    return cur


def load_oracle_record(
    oracle_path: Path,
    *,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> CorpusOracleRecord:
    """Strictly parse and validate a private CorpusOracleRecord JSON file."""
    return validate_model_json(
        CorpusOracleRecord,
        _read_corpus_file(oracle_path, caps),
        max_bytes=caps.max_json_bytes,
        max_depth=caps.max_json_depth,
    )


def _read_corpus_file(path: Path, caps: RuntimeCaps) -> bytes:
    try:
        with path.open("rb") as stream:
            raw = stream.read(caps.max_json_bytes + 1)
    except OSError as exc:
        raise IntegrityError(f"Unable to read corpus file {path.name}", stage="intake") from exc
    if len(raw) > caps.max_json_bytes:
        raise IntegrityError(f"Corpus file exceeds JSON byte budget: {path.name}", stage="intake")
    return raw


def verify_split_manifest(
    manifest_rel: str,
    *,
    project_root: Path,
    expected_split: BenchmarkSplit | None = None,
    expected_count: int | None = None,
    expected_sha256: str | None = None,
    expected_grammar_hash: str | None = None,
    allow_historical_grammar: bool = False,
    load_oracles: bool = True,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> tuple[SplitManifest, dict[str, dict[str, Any]]]:
    """Load and cryptographically verify every case, asset build, and oracle in a SplitManifest."""
    manifest_path = _safe_project_file(project_root, manifest_rel)
    manifest_bytes = _read_corpus_file(manifest_path, caps)
    actual_manifest_sha = sha256_bytes(manifest_bytes)
    if expected_sha256 is not None and actual_manifest_sha != expected_sha256:
        raise IntegrityError(
            f"Split manifest SHA-256 mismatch for {manifest_rel}",
            stage="intake",
            code="integrity-error",
        )

    try:
        manifest = validate_model_json(
            SplitManifest,
            manifest_bytes,
            max_bytes=caps.max_json_bytes,
            max_depth=caps.max_json_depth,
        )
    except FocusWitnessError as exc:
        raise IntegrityError(
            f"Invalid split manifest {manifest_rel}: {exc.failure.summary or exc.failure.code}",
            stage="intake",
            code="integrity-error",
        ) from exc

    if expected_split is not None and manifest.split != expected_split:
        raise IntegrityError(
            f"Expected split '{expected_split}', found '{manifest.split}'",
            stage="intake",
            code="integrity-error",
        )
    if expected_count is not None and len(manifest.cases) != expected_count:
        raise IntegrityError(
            f"Expected {expected_count} cases in '{manifest.split}', found {len(manifest.cases)}",
            stage="intake",
            code="integrity-error",
        )

    current_grammar = compute_grammar_hash()
    target_grammar = expected_grammar_hash or current_grammar
    pinned_history = (
        allow_historical_grammar
        and expected_sha256 is not None
        and expected_grammar_hash is not None
    )
    if manifest.grammar_hash != target_grammar or (
        manifest.grammar_hash != current_grammar and not pinned_history
    ):
        raise IntegrityError(
            "Split manifest grammar_hash does not match current frozen contract grammar",
            stage="intake",
            code="integrity-error",
        )

    verified_cases: dict[str, dict[str, Any]] = {}
    for case, digest in zip(manifest.cases, manifest.digests, strict=True):
        input_path = _safe_project_file(project_root, case.input_ref)
        oracle_path = _safe_project_file(project_root, case.oracle_ref)

        input_bytes = _read_corpus_file(input_path, caps)
        oracle_bytes = _read_corpus_file(oracle_path, caps)
        if sha256_bytes(input_bytes) != digest.input_sha256:
            raise IntegrityError(
                f"Case input bytes altered for {case.case_id}",
                stage="intake",
                code="integrity-error",
            )
        if sha256_bytes(oracle_bytes) != digest.oracle_sha256:
            raise IntegrityError(
                f"Oracle record bytes altered for {case.case_id}",
                stage="intake",
                code="integrity-error",
            )

        intake = load_case_intake(input_bytes, caps=caps)
        if intake.case_id != case.case_id:
            raise IntegrityError(
                f"CaseIntake case_id mismatch: {intake.case_id} != {case.case_id}",
                stage="intake",
                code="integrity-error",
            )

        case_spec, cand_manifest, ref_manifest = load_case_spec(
            input_bytes,
            project_root=project_root,
            caps=caps,
        )
        if case_spec.candidate != case.build_pair[0]:
            raise IntegrityError(
                f"Candidate build mismatch or reversal detected for {case.case_id}",
                stage="intake",
                code="integrity-error",
            )
        if case_spec.reference != case.build_pair[1]:
            raise IntegrityError(
                f"Reference build mismatch or reversal detected for {case.case_id}",
                stage="intake",
                code="integrity-error",
            )
        if (
            case_spec.reference is not None
            and case_spec.candidate.tree_hash == case_spec.reference.tree_hash
        ):
            raise IntegrityError(
                f"Candidate and reference builds must have distinct tree hashes for {case.case_id}",
                stage="intake",
                code="integrity-error",
            )

        oracle = None
        if load_oracles:
            oracle = validate_model_json(
                CorpusOracleRecord,
                oracle_bytes,
                max_bytes=caps.max_json_bytes,
                max_depth=caps.max_json_depth,
            )
            if (oracle.case_id, oracle.split, oracle.family) != (
                case.case_id,
                case.split,
                case.family,
            ):
                raise IntegrityError(f"Oracle metadata mismatch for {case.case_id}", stage="intake")

        verified_cases[case.case_id] = {
            "case": case,
            "intake": intake,
            "case_spec": case_spec,
            "candidate_manifest": cand_manifest,
            "reference_manifest": ref_manifest,
            "oracle": oracle,
            "digest": digest,
        }

    return manifest, verified_cases


def verify_corpus_freeze(
    freeze_rel: str = "cases/corpus_freeze.json",
    *,
    project_root: Path,
    expected_freeze_hash: Sha256Hex | None = None,
    load_oracles: bool = True,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> dict[str, Any]:
    """Verify full corpus freeze integrity, split disjointness, hashes, and cardinality."""
    freeze_path = _safe_project_file(project_root, freeze_rel)
    freeze_bytes = _read_corpus_file(freeze_path, caps)
    try:
        freeze = validate_model_json(
            CorpusFreezeManifest,
            freeze_bytes,
            max_bytes=caps.max_json_bytes,
            max_depth=caps.max_json_depth,
        )
    except FocusWitnessError as exc:
        raise IntegrityError(
            f"Invalid corpus freeze manifest: {exc.failure.summary or exc.failure.code}",
            stage="intake",
            code="integrity-error",
        ) from exc

    current_grammar = compute_grammar_hash()
    if expected_freeze_hash is not None and freeze.freeze_hash != expected_freeze_hash:
        raise IntegrityError("Corpus does not match the pinned freeze hash", stage="intake")
    if freeze.grammar_hash != current_grammar:
        raise IntegrityError(
            "Corpus freeze grammar_hash does not match current frozen contract grammar",
            stage="intake",
            code="integrity-error",
        )

    dev_manifest, dev_cases = verify_split_manifest(
        freeze.dev_manifest,
        project_root=project_root,
        expected_split="dev",
        expected_count=EXPECTED_DEV_CASE_COUNT,
        expected_sha256=freeze.dev_manifest_sha256,
        expected_grammar_hash=freeze.grammar_hash,
        load_oracles=load_oracles,
        caps=caps,
    )
    heldout_manifest, heldout_cases = verify_split_manifest(
        freeze.heldout_manifest,
        project_root=project_root,
        expected_split="heldout",
        expected_count=EXPECTED_HELDOUT_CASE_COUNT,
        expected_sha256=freeze.heldout_manifest_sha256,
        expected_grammar_hash=freeze.grammar_hash,
        load_oracles=load_oracles,
        caps=caps,
    )

    if any(
        (split.seed, split.frozen_at) != (freeze.seed, freeze.frozen_at)
        for split in (dev_manifest, heldout_manifest)
    ):
        raise IntegrityError(
            "Split seed or freeze time disagrees with corpus freeze", stage="intake"
        )

    # Disjointness checks across splits
    if set(dev_cases) & set(heldout_cases):
        raise IntegrityError("dev and heldout case_ids overlap", stage="intake")

    dev_roots = _collect_split_roots(dev_cases)
    heldout_roots = _collect_split_roots(heldout_cases)
    if dev_roots & heldout_roots:
        raise IntegrityError("dev and heldout fixture root paths overlap", stage="intake")

    dev_hashes = _collect_split_tree_hashes(dev_cases)
    heldout_hashes = _collect_split_tree_hashes(heldout_cases)
    if dev_hashes & heldout_hashes:
        raise IntegrityError("dev and heldout build tree_hashes overlap", stage="intake")

    return {
        "freeze": freeze,
        "dev_manifest": dev_manifest,
        "heldout_manifest": heldout_manifest,
        "dev_cases": dev_cases,
        "heldout_cases": heldout_cases,
    }


def _collect_split_roots(cases: dict[str, dict[str, Any]]) -> set[str]:
    roots: set[str] = set()
    for entry in cases.values():
        intake: CaseIntake = entry["intake"]
        if intake.candidate.root:
            roots.add(intake.candidate.root)
        if intake.reference and intake.reference.root:
            roots.add(intake.reference.root)
    return roots


def _collect_split_tree_hashes(cases: dict[str, dict[str, Any]]) -> set[str]:
    hashes: set[str] = set()
    for entry in cases.values():
        spec: CaseSpec = entry["case_spec"]
        hashes.add(spec.candidate.tree_hash)
        if spec.reference is not None:
            hashes.add(spec.reference.tree_hash)
    return hashes


def project_blind_case(
    case: BenchmarkCase,
    *,
    project_root: Path,
    role: Literal["candidate", "reference"] = "candidate",
    freeze_rel: str = "cases/corpus_freeze.json",
    expected_freeze_hash: Sha256Hex | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> tuple[AgentCaseView, OpaqueRootView, BuildManifest, Path]:
    """Return an agent view and neutral handle, followed by a host-only manifest and root."""
    verified = verify_corpus_freeze(
        freeze_rel, project_root=project_root, expected_freeze_hash=expected_freeze_hash, caps=caps
    )
    info = verified[f"{case.split}_cases"].get(case.case_id)
    if info is None or info["case"] != case:
        raise IntegrityError("Case descriptor does not match the frozen corpus", stage="intake")
    intake = info["intake"]

    if role == "candidate":
        build_input: IntakeBuildInput = intake.candidate
        frozen_build = case.build_pair[0]
    elif role == "reference":
        if intake.reference is None:
            raise ContractValidationError(
                f"Case {case.case_id} has no reference build",
                stage="intake",
                code="invalid-input",
            )
        build_input = intake.reference
        frozen_build = case.build_pair[1]
    else:
        raise ValueError(f"Unsupported role: {role!r}")

    opaque_id = "opaque-build"
    opaque_ref, opaque_manifest, opaque_dir = resolve_build_ref(
        opaque_id,
        build_input,
        project_root=project_root,
        caps=caps,
    )
    if frozen_build is None or opaque_ref.tree_hash != frozen_build.tree_hash:
        raise IntegrityError("Selected build changed after freeze verification", stage="intake")
    opaque_view = OpaqueRootView(build_id=opaque_ref.id)
    agent_view = project_case_view(info["case_spec"], info["oracle"].expected)

    serialized_agent = canonical_json_str(agent_view)
    serialized_opaque = canonical_json_str(opaque_view)
    combined_lower = (serialized_agent + " " + serialized_opaque).lower()
    forbidden_tokens = [
        case.case_id.lower(),
        case.input_ref.lower(),
        case.oracle_ref.lower(),
        "fixtures/",
        "cases/",
        "oracle",
        "heldout",
        *(entry.path.lower() for entry in opaque_manifest.assets),
    ]
    if build_input.root:
        forbidden_tokens.append(build_input.root.lower())
    if intake.reference and intake.reference.root:
        forbidden_tokens.append(intake.reference.root.lower())
    for token in forbidden_tokens:
        if token in combined_lower:
            raise PolicyViolationError(
                f"Blind projection leaked forbidden token: {token}",
                stage="intake",
                code="scope-denied",
            )

    return agent_view, opaque_view, opaque_manifest, opaque_dir
