import json
from importlib import import_module
from importlib.metadata import version
from inspect import signature
from pathlib import Path
from urllib.parse import quote

import pytest
from playwright.sync_api import BrowserContext, sync_playwright


@pytest.mark.integration
@pytest.mark.sdk_offline
def test_editable_package_and_sdk_imports():
    focuswitness = import_module("focuswitness")
    source = Path(__file__).resolve().parents[2] / "src" / "focuswitness" / "__init__.py"
    assert Path(focuswitness.__file__).resolve() == source

    openminion = import_module("openminion")
    assert version("openminion") == "0.1.26"
    for name in ("Agent", "APIRuntime", "tool"):
        assert callable(getattr(openminion, name))
    assert callable(import_module("pydantic").BaseModel)
    assert {"runtime", "tools", "session_id"} <= signature(openminion.Agent).parameters.keys()
    assert {"approval_callback", "timeout_seconds"} <= signature(
        openminion.Agent.run
    ).parameters.keys()
    assert {"config_path", "home_root", "data_root"} <= signature(
        openminion.APIRuntime.from_config_path
    ).parameters.keys()
    assert callable(BrowserContext.route_web_socket)


@pytest.mark.sdk_offline
def test_groq_profile_configures_gpt_oss_without_an_inline_key():
    from openminion.base.config.parser import openminion_config_from_dict

    profile = Path(__file__).resolve().parents[2] / "examples" / "groq.json"
    config = openminion_config_from_dict(json.loads(profile.read_text(encoding="utf-8")))
    provider = config.providers.groq
    agent = config.agents["focuswitness"]

    assert agent.provider == "groq"
    assert agent.model_connections["groq"]["models"] == ["openai/gpt-oss-120b"]
    assert provider.model == "openai/gpt-oss-120b"
    assert provider.base_url == "https://api.groq.com/openai/v1"
    assert provider.api_key_env == "GROQ_API_KEY"
    assert not provider.api_key
    assert not agent.model_connections["groq"]["provider_config_overrides"].get("api_key")
    assert provider.tool_call_strategy == "native"
    assert config.default_agent == "focuswitness"
    assert config.enabled_plugins == []
    assert not config.runtime.daemon_auto_start
    assert not config.runtime.debug_enabled
    assert not config.runtime.memory_enabled
    assert not config.runtime.tool_selection.allow_runtime_direct_fallback


@pytest.mark.browser
def test_sandboxed_chromium_opens_and_closes_an_in_memory_page():
    title = "FocusWitness environment check"
    page_url = "data:text/html;charset=utf-8," + quote(f"<title>{title}</title><h1>{title}</h1>")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(chromium_sandbox=True, timeout=15_000)
        try:
            context = browser.new_context(service_workers="block")
            try:
                page = context.new_page()
                page.goto(page_url, timeout=5_000)
                assert page.title() == title
                assert page.get_by_role("heading", name=title).is_visible()
            finally:
                context.close()
            assert page.is_closed()
            assert browser.contexts == []
            print(f"Chromium {browser.version} opened and closed the in-memory page")
        finally:
            browser.close()
        assert not browser.is_connected()
