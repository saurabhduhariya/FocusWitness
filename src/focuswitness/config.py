"""Host-owned runtime caps, secret guards, SDK profile validation, and intake resolution."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Annotated, Any
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from focuswitness.contracts import (
    AgentCaseView,
    BuildAssetEntry,
    BuildManifest,
    BuildRef,
    CaseIntake,
    CaseSpec,
    ExpectedBehavior,
    IdentifierName,
    IntakeBuildInput,
    PosInt,
    RelativeAssetPath,
    Sha256Hex,
    ShortText,
    Slug,
    compute_build_tree_hash,
    parse_strict_json,
    sha256_bytes,
    sha256_canonical,
    validate_model_json,
)
from focuswitness.errors import (
    ContractValidationError,
    IntakeError,
    PolicyViolationError,
    SecretDetectedError,
)

GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

GROQ_PRIMARY_MODEL = "openai/gpt-oss-120b"
GROQ_FALLBACK_MODEL = "qwen/qwen3.8-27b"
GROQ_TERTIARY_MODEL = "openai/gpt-oss-20b"
GROQ_MODEL_ORDER = (GROQ_PRIMARY_MODEL, GROQ_FALLBACK_MODEL, GROQ_TERTIARY_MODEL)


def model_order_allowed(model_id: str, models: tuple[str, ...]) -> bool:
    return models == (model_id,) or (
        model_id == GROQ_PRIMARY_MODEL
        and 1 < len(models) <= len(GROQ_MODEL_ORDER)
        and models == GROQ_MODEL_ORDER[: len(models)]
    )


_HOST_CAP_CEILINGS: dict[str, int] = {
    "startup_timeout_ms": 5_000,
    "stage_wait_ms": 2_000,
    "path_wall_timeout_ms": 10_000,
    "max_physical_keys_per_prefix": 24,
    "max_logical_ops": 12,
    "max_tab_presses_per_macro": 12,
    "total_investigation_timeout_s": 180,
    "max_tool_calls": 8,
    "max_try_path_calls": 4,
    "max_cumulative_physical_keys": 96,
    "offline_check_timeout_s": 30,
    "settle_window_ms": 200,
    "settle_sample_interval_ms": 50,
    "settle_stable_tail_ms": 100,
    "max_controls_per_page": 4,
    "max_tool_payload_bytes": 960,
    "max_eligible_controls": 32,
    "max_private_observation_bytes": 65_536,
    "max_build_assets": 100,
    "max_build_bytes": 10 * 1024 * 1024,
    "max_json_bytes": 65_536,
    "max_json_depth": 12,
    "max_ax_nodes": 2_000,
    "export_trials_per_build": 3,
    "approval_ttl_seconds": 300,
}


class RuntimeCaps(BaseModel):
    """Host-owned immutable runtime ceilings (operator-only tightening)."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        validate_default=True,
    )

    startup_timeout_ms: Annotated[StrictInt, Field(ge=1)] = 5_000
    stage_wait_ms: Annotated[StrictInt, Field(ge=1)] = 2_000
    path_wall_timeout_ms: Annotated[StrictInt, Field(ge=1)] = 10_000
    max_physical_keys_per_prefix: Annotated[StrictInt, Field(ge=1)] = 24
    max_logical_ops: Annotated[StrictInt, Field(ge=1)] = 12
    max_tab_presses_per_macro: Annotated[StrictInt, Field(ge=1)] = 12
    total_investigation_timeout_s: Annotated[StrictInt, Field(ge=1)] = 180
    max_tool_calls: Annotated[StrictInt, Field(ge=1)] = 8
    max_try_path_calls: Annotated[StrictInt, Field(ge=1)] = 4
    max_cumulative_physical_keys: Annotated[StrictInt, Field(ge=1)] = 96
    offline_check_timeout_s: Annotated[StrictInt, Field(ge=1)] = 30
    settle_window_ms: Annotated[StrictInt, Field(ge=1)] = 200
    settle_sample_interval_ms: Annotated[StrictInt, Field(ge=1)] = 50
    settle_stable_tail_ms: Annotated[StrictInt, Field(ge=1)] = 100
    max_controls_per_page: Annotated[StrictInt, Field(ge=1)] = 4
    max_tool_payload_bytes: Annotated[StrictInt, Field(ge=1)] = 960
    max_eligible_controls: Annotated[StrictInt, Field(ge=1)] = 32
    max_private_observation_bytes: Annotated[StrictInt, Field(ge=1)] = 65_536
    max_build_assets: Annotated[StrictInt, Field(ge=1)] = 100
    max_build_bytes: Annotated[StrictInt, Field(ge=1)] = 10 * 1024 * 1024
    max_json_bytes: Annotated[StrictInt, Field(ge=1)] = 65_536
    max_json_depth: Annotated[StrictInt, Field(ge=1)] = 12
    max_ax_nodes: Annotated[StrictInt, Field(ge=1)] = 2_000
    export_trials_per_build: Annotated[StrictInt, Field(ge=1)] = 3
    approval_ttl_seconds: Annotated[StrictInt, Field(ge=1)] = 300

    @model_validator(mode="after")
    def _validate_ceilings_and_relations(self) -> RuntimeCaps:
        for field_name, ceiling in _HOST_CAP_CEILINGS.items():
            val = getattr(self, field_name)
            if val > ceiling:
                raise PolicyViolationError(
                    f"Runtime cap '{field_name}' cannot exceed host ceiling {ceiling}",
                    stage="intake",
                    code="scope-denied",
                )
        if self.settle_stable_tail_ms > self.settle_window_ms:
            raise PolicyViolationError(
                "settle_stable_tail_ms must be <= settle_window_ms",
                stage="intake",
                code="scope-denied",
            )
        if self.settle_sample_interval_ms > self.settle_stable_tail_ms:
            raise PolicyViolationError(
                "settle_sample_interval_ms must be <= settle_stable_tail_ms",
                stage="intake",
                code="scope-denied",
            )
        if self.max_try_path_calls > self.max_tool_calls:
            raise PolicyViolationError(
                "max_try_path_calls must be <= max_tool_calls",
                stage="intake",
                code="scope-denied",
            )
        if not (
            self.max_logical_ops
            <= self.max_physical_keys_per_prefix
            <= self.max_cumulative_physical_keys
        ):
            raise PolicyViolationError(
                "max_logical_ops <= max_physical_keys_per_prefix <= max_cumulative_physical_keys required",
                stage="intake",
                code="scope-denied",
            )
        return self

    def tighten(self, **overrides: int) -> RuntimeCaps:
        """Return a new RuntimeCaps instance with strictly tightened (lower or equal) values."""
        current = self.model_dump()
        for key, new_val in overrides.items():
            if key not in _HOST_CAP_CEILINGS:
                raise ContractValidationError(
                    f"Unknown RuntimeCaps field: {key}",
                    stage="intake",
                    code="invalid-input",
                )
            if type(new_val) is not int:
                raise ContractValidationError(
                    f"RuntimeCaps field '{key}' must be an int",
                    stage="intake",
                    code="invalid-input",
                )
            if new_val > current[key]:
                raise PolicyViolationError(
                    f"Cannot raise RuntimeCaps field '{key}' above current limit {current[key]}",
                    stage="intake",
                    code="scope-denied",
                )
            current[key] = new_val
        try:
            return RuntimeCaps.model_validate(current, strict=True)
        except ValidationError as exc:
            raise ContractValidationError(
                f"Invalid RuntimeCaps override: {exc.errors()[0]['msg']}",
                stage="intake",
                code="invalid-input",
            ) from exc


DEFAULT_CAPS = RuntimeCaps()

_DISALLOWED_SECRET_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "secret",
        "secret_key",
        "access_token",
        "refresh_token",
        "private_key",
        "authorization",
        "password",
        "passwd",
        "groq_api_key",
        "gemini_api_key",
        "openai_api_key",
    }
)

_SECRET_STRING_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9])(?:gsk_|sk-)[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9])AIza[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{10,}", re.IGNORECASE),
    re.compile(r"(?:GROQ_API_KEY|OPENAI_API_KEY|GEMINI_API_KEY)\s*=", re.IGNORECASE),
    re.compile(r"https?://[^/\s:@]+:[^@\s]+@", re.IGNORECASE),
)


def assert_no_secrets(payload: Any, *, context: str = "input", max_depth: int = 32) -> None:
    """Recursively scan parsed input/profile payloads for credential keys or secret tokens."""

    def _scan(node: Any, depth: int) -> None:
        if depth > max_depth:
            raise ContractValidationError(
                f"Payload depth exceeds {max_depth} during secret scan",
                stage="intake",
                code="invalid-input",
            )
        if isinstance(node, dict):
            for key, value in node.items():
                if not isinstance(key, str):
                    raise ContractValidationError(
                        "Object keys must be strings",
                        stage="intake",
                        code="invalid-input",
                    )
                norm_key = key.strip().lower()
                if norm_key in _DISALLOWED_SECRET_KEYS:
                    raise SecretDetectedError(
                        f"Disallowed credential field detected in {context}",
                        stage="intake",
                    )
                if norm_key == "provider_config_overrides" and isinstance(value, dict):
                    for sub_key, sub_val in value.items():
                        if isinstance(sub_key, str) and sub_key.strip().lower() == "api_key":
                            if sub_val not in (None, ""):
                                raise SecretDetectedError(
                                    f"Disallowed credential override detected in {context}",
                                    stage="intake",
                                )
                _scan(key, depth + 1)
                _scan(value, depth + 1)
        elif isinstance(node, (list, tuple)):
            for item in node:
                _scan(item, depth + 1)
        elif isinstance(node, str):
            for pattern in _SECRET_STRING_PATTERNS:
                if pattern.search(node):
                    raise SecretDetectedError(
                        f"Credential-shaped token detected in {context}",
                        stage="intake",
                    )

    _scan(payload, 0)


class SdkProfileSummary(BaseModel):
    """Sanitized host summary of an OpenMinion SDK profile JSON file."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        validate_default=True,
    )

    default_agent: IdentifierName
    provider_id: IdentifierName
    model_id: ShortText
    api_key_env: IdentifierName | None = None
    base_url: str | None = None
    tool_call_strategy: IdentifierName | None = None
    timeout_seconds: PosInt | None = None
    profile_hash: Sha256Hex


def validate_sdk_profile_file(path: Path) -> SdkProfileSummary:
    """Read, strictly validate, and summarize an SDK profile JSON without importing openminion."""
    if not isinstance(path, Path):
        raise TypeError("path must be a pathlib.Path")
    if not path.is_file():
        raise IntakeError(f"SDK profile file not found: {path.name}", stage="intake")

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise IntakeError(f"Unable to read SDK profile file: {path.name}", stage="intake") from exc

    parsed = parse_strict_json(raw, max_bytes=DEFAULT_CAPS.max_json_bytes, max_depth=12)
    if not isinstance(parsed, dict):
        raise ContractValidationError(
            "SDK profile JSON must be a top-level object",
            stage="intake",
            code="invalid-input",
        )

    assert_no_secrets(parsed, context="sdk_profile")

    if "enabled_plugins" in parsed and parsed["enabled_plugins"] != []:
        raise PolicyViolationError(
            "SDK profile must have enabled_plugins == []",
            stage="intake",
            code="scope-denied",
        )

    runtime = parsed.get("runtime")
    if runtime is not None:
        if not isinstance(runtime, dict):
            raise ContractValidationError(
                "SDK profile 'runtime' section must be an object",
                stage="intake",
                code="invalid-input",
            )
        for flag in ("daemon_auto_start", "debug_enabled", "memory_enabled"):
            if flag in runtime and runtime[flag] is not False:
                raise PolicyViolationError(
                    f"SDK profile runtime.{flag} must be false",
                    stage="intake",
                    code="scope-denied",
                )
        tool_selection = runtime.get("tool_selection")
        if tool_selection is not None:
            if not isinstance(tool_selection, dict):
                raise ContractValidationError(
                    "SDK profile runtime.tool_selection must be an object",
                    stage="intake",
                    code="invalid-input",
                )
            if (
                "allow_runtime_direct_fallback" in tool_selection
                and tool_selection["allow_runtime_direct_fallback"] is not False
            ):
                raise PolicyViolationError(
                    "SDK profile runtime.tool_selection.allow_runtime_direct_fallback must be false",
                    stage="intake",
                    code="scope-denied",
                )

    default_agent = parsed.get("default_agent")
    agents = parsed.get("agents")
    providers = parsed.get("providers")
    if (
        not isinstance(default_agent, str)
        or not isinstance(agents, dict)
        or not isinstance(providers, dict)
    ):
        raise ContractValidationError(
            "SDK profile must define default_agent, agents, and providers",
            stage="intake",
            code="invalid-input",
        )
    agent_cfg = agents.get(default_agent)
    if not isinstance(agent_cfg, dict):
        raise ContractValidationError(
            "SDK profile default_agent missing from agents map",
            stage="intake",
            code="invalid-input",
        )
    provider_id = agent_cfg.get("provider")
    if not isinstance(provider_id, str):
        raise ContractValidationError(
            "SDK profile agent must specify provider",
            stage="intake",
            code="invalid-input",
        )
    prov_cfg = providers.get(provider_id)
    if not isinstance(prov_cfg, dict):
        raise ContractValidationError(
            "SDK profile provider missing from providers map",
            stage="intake",
            code="invalid-input",
        )

    model_id = prov_cfg.get("model")
    if not isinstance(model_id, str):
        raise ContractValidationError(
            "SDK profile provider must specify model",
            stage="intake",
            code="invalid-input",
        )

    api_key_env = prov_cfg.get("api_key_env")
    if api_key_env is None and isinstance(agent_cfg.get("model_connections"), dict):
        conn = agent_cfg["model_connections"].get(provider_id)
        if isinstance(conn, dict) and isinstance(conn.get("provider_config_overrides"), dict):
            api_key_env = conn["provider_config_overrides"].get("api_key_env")

    if provider_id == "gemini" and (
        model_id != GEMINI_MODEL
        or api_key_env != "GEMINI_API_KEY"
        or prov_cfg.get("base_url") != GEMINI_BASE_URL
        or prov_cfg.get("tool_call_strategy") != "native"
    ):
        raise PolicyViolationError("Gemini profile is outside approved scope", stage="intake")

    try:
        return SdkProfileSummary(
            default_agent=default_agent,
            provider_id=provider_id,
            model_id=model_id,
            api_key_env=api_key_env,
            base_url=prov_cfg.get("base_url"),
            tool_call_strategy=prov_cfg.get("tool_call_strategy"),
            timeout_seconds=prov_cfg.get("timeout_seconds"),
            profile_hash=sha256_canonical(parsed),
        )
    except ValidationError as exc:
        raise ContractValidationError(
            f"Invalid SDK profile metadata: {exc.errors()[0]['msg']}",
            stage="intake",
            code="invalid-input",
        ) from exc


def load_case_intake(
    raw: bytes | str | Path,
    *,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> CaseIntake:
    """Strictly parse and validate an on-disk or in-memory CaseIntake without secrets."""
    if isinstance(raw, Path):
        if not raw.is_file():
            raise IntakeError(f"Case intake file not found: {raw.name}", stage="intake")
        try:
            with raw.open("rb") as fh:
                data: bytes | str = fh.read(caps.max_json_bytes + 1)
        except OSError as exc:
            raise IntakeError(
                f"Unable to read case intake file: {raw.name}", stage="intake"
            ) from exc
        if len(data) > caps.max_json_bytes:
            raise ContractValidationError(
                f"Case intake exceeds {caps.max_json_bytes} bytes",
                stage="intake",
                code="invalid-input",
            )
    else:
        data = raw

    parsed = parse_strict_json(data, max_bytes=caps.max_json_bytes, max_depth=caps.max_json_depth)
    if not isinstance(parsed, dict):
        raise ContractValidationError(
            "Case intake JSON must be a top-level object",
            stage="intake",
            code="invalid-input",
        )
    assert_no_secrets(parsed, context="case_intake")
    return validate_model_json(
        CaseIntake,
        data,
        max_bytes=caps.max_json_bytes,
        max_depth=caps.max_json_depth,
    )


_ALLOWED_STATIC_MIME: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
}

_SLUG_ADAPTER = TypeAdapter(Slug)
_REL_PATH_ADAPTER = TypeAdapter(RelativeAssetPath)


def _resolve_local_build_dir(raw_root: str, project_root: Path) -> Path:
    if not project_root.is_dir():
        raise IntakeError("project_root must be an existing directory", stage="intake")

    proj_resolved = project_root.resolve(strict=True)
    root_path = Path(raw_root)

    if root_path.is_absolute():
        try:
            rel_parts = root_path.relative_to(project_root).parts
            walk_base = project_root
        except ValueError:
            try:
                rel_parts = root_path.relative_to(proj_resolved).parts
                walk_base = proj_resolved
            except ValueError as exc:
                raise PolicyViolationError(
                    "Build root escapes authorized project_root",
                    stage="intake",
                    code="scope-denied",
                ) from exc
    else:
        posix_parts = PurePosixPath(raw_root).parts
        if any(part == ".." for part in posix_parts):
            raise PolicyViolationError(
                "Build root must not contain '..' traversal",
                stage="intake",
                code="scope-denied",
            )
        rel_parts = posix_parts
        walk_base = project_root

    cur = walk_base
    for part in rel_parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise PolicyViolationError(
                "Build root must not contain '..' traversal",
                stage="intake",
                code="scope-denied",
            )
        if part.startswith("."):
            raise PolicyViolationError(
                "Hidden directory segments are not permitted in build root",
                stage="intake",
                code="scope-denied",
            )
        cur = cur / part
        if cur.is_symlink():
            raise PolicyViolationError(
                "Symlinks are not permitted in build root path",
                stage="intake",
                code="scope-denied",
            )
        if not cur.resolve(strict=False).is_relative_to(proj_resolved):
            raise PolicyViolationError(
                "Build root escapes authorized project_root",
                stage="intake",
                code="scope-denied",
            )

    if not cur.exists() or not cur.is_dir():
        raise IntakeError("Build root directory does not exist", stage="intake")
    return cur


def _resolve_url_build_dir(raw_url: str, registered_urls: Mapping[str, Path] | None) -> Path:
    parsed = urlsplit(raw_url)
    if parsed.path not in ("", "/"):
        raise PolicyViolationError(
            "Registered build URL must specify origin only without subpaths",
            stage="intake",
            code="scope-denied",
        )
    hostname = parsed.hostname
    port = parsed.port
    if hostname not in {"127.0.0.1", "::1"} or port is None:
        raise PolicyViolationError(
            "Build URL must use literal loopback origin and explicit port",
            stage="intake",
            code="scope-denied",
        )
    host_fmt = "[::1]" if hostname == "::1" else hostname
    origin = f"http://{host_fmt}:{port}"
    registry = registered_urls or {}
    mapped = registry.get(origin)
    if mapped is None:
        raise PolicyViolationError(
            "Build URL is not registered in host registry",
            stage="intake",
            code="scope-denied",
        )
    if mapped.is_symlink() or not mapped.is_dir():
        raise IntakeError("Registered build directory is invalid", stage="intake")
    return mapped


def resolve_build_ref(
    build_id: str,
    build_input: IntakeBuildInput,
    *,
    project_root: Path,
    registered_urls: Mapping[str, Path] | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> tuple[BuildRef, BuildManifest, Path]:
    """Validate and inventory an authorized static build root or registered URL."""
    try:
        validated_id = _SLUG_ADAPTER.validate_python(build_id, strict=True)
    except ValidationError as exc:
        raise ContractValidationError(
            f"Invalid build_id: {exc.errors()[0]['msg']}",
            stage="intake",
            code="invalid-input",
        ) from exc

    if build_input.root is not None:
        build_dir = _resolve_local_build_dir(build_input.root, project_root)
    else:
        assert build_input.url is not None
        build_dir = _resolve_url_build_dir(build_input.url, registered_urls)

    entries: list[BuildAssetEntry] = []
    total_bytes = 0
    stack: list[Path] = [build_dir]

    while stack:
        current_dir = stack.pop()
        try:
            children = sorted(current_dir.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise IntakeError("Failed to list build directory", stage="intake") from exc

        for child in children:
            if child.is_symlink():
                raise PolicyViolationError(
                    "Symlinks are not permitted inside build directory",
                    stage="intake",
                    code="scope-denied",
                )
            if child.name.startswith("."):
                raise PolicyViolationError(
                    "Hidden files or directories are not permitted inside build directory",
                    stage="intake",
                    code="scope-denied",
                )
            if child.is_dir():
                stack.append(child)
                continue
            if not child.is_file():
                raise PolicyViolationError(
                    "Only regular files are permitted inside build directory",
                    stage="intake",
                    code="scope-denied",
                )

            rel_posix = child.relative_to(build_dir).as_posix()
            try:
                _REL_PATH_ADAPTER.validate_python(rel_posix, strict=True)
            except ValidationError as exc:
                raise PolicyViolationError(
                    f"Disallowed asset relative path: {rel_posix}",
                    stage="intake",
                    code="scope-denied",
                ) from exc

            suffix = child.suffix.lower()
            mime = _ALLOWED_STATIC_MIME.get(suffix)
            if mime is None:
                raise PolicyViolationError(
                    f"Disallowed static asset type: {suffix or '(none)'}",
                    stage="intake",
                    code="scope-denied",
                )

            if len(entries) + 1 > caps.max_build_assets:
                raise PolicyViolationError(
                    f"Build asset count exceeds maximum of {caps.max_build_assets}",
                    stage="intake",
                    code="scope-denied",
                )

            try:
                file_bytes = child.read_bytes()
            except OSError as exc:
                raise IntakeError(f"Failed to read asset {rel_posix}", stage="intake") from exc

            size = len(file_bytes)
            total_bytes += size
            if total_bytes > caps.max_build_bytes:
                raise PolicyViolationError(
                    f"Total build size exceeds maximum of {caps.max_build_bytes} bytes",
                    stage="intake",
                    code="scope-denied",
                )

            entries.append(
                BuildAssetEntry(
                    path=rel_posix,
                    mime=mime,
                    size=size,
                    sha256=sha256_bytes(file_bytes),
                )
            )

    if not entries:
        raise IntakeError("Build directory contains no static assets", stage="intake")

    entries.sort(key=lambda item: item.path)
    asset_tuple = tuple(entries)

    if build_input.entry not in {item.path for item in asset_tuple}:
        raise IntakeError(
            f"Entry asset '{build_input.entry}' not found in build directory",
            stage="intake",
        )

    tree_hash = compute_build_tree_hash(asset_tuple, build_input.entry)
    manifest = BuildManifest(
        build_id=validated_id,
        entry=build_input.entry,
        assets=asset_tuple,
        tree_hash=tree_hash,
    )
    build_ref = BuildRef(
        id=validated_id,
        tree_hash=tree_hash,
        entry=build_input.entry,
        asset_count=len(asset_tuple),
    )
    return build_ref, manifest, build_dir


def load_case_spec(
    raw: bytes | str | Path,
    *,
    project_root: Path,
    registered_urls: Mapping[str, Path] | None = None,
    caps: RuntimeCaps = DEFAULT_CAPS,
) -> tuple[CaseSpec, BuildManifest, BuildManifest | None]:
    """Load CaseIntake, resolve candidate and optional reference builds, and return CaseSpec."""
    intake = load_case_intake(raw, caps=caps)
    prefix = intake.case_id[:58]
    cand_id = f"{prefix}-cand"
    cand_ref, cand_manifest, _ = resolve_build_ref(
        cand_id,
        intake.candidate,
        project_root=project_root,
        registered_urls=registered_urls,
        caps=caps,
    )

    ref_ref: BuildRef | None = None
    ref_manifest: BuildManifest | None = None
    if intake.reference is not None:
        ref_id = f"{prefix}-ref"
        ref_ref, ref_manifest, _ = resolve_build_ref(
            ref_id,
            intake.reference,
            project_root=project_root,
            registered_urls=registered_urls,
            caps=caps,
        )

    case_spec = CaseSpec(
        case_id=intake.case_id,
        report=intake.report,
        candidate=cand_ref,
        reference=ref_ref,
        parent_run=intake.parent_run,
        locale=intake.locale,
    )
    return case_spec, cand_manifest, ref_manifest


def project_case_view(case: CaseSpec, expected: ExpectedBehavior) -> AgentCaseView:
    """Project only agent-safe fields (report, locale, expected) into AgentCaseView."""
    return AgentCaseView(
        report=case.report,
        locale=case.locale,
        expected=expected,
    )
