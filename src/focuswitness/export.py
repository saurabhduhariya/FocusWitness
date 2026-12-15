"""Render a provider-free pytest file from an immutable, grounded interaction."""

from __future__ import annotations

import ast
import inspect
from importlib.resources import files
from pprint import pformat
from string import Template

from focuswitness.config import DEFAULT_CAPS
from focuswitness.contracts import (
    _ASCII_WS_RE,
    ActionPlan,
    ConfirmedIntent,
    SemanticTarget,
    canonical_json_bytes,
    contains_delimited_subject,
    normalize_accessible_name,
    validate_action_plan,
    validate_model_json,
)
from focuswitness.errors import BrowserBoundaryError, ContractValidationError, PolicyViolationError
from focuswitness.keyboard import FOCUS_INDICATOR_JS, SETTLE_ELEMENT_JS, validate_prefix_actions
from focuswitness.observe import _DOM_VISIBLE_JS, _VISIBLE_DIALOG_META_JS
from focuswitness.replay import ValidatedReplay
from focuswitness.server import build_csp_header

_ALLOWED_IMPORTS = {
    ("os", None),
    ("re", None),
    ("time", None),
    ("collections.abc", "Collection"),
    ("urllib.parse", "urlsplit"),
    ("playwright.sync_api", "sync_playwright"),
}


def _target(target: SemanticTarget | None) -> tuple | None:
    if target is None:
        return None
    anchor = (target.anchor.kind, target.anchor.name) if target.anchor else None
    return (target.role, target.name, anchor)


def _literal_block(values: dict) -> str:
    return "\n".join(f"{name} = {pformat(value, width=92)}" for name, value in values.items())


def _verify_source(source: str) -> None:
    tree = ast.parse(source, filename="test_focus.py")
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update((alias.name, None) for alias in node.names if alias.asname is None)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise ValueError("Standalone test contains a relative import")
            imports.update(
                (node.module, alias.name) for alias in node.names if alias.asname is None
            )
        else:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in {"eval", "exec", "__import__"}:
                    raise ValueError("Standalone test contains dynamic execution")
            continue
        if node not in tree.body or any(alias.asname for alias in node.names):
            raise ValueError("Standalone test contains an unexpected import")
    if imports != _ALLOWED_IMPORTS:
        raise ValueError("Standalone test imports differ from the reviewed template")
    compile(tree, "test_focus.py", "exec")


def render(intent: ConfirmedIntent, validated_plan: ValidatedReplay) -> bytes:
    """Render the same reviewed source for identical canonical intent and plan."""
    if not isinstance(intent, ConfirmedIntent) or not isinstance(validated_plan, ValidatedReplay):
        raise ContractValidationError("Export requires a frozen intent and validated replay plan")
    if intent != validated_plan.intent or not isinstance(validated_plan.plan, ActionPlan):
        raise ContractValidationError("Export plan differs from the frozen intent")
    intent = validate_model_json(ConfirmedIntent, canonical_json_bytes(intent))
    plan = validate_model_json(ActionPlan, canonical_json_bytes(validated_plan.plan))
    validate_action_plan(plan, intent)
    try:
        validate_prefix_actions(
            (
                *plan.before,
                {"op": "key", "key": plan.activate},
                *plan.inside,
                {"op": "key", "key": plan.dismiss},
            ),
            activation_allowed=(plan.activate,),
            dismissal_allowed=(plan.dismiss,),
        )
    except (BrowserBoundaryError, PolicyViolationError) as exc:
        raise ContractValidationError("Export plan contains an unsupported keyboard path") from exc

    def navigation(actions):
        return tuple(
            (action.op, action.key if action.op == "key" else _target(action.target))
            for action in actions
        )

    scenario = _literal_block(
        {
            "TRIGGER": _target(plan.trigger),
            "DIALOG": plan.dialog_name,
            "SUBJECT_PROOF": plan.subject_proof,
            "BEFORE": navigation(plan.before),
            "ACTIVATE": plan.activate,
            "INSIDE": navigation(plan.inside),
            "DISMISS": plan.dismiss,
            "DISMISS_TARGET": _target(plan.dismiss_target),
            "ALTERNATIVE": _target(intent.expected.alternative),
            "REPORTED_WRONG": _target(intent.expected.reported_wrong),
        }
    )
    caps = DEFAULT_CAPS
    primitives = _literal_block(
        {
            "STATIC_CSP": build_csp_header(),
            "FOCUS_INDICATOR_JS": FOCUS_INDICATOR_JS,
            "SETTLE_JS": SETTLE_ELEMENT_JS,
            "DOM_VISIBLE_JS": _DOM_VISIBLE_JS,
            "VISIBLE_DIALOG_JS": _VISIBLE_DIALOG_META_JS,
            "STARTUP_MS": caps.startup_timeout_ms,
            "STAGE_MS": caps.stage_wait_ms,
            "PATH_MS": caps.path_wall_timeout_ms,
            "MAX_TABS": caps.max_tab_presses_per_macro,
            "MAX_KEYS": caps.max_physical_keys_per_prefix,
            "SETTLE_MS": caps.settle_window_ms,
            "SAMPLE_MS": caps.settle_sample_interval_ms,
            "STABLE_MS": caps.settle_stable_tail_ms,
            "MAX_AX_NODES": caps.max_ax_nodes,
            "MAX_ASSETS": caps.max_build_assets,
            "MAX_ASSET_BYTES": caps.max_build_bytes,
            "ASCII_WS_PATTERN": _ASCII_WS_RE.pattern,
        }
    )
    primitives += "\n_ASCII_WS_RE = re.compile(ASCII_WS_PATTERN)\n\n\n"
    primitives += inspect.getsource(normalize_accessible_name) + "\n\n"
    primitives += inspect.getsource(contains_delimited_subject).rstrip()

    template = files("focuswitness").joinpath("templates", "test_focus.py.tmpl")
    source = Template(template.read_text(encoding="utf-8")).substitute(
        scenario=scenario, primitives=primitives
    )
    _verify_source(source)
    return source.encode("utf-8")
