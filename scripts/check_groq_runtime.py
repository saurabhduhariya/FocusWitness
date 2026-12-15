"""Run one opt-in, no-tool OpenMinion smoke request against Groq."""

import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "examples" / "groq.json"
MODEL = "openai/gpt-oss-120b"
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
PROMPT = "What is 23 plus 36? Reply with just the number."
EXPECTED = "59"
MAX_COMPLETION_TOKENS = 256


def load_key(env_file: Path | None, *, credential_env: str = "GROQ_API_KEY") -> str:
    if env_file is None:
        return os.environ.get(credential_env, "").strip()
    for line in env_file.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.strip().removeprefix("export ").partition("=")
        if separator and name.strip() == credential_env:
            fields = shlex.split(value, comments=True)
            return fields[0] if len(fields) == 1 else ""
    return ""


def run_worker() -> int:
    from openminion import APIRuntime
    from openminion.modules.llm.providers.openai import adapter

    root = Path.cwd()
    data = root / ".openminion"
    config = data / "agents.json"
    receipt = {
        "mode": "live_openminion",
        "sdk_entry_point": "APIRuntime.llm.client.complete",
        "provider": "groq",
        "requested_model": MODEL,
        "profile_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
        "completion_token_limit": MAX_COMPLETION_TOKENS,
        "reasoning_effort": "low",
        "provider_requests": 0,
        "blocked_additional_requests": 0,
    }
    post = adapter._http_json_post

    def send_once(**kwargs):
        payload = kwargs["payload"]
        if (
            receipt["provider_requests"]
            or kwargs["url"] != ENDPOINT
            or kwargs["provider_name"] != "groq"
            or payload.get("model") != MODEL
            or any(payload.get(field) for field in ("tools", "functions", "stream"))
        ):
            receipt["blocked_additional_requests"] += 1
            raise RuntimeError("Request is outside the preflight scope.")

        receipt["provider_requests"] += 1
        bounded = {
            **payload,
            "max_completion_tokens": MAX_COMPLETION_TOKENS,
            "reasoning_effort": "low",
        }
        bounded.pop("max_tokens", None)
        started = perf_counter()
        response = post(**{**kwargs, "payload": bounded, "allow_curl_fallback": False})
        receipt["provider_round_trip_ms"] = round((perf_counter() - started) * 1000)
        receipt["provider_model_matched"] = response.get("model") == MODEL
        receipt["tool_definitions_sent"] = len(payload.get("tools") or [])
        choices = response.get("choices") or []
        if choices and isinstance(choices[0], dict):
            finish = choices[0].get("finish_reason")
            if finish in ("stop", "length", "tool_calls", "content_filter"):
                receipt["provider_finish_reason"] = finish
            receipt["provider_answer_matches"] = (
                str((choices[0].get("message") or {}).get("content") or "").strip().rstrip(".")
                == EXPECTED
            )
        usage = response.get("usage") or {}
        receipt["usage"] = {
            name: usage[name]
            for name in ("prompt_tokens", "completion_tokens", "total_tokens")
            if type(usage.get(name)) is int
        }
        request_id = (kwargs.get("response_metadata") or {}).get("request_id")
        if isinstance(request_id, str) and request_id:
            receipt["provider_request_id_sha256"] = hashlib.sha256(request_id.encode()).hexdigest()
        return response

    def deny_other_transport(*args, **kwargs):
        receipt["blocked_additional_requests"] += 1
        raise RuntimeError("Only one non-streaming Groq completion is allowed.")

    started = perf_counter()
    try:
        with (
            patch.object(adapter, "_http_json_post", send_once),
            patch.object(adapter, "_http_json_get", deny_other_transport),
            patch.object(adapter, "iter_sse_post_lines", deny_other_transport),
        ):
            runtime = APIRuntime.from_config_path(str(config), home_root=root, data_root=data)
            try:
                result = runtime.llm.client.complete(
                    messages=[{"role": "user", "content": PROMPT}],
                    tools=[],
                    max_output_tokens=MAX_COMPLETION_TOKENS,
                )
            finally:
                runtime.close()
                receipt["runtime_closed"] = True

        if result.error is not None:
            receipt["sdk_error_code"] = result.error.code
        receipt["answer_matches"] = result.output_text.strip().rstrip(".") == EXPECTED
        if receipt["answer_matches"]:
            receipt["answer"] = EXPECTED
        receipt["passed"] = (
            result.ok
            and not result.tool_calls
            and receipt["answer_matches"]
            and receipt.get("provider_model_matched") is True
            and receipt.get("provider_answer_matches") is True
            and receipt["provider_requests"] == 1
            and receipt.get("tool_definitions_sent") == 0
            and receipt["blocked_additional_requests"] == 0
        )
    except Exception as exc:
        receipt.update(passed=False, failure_type=type(exc).__name__)
    receipt["elapsed_ms"] = round((perf_counter() - started) * 1000)
    (root / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return int(not receipt["passed"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Authorize a single synthetic request")
    parser.add_argument("--env-file", type=Path, help="Read only GROQ_API_KEY from this file")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if not args.live:
        parser.error("pass --live to make a provider request")
    if args.worker:
        return run_worker()
    try:
        key = load_key(args.env_file)
    except (OSError, ValueError):
        parser.error("could not read GROQ_API_KEY from the selected environment file")
    if not key:
        parser.error("set GROQ_API_KEY or pass --env-file with the project key")

    with TemporaryDirectory(prefix="focuswitness-groq-") as temporary_home:
        scratch = Path(temporary_home)
        data = scratch / ".openminion"
        data.mkdir(mode=0o700)
        config = data / "agents.json"
        config.write_bytes(PROFILE.read_bytes())
        config.chmod(0o600)
        environment = {
            "PATH": os.defpath,
            "HOME": str(scratch),
            "OPENMINION_HOME": str(scratch),
            "OPENMINION_DATA_ROOT": str(data),
            "GROQ_API_KEY": key,
        }
        command = [sys.executable, str(Path(__file__).resolve()), "--live", "--worker"]
        try:
            worker = subprocess.run(
                command,
                cwd=scratch,
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=45,
                check=False,
            )
        except subprocess.TimeoutExpired:
            print("OpenMinion preflight worker timed out.", file=sys.stderr)
            return 1
        receipt = scratch / "receipt.json"
        if receipt.is_file():
            print(receipt.read_text(encoding="utf-8"), end="")
        else:
            print("OpenMinion preflight worker exited before writing a receipt.", file=sys.stderr)
            return 1
        return worker.returncode


if __name__ == "__main__":
    raise SystemExit(main())
