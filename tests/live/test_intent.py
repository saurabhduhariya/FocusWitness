"""One authorized synthetic hosted extraction with no browser tools."""

import os
from pathlib import Path

import pytest

from focuswitness.contracts import canonical_json_bytes
from focuswitness.errors import SdkBoundaryError
from focuswitness.intent import draft


@pytest.mark.live_model
@pytest.mark.skipif(
    os.environ.get("FOCUSWITNESS_PHASE6_LIVE") != "1",
    reason="set FOCUSWITNESS_PHASE6_LIVE=1 to authorize one synthetic extraction turn",
)
def test_live_intent_extracts_named_booking(phase6_groq) -> None:
    profile, models = phase6_groq
    captures = []
    evidence = {"mode": "live", "allowed_models": models, "wire": captures}
    try:
        extracted, model = draft(
            "For booking Delta, press Enter on Edit, then Escape to close. Expected focus "
            "is the Edit button in booking row Delta. Observed wrong focus is the Edit "
            "button in booking row Alpha.",
            profile,
            authorized_models=models,
            wire_observer=captures.append,
        )
        evidence.update(draft=extracted, model=model)
    except SdkBoundaryError as exc:
        evidence["failure"] = exc.failure.code
        raise
    finally:
        evidence_dir = os.environ.get("FOCUSWITNESS_PHASE6_EVIDENCE_DIR")
        if evidence_dir:
            output = Path(evidence_dir)
            output.mkdir(parents=True, exist_ok=True)
            (output / "intent.json").write_bytes(canonical_json_bytes(evidence))
    assert captures and captures[-1].http_status == 200
    assert all(not capture.tool_names for capture in captures)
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
