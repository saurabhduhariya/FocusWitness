"""Step 8.1 deterministic source generation and trusted template smoke checks."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from focuswitness.contracts import (
    ActionPlan,
    Anchor,
    CompiledNavigationAction,
    ConfirmedIntent,
    SemanticTarget,
    validate_model_json,
)
from focuswitness.errors import ContractValidationError
from focuswitness.export import render
from focuswitness.fixtures import snapshot
from focuswitness.replay import ValidatedReplay
from focuswitness.server import SnapshotHttpServer

ROOT = Path(__file__).resolve().parents[2]
RECEIPT = ROOT / "evidence/phase-7/step-7.2-report-to-replay.json"
EXPECTED_SOURCE = ROOT / "evidence/phase-8/step-8.2-test_focus.py.txt"


@pytest.fixture
def validated():
    receipt = json.loads(RECEIPT.read_bytes())
    intent = validate_model_json(ConfirmedIntent, json.dumps(receipt["confirmed_intent"]))
    plan = validate_model_json(ActionPlan, json.dumps(receipt["plan"]))
    return intent, ValidatedReplay(plan, intent)


def test_canonical_source_matches_review_fixture(validated):
    intent, replay = validated
    source = render(intent, replay)
    assert source == render(
        intent.model_copy(), ValidatedReplay(replay.plan.model_copy(), intent.model_copy())
    )
    assert source == EXPECTED_SOURCE.read_bytes()
    tree = ast.parse(source)
    assert {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} == {
        "collections.abc",
        "urllib.parse",
        "playwright.sync_api",
    }
    assert [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ] == ["test_focus_return"]
    assert (
        sum(
            isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and isinstance(node.exc.func, ast.Name)
            and node.exc.func.id == "FocusReturnMismatch"
            for node in ast.walk(tree)
        )
        == 1
    )
    assert b"fixtures/" not in source and b"openminion" not in source
    assert b"FOCUSWITNESS_BASE_URL" in source and b"chromium_sandbox=True" in source
    assert b".nth(" not in source
    assert replay.plan.intent_hash.encode() not in source
    assert intent.case_id.encode() not in source
    assert all(obs_id.encode() not in source for obs_id in replay.plan.evidence_ids)


def test_hostile_labels_remain_ast_literals(validated):
    original, replay = validated
    name = """Málaga {row} "open" \\ '); __import__("os").system("id"); #"""
    subject = Anchor(kind="row_header", name=name)
    expected = original.expected.model_copy(
        update={
            "subject": subject,
            "trigger_name": name,
            "dialog_name": name,
            "dismissal": "escape",
            "dismiss_name": None,
            "reported_wrong": None,
        }
    )
    intent = ConfirmedIntent.from_expected(
        case_id=original.case_id,
        expected=expected,
        actor=original.actor,
        approved_build_ids=original.approved_build_ids,
        provider_disclosure=original.provider_disclosure,
        issued_at=original.issued_at,
    )
    trigger = SemanticTarget(role="button", name=name, anchor=subject)
    plan = replay.plan.model_copy(
        update={
            "intent_hash": intent.intent_hash,
            "trigger": trigger,
            "dialog_name": name,
            "before": (replay.plan.before[0].model_copy(update={"target": trigger}),),
            "inside": (),
            "dismiss": "Escape",
            "dismiss_target": None,
        }
    )
    tree = ast.parse(render(intent, ValidatedReplay(plan, intent)))
    values = {
        node.targets[0].id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    assert ast.literal_eval(values["TRIGGER"]) == ("button", name, ("row_header", name))
    assert ast.literal_eval(values["DIALOG"]) == name
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "__import__"
        for node in ast.walk(tree)
    )


def test_unvalidated_or_mutated_contracts_are_rejected(validated):
    intent, replay = validated
    with pytest.raises(ContractValidationError):
        render(intent, replay.plan)
    with pytest.raises(ContractValidationError):
        render(intent.model_copy(update={"intent_hash": "0" * 64}), replay)
    with pytest.raises(ContractValidationError):
        render(
            intent, ValidatedReplay(replay.plan.model_copy(update={"activate": "Escape"}), intent)
        )
    with pytest.raises(ContractValidationError):
        render(
            intent,
            ValidatedReplay(replay.plan.model_copy(update={"inside": replay.plan.before}), intent),
        )


def test_export_lock_matches_pinned_linux_runtime_closure():
    packages = {
        item["name"]: item for item in tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    }
    roots = dict(
        line.split("==") for line in (ROOT / "requirements-export.in").read_text().splitlines()
    )
    assert set(roots) == {"pytest", "playwright"}
    pinned = {}
    for line in (ROOT / "requirements-export.lock").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        identity, *flags = line.split()
        name, version = identity.split("==")
        assert name not in pinned
        pinned[name] = version
        assert version == packages[name]["version"]
        assert flags and all(
            flag.removeprefix("--hash=") in {wheel["hash"] for wheel in packages[name]["wheels"]}
            for flag in flags
        )
    pending = list(roots)
    closure = set()
    while pending:
        name = pending.pop()
        if name not in closure:
            closure.add(name)
            pending.extend(item["name"] for item in packages[name].get("dependencies", ()))
    assert set(pinned) == closure
    assert all(pinned[name] == version for name, version in roots.items())


@pytest.mark.browser
@pytest.mark.parametrize(
    ("fixture", "returncode", "diagnostic"),
    [
        ("dev/reference", 0, "1 passed"),
        ("dev/candidate", 1, "FocusReturnMismatch"),
        ("controls/reordered-rows-reference", 0, "1 passed"),
        ("controls/pageerror", 1, "ReplayGuard"),
        ("controls/never-close", 1, "dialog-not-closed"),
        ("controls/removed-trigger", 1, "opener-removed"),
        ("controls/confirmed-alternative", 0, "1 passed"),
        ("heldout/h2-reference", 0, "1 passed"),
    ],
)
def test_rendered_file_uses_dynamic_keyboard_and_preserves_guards(
    validated, tmp_path, fixture, returncode, diagnostic
):
    intent, replay = validated
    if fixture in ("controls/confirmed-alternative", "heldout/h2-reference"):
        expected = intent.expected
        plan_updates = {}
        if fixture == "controls/confirmed-alternative":
            expected = expected.model_copy(
                update={
                    "dismissal": "escape",
                    "dismiss_name": None,
                    "reported_wrong": None,
                    "return_rule": "invoker_or_alternative",
                    "alternative": SemanticTarget(role="button", name="Add booking"),
                }
            )
            plan_updates = {"inside": (), "dismiss": "Escape", "dismiss_target": None}
        else:
            oracle = ROOT / "cases/oracle/h2-alt-dismiss.json"
            expected = type(expected).model_validate(json.loads(oracle.read_bytes())["expected"])
            trigger = SemanticTarget(
                role="button", name=expected.trigger_name, anchor=expected.subject
            )
            close = SemanticTarget(
                role="button",
                name="Close",
                anchor=Anchor(kind="dialog_name", name=expected.dialog_name),
            )
            plan_updates = {
                "trigger": trigger,
                "dialog_name": expected.dialog_name,
                "before": (CompiledNavigationAction(op="tab_until", target=trigger),),
                "inside": (CompiledNavigationAction(op="tab_until", target=close),),
                "dismiss_target": close,
            }
        intent = ConfirmedIntent.from_expected(
            case_id=intent.case_id,
            expected=expected,
            actor=intent.actor,
            approved_build_ids=intent.approved_build_ids,
            provider_disclosure=intent.provider_disclosure,
            issued_at=expected.confirmed_at,
        )
        replay = ValidatedReplay(
            replay.plan.model_copy(update=plan_updates | {"intent_hash": intent.intent_hash}),
            intent,
        )
    test_path = tmp_path / "test_focus.py"
    test_path.write_bytes(render(intent, replay))
    build = snapshot(ROOT / "fixtures" / fixture, build_id="smoke", project_root=ROOT)
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".ms-playwright"))
    with SnapshotHttpServer(build) as server:
        env = {
            "PATH": os.environ["PATH"],
            "PLAYWRIGHT_BROWSERS_PATH": "0" if browsers == "0" else str(Path(browsers).absolute()),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "FOCUSWITNESS_BASE_URL": server.entry_url,
        }
        python = os.environ.get("FOCUSWITNESS_EXPORT_PYTHON", sys.executable)
        result = subprocess.run(
            [python, "-I", "-m", "pytest", "-q", "--noconftest", str(test_path)],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    assert result.returncode == returncode, result.stdout + result.stderr
    assert diagnostic in result.stdout
    if returncode == 1 and diagnostic != "FocusReturnMismatch":
        assert "E   FocusReturnMismatch" not in result.stdout
