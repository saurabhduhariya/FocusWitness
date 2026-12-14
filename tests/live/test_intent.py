"""One authorized synthetic hosted extraction with no browser tools."""

import os
from pathlib import Path

import pytest

from focuswitness.intent import draft
from focuswitness.sdk import GROQ_FALLBACK_MODEL, GROQ_PRIMARY_MODEL
from scripts.check_groq_runtime import load_key

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.live_model
@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE6_LIVE") != "1",
    reason="set FOCUSWITNESS_PHASE6_LIVE=1 to authorize one synthetic extraction turn",
)
def test_live_intent_extracts_named_booking(monkeypatch: pytest.MonkeyPatch) -> None:
    key = load_key(None) or (load_key(ROOT / ".env") if (ROOT / ".env").is_file() else "")
    if not key:
        pytest.fail("Set the authorized Groq credential before running the live extraction")
    monkeypatch.setenv("GROQ_API_KEY", key)
    qwen = os.environ.get("FOCUSWITNESS_PHASE6_MODEL") == "qwen"
    models = (GROQ_FALLBACK_MODEL,) if qwen else (GROQ_PRIMARY_MODEL, GROQ_FALLBACK_MODEL)
    profile = ROOT / "examples" / ("groq-qwen.json" if qwen else "groq.json")
    extracted, model = draft(
        "For booking Delta, press Enter on Edit, then Escape to close. Expected focus is the "
        "Edit button in booking row Delta. Observed wrong focus is the Edit button in booking row Alpha.",
        profile,
        authorized_models=models,
    )
    assert model in models
    assert extracted.subject is not None and extracted.subject.name == "Delta"
    assert extracted.trigger_name == "Edit"
    assert extracted.activation == "Enter"
    assert extracted.dismissal == "escape"
    assert extracted.return_rule == "invoker"
    assert extracted.reported_wrong is not None
    assert extracted.reported_wrong.anchor is not None
    assert extracted.reported_wrong.anchor.name == "Alpha"
    print(f"Verified one typed, tool-free synthetic extraction through {model}.")
