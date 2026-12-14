"""Provider selection for the authorized synthetic Phase 6 checks."""

import os
from pathlib import Path

import pytest

from focuswitness.config import GROQ_MODEL_ORDER
from scripts.check_groq_runtime import load_key

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def phase6_groq(monkeypatch: pytest.MonkeyPatch) -> tuple[Path, tuple[str, ...]]:
    key = load_key(None) or (load_key(ROOT / ".env") if (ROOT / ".env").is_file() else "")
    if not key:
        pytest.fail("Set the authorized Groq credential")
    monkeypatch.setenv("GROQ_API_KEY", key)

    mode = os.environ.get("FOCUSWITNESS_PHASE6_MODEL", "auto")
    selections = {
        "auto": ("groq.json", GROQ_MODEL_ORDER),
        "primary": ("groq.json", GROQ_MODEL_ORDER[:1]),
        "qwen": ("groq-qwen.json", GROQ_MODEL_ORDER[1:2]),
        "20b": ("groq-gpt-oss-20b.json", GROQ_MODEL_ORDER[2:]),
    }
    if mode not in selections:
        pytest.fail("FOCUSWITNESS_PHASE6_MODEL must be auto, primary, qwen, or 20b")
    profile, models = selections[mode]
    return ROOT / "examples" / profile, models
