"""Unit tests for Phase 3 Step 3.2 (sealed dev/heldout corpus freeze & blind projection)."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from focuswitness.config import load_case_spec
from focuswitness.contracts import (
    canonical_json_str,
    compute_intent_hash,
    validate_model_json,
)
from focuswitness.corpus import (
    CORPUS_SEED,
    EXPECTED_DEV_CASE_COUNT,
    EXPECTED_HELDOUT_CASE_COUNT,
    CorpusFreezeManifest,
    CorpusOracleRecord,
    SplitManifest,
    compute_corpus_freeze_hash,
    compute_grammar_hash,
    compute_split_manifest_hash,
    project_blind_case,
    verify_corpus_freeze,
    verify_split_manifest,
)
from focuswitness.errors import ContractValidationError, IntegrityError, PolicyViolationError

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_ROOT = REPO_ROOT / "src" / "focuswitness"
FAULT_MARKERS = (
    "buggy",
    "candidate",
    "reference",
    "wrong",
    "fault",
    "broken",
    "oracle",
    "data-test",
)


def _copy_corpus_tree(tmp_path: Path) -> Path:
    shutil.copytree(REPO_ROOT / "fixtures", tmp_path / "fixtures")
    shutil.copytree(REPO_ROOT / "cases", tmp_path / "cases")
    return tmp_path


def _reseal_split(root: Path, split: str, *, cases=None, digests=None) -> None:
    path = root / f"cases/{split}/manifest.json"
    manifest = validate_model_json(SplitManifest, path.read_bytes())
    cases = manifest.cases if cases is None else cases
    digests = manifest.digests if digests is None else digests
    updated = manifest.model_copy(
        update={
            "cases": cases,
            "digests": digests,
            "manifest_hash": compute_split_manifest_hash(
                manifest.split,
                manifest.seed,
                manifest.grammar_hash,
                manifest.frozen_at,
                cases,
                digests,
            ),
        }
    )
    encoded = (canonical_json_str(updated) + "\n").encode()
    path.write_bytes(encoded)
    path = root / "cases/corpus_freeze.json"
    freeze = validate_model_json(CorpusFreezeManifest, path.read_bytes()).model_copy(
        update={f"{split}_manifest_sha256": hashlib.sha256(encoded).hexdigest()}
    )
    body = {
        name: getattr(freeze, name)
        for name in type(freeze).model_fields
        if name not in {"schema_version", "freeze_hash"}
    }
    resealed = freeze.model_copy(update={"freeze_hash": compute_corpus_freeze_hash(**body)})
    path.write_text(canonical_json_str(resealed) + "\n", encoding="utf-8")


@pytest.mark.unit
def test_corpus_module_imports_zero_sdk_or_playwright() -> None:
    path = PKG_ROOT / "corpus.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    forbidden_roots = {"openminion", "playwright"}
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] in forbidden_roots:
                    found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".", 1)[0] in forbidden_roots:
                found.append(node.module)
    assert found == []

    code = (
        "import json, sys; "
        "import focuswitness.corpus; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == []


@pytest.mark.unit
def test_sealed_corpus_verifies_cardinality_disjointness_and_exposure() -> None:
    verified = verify_corpus_freeze("cases/corpus_freeze.json", project_root=REPO_ROOT)
    freeze: CorpusFreezeManifest = verified["freeze"]
    dev_manifest: SplitManifest = verified["dev_manifest"]
    heldout_manifest: SplitManifest = verified["heldout_manifest"]
    dev_cases = verified["dev_cases"]
    heldout_cases = verified["heldout_cases"]

    assert freeze.seed == CORPUS_SEED == 17
    assert freeze.grammar_hash == compute_grammar_hash()
    assert freeze.exposure.solo_authored is True
    assert freeze.exposure.heldout_from_tuning is True
    assert freeze.exposure.independently_authored is False

    assert len(dev_manifest.cases) == EXPECTED_DEV_CASE_COUNT == 2
    assert len(heldout_manifest.cases) == EXPECTED_HELDOUT_CASE_COUNT == 6

    assert set(dev_cases) == {"dev-01", "dev-02"}
    assert set(heldout_cases) == {
        "h1-wrong-row",
        "h2-alt-dismiss",
        "h3-group-context",
        "h4-clean-crowded",
        "h5-ambiguous-dup",
        "h6-unreachable",
    }

    # Verify expected heldout verdicts cover H1..H6
    heldout_verdicts = {cid: info["oracle"].expected_verdict for cid, info in heldout_cases.items()}
    assert heldout_verdicts == {
        "h1-wrong-row": "WITNESSED",
        "h2-alt-dismiss": "WITNESSED",
        "h3-group-context": "WITNESSED",
        "h4-clean-crowded": "NO_MISMATCH",
        "h5-ambiguous-dup": "NEEDS_CLARIFICATION",
        "h6-unreachable": "INCONCLUSIVE",
    }

    # Split disjointness across IDs, paths, and asset tree_hashes
    assert set(dev_cases).isdisjoint(heldout_cases)
    dev_roots = {
        info["intake"].candidate.root
        for info in dev_cases.values()
        if info["intake"].candidate.root
    } | {
        info["intake"].reference.root
        for info in dev_cases.values()
        if info["intake"].reference and info["intake"].reference.root
    }
    heldout_roots = {
        info["intake"].candidate.root
        for info in heldout_cases.values()
        if info["intake"].candidate.root
    } | {
        info["intake"].reference.root
        for info in heldout_cases.values()
        if info["intake"].reference and info["intake"].reference.root
    }
    assert dev_roots.isdisjoint(heldout_roots)

    dev_hashes = {info["case_spec"].candidate.tree_hash for info in dev_cases.values()} | {
        info["case_spec"].reference.tree_hash
        for info in dev_cases.values()
        if info["case_spec"].reference
    }
    heldout_hashes = {info["case_spec"].candidate.tree_hash for info in heldout_cases.values()} | {
        info["case_spec"].reference.tree_hash
        for info in heldout_cases.values()
        if info["case_spec"].reference
    }
    assert dev_hashes.isdisjoint(heldout_hashes)

    # Every case has distinct candidate vs reference builds
    for info in (*dev_cases.values(), *heldout_cases.values()):
        spec = info["case_spec"]
        assert spec.reference is not None
        assert spec.candidate.id != spec.reference.id
        assert spec.candidate.tree_hash != spec.reference.tree_hash


@pytest.mark.unit
def test_heldout_fixtures_contain_no_fault_markers_and_match_hand_truth() -> None:
    heldout_dir = REPO_ROOT / "fixtures" / "heldout"
    for build_dir in sorted(heldout_dir.iterdir()):
        assert build_dir.is_dir()
        files = sorted(p.relative_to(build_dir).as_posix() for p in build_dir.rglob("*"))
        assert files == ["app.js", "index.html", "styles.css"]
        for fname in files:
            raw = (build_dir / fname).read_text(encoding="utf-8")
            scrubbed = re.sub(r"preventDefault", "", raw, flags=re.IGNORECASE)
            lowered = scrubbed.lower()
            for marker in FAULT_MARKERS:
                assert marker not in lowered, f"Fault marker {marker!r} in {build_dir.name}/{fname}"

    receipt_path = REPO_ROOT / "evidence" / "fixtures" / "step-3.2-corpus-truth.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    freeze = json.loads((REPO_ROOT / "cases" / "corpus_freeze.json").read_text(encoding="utf-8"))
    history = REPO_ROOT / "evidence/phase-11/corpus-v1"
    previous = json.loads((history / "freeze.json").read_bytes())
    assert receipt["freeze_hash"] == previous["freeze_hash"]
    assert receipt["grammar_hash"] == previous["grammar_hash"]
    assert freeze["corpus_version"] == "corpus-v2"
    for split in ("dev", "heldout"):
        original = (history / f"{split}.json").read_bytes()
        current = (REPO_ROOT / "cases" / split / "manifest.json").read_bytes()
        assert hashlib.sha256(original).hexdigest() == previous[f"{split}_manifest_sha256"]
        historic_parts = validate_model_json(SplitManifest, original)
        current_parts = validate_model_json(SplitManifest, current)
        assert current_parts.cases == historic_parts.cases
        assert current_parts.digests == historic_parts.digests
    assert receipt["seed"] == freeze["seed"]
    assert len(receipt["cases"]) == 8

    verified = verify_corpus_freeze("cases/corpus_freeze.json", project_root=REPO_ROOT)
    all_oracles = {
        **{k: v["oracle"] for k, v in verified["dev_cases"].items()},
        **{k: v["oracle"] for k, v in verified["heldout_cases"].items()},
    }
    for row in receipt["cases"]:
        oracle = all_oracles[row["case_id"]]
        assert row["split"] == oracle.split
        assert row["candidate"]["status"] == oracle.expected_candidate_status
        assert oracle.expected_failed_stage == (
            None if row["candidate"]["status"] == "PASS" else row["candidate"]["stage"]
        )
        assert row["reference"]["status"] == oracle.expected_reference_status
    assert {row["case_id"] for row in receipt["cases"]} == set(all_oracles)


@pytest.mark.unit
def test_opaque_blind_projection_serves_single_root_without_leaking_labels() -> None:
    verified = verify_corpus_freeze("cases/corpus_freeze.json", project_root=REPO_ROOT)
    for split_key in ("dev_manifest", "heldout_manifest"):
        manifest: SplitManifest = verified[split_key]
        cases_info = (
            verified["dev_cases"] if split_key == "dev_manifest" else verified["heldout_cases"]
        )
        for case in manifest.cases:
            oracle = cases_info[case.case_id]["oracle"]
            expected_intent_hash = compute_intent_hash(oracle.expected)

            for role, expected_ref in (
                ("candidate", case.build_pair[0]),
                ("reference", case.build_pair[1]),
            ):
                assert expected_ref is not None
                agent_view, opaque_view, build_manifest, asset_root = project_blind_case(
                    case,
                    project_root=REPO_ROOT,
                    role=role,
                )
                assert opaque_view.model_dump() == {"build_id": "opaque-build"}
                assert build_manifest.build_id == "opaque-build"
                assert build_manifest.tree_hash == expected_ref.tree_hash
                assert build_manifest.entry == expected_ref.entry
                assert len(build_manifest.assets) == expected_ref.asset_count
                selected = getattr(cases_info[case.case_id]["intake"], role)
                assert asset_root == (REPO_ROOT / selected.root).resolve()
                assert compute_intent_hash(agent_view.expected) == expected_intent_hash

                serialized = (
                    canonical_json_str(agent_view) + " " + canonical_json_str(opaque_view)
                ).lower()
                for forbidden in (
                    case.case_id,
                    case.input_ref,
                    case.oracle_ref,
                    "fixtures/",
                    "cases/",
                    "oracle",
                    "heldout",
                    "candidate",
                    "reference",
                    oracle.expected_verdict.lower(),
                    expected_ref.tree_hash,
                    *(asset.path for asset in build_manifest.assets),
                ):
                    assert forbidden not in serialized


@pytest.mark.unit
def test_tampering_asset_input_oracle_swap_or_grammar_invalidates_freeze(tmp_path: Path) -> None:
    # 1. Asset byte change invalidates freeze
    t1 = _copy_corpus_tree(tmp_path / "t1")
    js_path = t1 / "fixtures/heldout/h1-candidate/app.js"
    js_path.write_text(js_path.read_text(encoding="utf-8") + "\n// tweak\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        verify_corpus_freeze("cases/corpus_freeze.json", project_root=t1)

    # 2. Case report change invalidates freeze
    t2 = _copy_corpus_tree(tmp_path / "t2")
    case_path = t2 / "cases/heldout/h1-wrong-row.json"
    case_obj = json.loads(case_path.read_text(encoding="utf-8"))
    case_obj["report"] = "Modified report wording"
    case_path.write_text(canonical_json_str(case_obj) + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        verify_corpus_freeze("cases/corpus_freeze.json", project_root=t2)

    # 3. Oracle label edit invalidates freeze
    t3 = _copy_corpus_tree(tmp_path / "t3")
    ora_path = t3 / "cases/oracle/h1-wrong-row.json"
    ora_obj = json.loads(ora_path.read_text(encoding="utf-8"))
    ora_obj["expected_verdict"] = "NO_MISMATCH"
    ora_path.write_text(canonical_json_str(ora_obj) + "\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        verify_corpus_freeze("cases/corpus_freeze.json", project_root=t3)

    # 4. Reversing candidate and reference builds is detected
    t4 = _copy_corpus_tree(tmp_path / "t4")
    swap_case_path = t4 / "cases/heldout/h1-wrong-row.json"
    swap_obj = json.loads(swap_case_path.read_text(encoding="utf-8"))
    swap_obj["candidate"], swap_obj["reference"] = swap_obj["reference"], swap_obj["candidate"]
    swapped = (canonical_json_str(swap_obj) + "\n").encode()
    swap_case_path.write_bytes(swapped)
    split = validate_model_json(SplitManifest, (t4 / "cases/heldout/manifest.json").read_bytes())
    i = next(i for i, case in enumerate(split.cases) if case.case_id == swap_obj["case_id"])
    digests = list(split.digests)
    digests[i] = digests[i].model_copy(update={"input_sha256": hashlib.sha256(swapped).hexdigest()})
    _reseal_split(t4, "heldout", digests=tuple(digests))
    with pytest.raises(IntegrityError, match="Candidate build mismatch or reversal"):
        verify_corpus_freeze(project_root=t4)


@pytest.mark.unit
def test_grammar_drift_rejects_an_unchanged_freeze(monkeypatch) -> None:
    monkeypatch.setattr("focuswitness.corpus.compute_grammar_hash", lambda: "0" * 64)
    with pytest.raises(IntegrityError, match="grammar_hash does not match"):
        verify_corpus_freeze(project_root=REPO_ROOT)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("case_id", "field", "value"),
    [
        ("h1-wrong-row", "expected_reference_status", "FOCUS_MISMATCH"),
        ("h4-clean-crowded", "expected_failed_stage", "final"),
        ("h5-ambiguous-dup", "expected_candidate_status", "PASS"),
        ("h6-unreachable", "expected_failed_stage", "closed"),
    ],
)
def test_oracle_rejects_contradictory_labels(case_id, field, value):
    raw = (REPO_ROOT / f"cases/oracle/{case_id}.json").read_bytes()
    oracle = json.loads(raw)
    oracle[field] = value
    with pytest.raises(ContractValidationError):
        validate_model_json(CorpusOracleRecord, json.dumps(oracle))


@pytest.mark.unit
def test_cardinality_overlap_and_symlink_checks_reject_invalid_corpus(tmp_path: Path) -> None:
    # 1. Wrong dev cardinality (1 instead of 2) even if manifest hashes are recomputed
    t1 = _copy_corpus_tree(tmp_path / "card")
    dev_path = t1 / "cases/dev/manifest.json"
    orig_dev = validate_model_json(SplitManifest, dev_path.read_bytes())
    new_cases = orig_dev.cases[:1]
    new_digests = orig_dev.digests[:1]
    _reseal_split(t1, "dev", cases=new_cases, digests=new_digests)
    with pytest.raises(IntegrityError, match="Expected 2 cases"):
        verify_corpus_freeze(project_root=t1)

    # 2. Overlapping fixture root between dev and heldout rejected
    t2 = _copy_corpus_tree(tmp_path / "overlap")
    h1_case_path = t2 / "cases/heldout/h1-wrong-row.json"
    h1_obj = json.loads(h1_case_path.read_text(encoding="utf-8"))
    h1_obj["candidate"] = {"root": "fixtures/dev/candidate", "entry": "index.html"}
    raw = (canonical_json_str(h1_obj) + "\n").encode()
    h1_case_path.write_bytes(raw)
    split = validate_model_json(SplitManifest, (t2 / "cases/heldout/manifest.json").read_bytes())
    original = verify_corpus_freeze(project_root=REPO_ROOT)["freeze"]
    i = next(i for i, case in enumerate(split.cases) if case.case_id == h1_obj["case_id"])
    spec, _, _ = load_case_spec(raw, project_root=t2)
    cases, digests = list(split.cases), list(split.digests)
    cases[i] = cases[i].model_copy(update={"build_pair": (spec.candidate, spec.reference)})
    digests[i] = digests[i].model_copy(
        update={
            "input_sha256": hashlib.sha256(raw).hexdigest(),
            "candidate_tree_hash": spec.candidate.tree_hash,
        }
    )
    _reseal_split(t2, "heldout", cases=tuple(cases), digests=tuple(digests))
    with pytest.raises(IntegrityError, match="root paths overlap"):
        verify_corpus_freeze(project_root=t2)
    with pytest.raises(IntegrityError, match="pinned freeze hash"):
        verify_corpus_freeze(project_root=t2, expected_freeze_hash=original.freeze_hash)

    # 3. Symlinked manifest rejected
    t3 = _copy_corpus_tree(tmp_path / "sym")
    sym_manifest = t3 / "cases/sym_manifest.json"
    sym_manifest.symlink_to(t3 / "cases/dev/manifest.json")
    with pytest.raises(PolicyViolationError):
        verify_split_manifest("cases/sym_manifest.json", project_root=t3)


@pytest.mark.unit
@pytest.mark.parametrize("changed", ["report", "oracle", "asset", "case-descriptor"])
def test_blind_projection_rejects_changes_since_freeze(tmp_path, changed):
    root = _copy_corpus_tree(tmp_path)
    verified = verify_corpus_freeze(project_root=root)
    case = verified["heldout_cases"]["h1-wrong-row"]["case"]
    if changed == "case-descriptor":
        case = case.model_copy(update={"family": "other"})
    else:
        paths = {
            "report": case.input_ref,
            "oracle": case.oracle_ref,
            "asset": "fixtures/heldout/h1-candidate/app.js",
        }
        path = root / paths[changed]
        path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(IntegrityError):
        project_blind_case(case, project_root=root)
