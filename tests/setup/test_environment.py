from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from urllib.parse import quote

import pytest
from playwright.sync_api import sync_playwright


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
