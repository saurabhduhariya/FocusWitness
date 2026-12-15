"""Synthetic Gemini wire responses for the key-free development smoke only."""

import json

from focuswitness.config import GEMINI_MODEL


def _reply(part: dict) -> dict:
    return {
        "modelVersion": GEMINI_MODEL,
        "candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [part]}}],
        "usageMetadata": {
            "promptTokenCount": 100,
            "candidatesTokenCount": 22,
            "thoughtsTokenCount": 3,
            "totalTokenCount": 125,
        },
    }


def _call(index: int, name: str, args: dict) -> dict:
    return _reply(
        {
            "functionCall": {"id": f"mock-{index}", "name": name, "args": args},
            "thoughtSignature": f"synthetic-signature-{index}",
        }
    )


def _text(answer: dict) -> dict:
    return _reply({"text": json.dumps(answer)})


def _observation(value) -> dict:
    if isinstance(value, str):
        value = json.loads(value)
        if "outputs" in value:
            value = json.loads(value["outputs"]["data"])
    return value["obs"]


def _matches(observation: dict, expected: dict) -> list[dict]:
    return [
        control
        for control in observation["controls"]
        if control["target"]["name"] == expected["trigger_name"]
        and control["target"].get("anchor") == expected["subject"]
    ]


def respond(index: int, request: dict) -> dict:
    tools = request.get("tools", [{}])[0].get("functionDeclarations", [])
    names = [tool["name"] for tool in tools]
    if names == ["submit_output"]:
        fields = tools[0]["parametersJsonSchema"]["properties"]
        judgments = {
            "intent": "keyboard focus test",
            "domain": "general",
            "time_sensitive": False,
            "needs_live_data": False,
            "needs_fresh_data": False,
            "needs_exact_date": False,
            "needs_sources": False,
            "answer_mode": "local_only",
            "reason": "Synthetic control",
            "confidence": 1.0,
            "status": "final_answer",
            "reasoning": "Done",
            "remaining_work": "",
            "blocking_reason": "",
            "satisfied": True,
            "next_action": "final_answer",
            "final_answer": None,
        }
        return _call(
            index, "submit_output", {key: judgments[key] for key in fields if key in judgments}
        )
    messages = [part for message in request["contents"] for part in message["parts"]]
    user_data = []
    for part in messages:
        if "text" in part:
            try:
                value = json.loads(part["text"])
            except ValueError:
                continue
            if isinstance(value, dict):
                user_data.append(value)
    one_shot = next((value for value in user_data if "initial_observation" in value), None)
    if one_shot:
        assert not tools and index == 1
        expected = one_shot["case"]["expected"]
        controls = _matches(one_shot["initial_observation"], expected)
        if any(item["matches"] > 1 for item in controls):
            return _text({"kind": "clarify", "question": "Which matching opener?"})
        return _text(
            {
                "kind": "plan",
                "trigger_ref": controls[0]["id"],
                "activate": "Space" if expected["activation"] == "Space" else "Enter",
                "dialog_name": expected["dialog_name"],
                "dismiss": "Escape" if expected["dismissal"] == "escape" else "Enter",
                "dismiss_names": None
                if expected["dismissal"] == "escape"
                else [expected["dismiss_name"]]
                if expected["dismiss_name"]
                else ["Cancel", "Close"],
            }
        )
    replies = [part["functionResponse"] for part in messages if "functionResponse" in part]
    if not replies:
        return _call(index, "describe_controls", {})
    expected = next(value["expected"] for value in user_data if "expected" in value)
    initial = _observation(replies[0]["response"]["result"])
    matches = _matches(initial, expected)
    finalization = {
        "status": "final_answer",
        "reasoning": "Synthetic decision",
        "remaining_work": "",
        "blocking_reason": "",
    }
    if any(item["matches"] > 1 for item in matches):
        return _text(
            {
                "proposal": {"kind": "clarify", "question": "Which matching opener?"},
                "finalization_status": finalization,
            }
        )
    opener = matches[0]["id"]
    if len(replies) == 1:
        return _call(
            index,
            "try_path",
            {
                "target_ref": opener,
                "activation_key": "Space" if expected["activation"] == "Space" else "Enter",
            },
        )
    opened = _observation(replies[1]["response"]["result"])
    inside = []
    dismiss = "Escape"
    if expected["dismissal"] == "button":
        names = (expected["dismiss_name"],) if expected["dismiss_name"] else ("Cancel", "Close")
        target = next(item["id"] for item in opened["controls"] if item["target"]["name"] in names)
        inside = [{"op": "tab_until", "ref": target}]
        dismiss = "Enter"
    return _text(
        {
            "proposal": {
                "kind": "plan",
                "trigger_ref": opener,
                "dialog_obs": opened["obs_id"],
                "inside": inside,
                "dismiss": dismiss,
            },
            "finalization_status": finalization,
        }
    )
