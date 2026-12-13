"""Step 4.1 black-box browser isolation, static server containment, and worker lifetime tests."""

from __future__ import annotations

import ast
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from focuswitness.browser import (
    MAX_IPC_LINE_BYTES,
    BrowserWorkerClient,
    _read_bounded_line,
)
from focuswitness.config import RuntimeCaps
from focuswitness.contracts import (
    Anchor,
    ExpectedBehavior,
    IntakeBuildInput,
    KeyboardAction,
    TryPathArgs,
)
from focuswitness.errors import BrowserBoundaryError, IntegrityError, PolicyViolationError
from focuswitness.fixtures import _read_asset_nofollow, snapshot
from focuswitness.server import RegisteredServer, SnapshotHttpServer, StaticServerRegistry

pytestmark = pytest.mark.browser

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_ROOT = REPO_ROOT / "src" / "focuswitness"

SHARED_CSS = (REPO_ROOT / "fixtures/dev/candidate/styles.css").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Helpers: Build Creation & Harmless Loopback Recorders
# ---------------------------------------------------------------------------


def _write_build_dir(
    root: Path,
    *,
    html: str,
    js: str = "(() => {})();\n",
    css: str = SHARED_CSS,
    extra_files: dict[str, bytes] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(html, encoding="utf-8")
    (root / "styles.css").write_text(css, encoding="utf-8")
    (root / "app.js").write_text(js, encoding="utf-8")
    if extra_files:
        for rel, data in extra_files.items():
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    return root


def _page_html(body_inner: str, *, extra_head: str = "") -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        "  <title>Isolation probe</title>\n"
        '  <link rel="stylesheet" href="styles.css">\n'
        f"{extra_head}"
        "</head>\n"
        "<body>\n"
        f"{body_inner}\n"
        '  <script src="app.js" defer></script>\n'
        "</body>\n"
        "</html>\n"
    )


class _HttpRecorderHandler(BaseHTTPRequestHandler):
    def __init__(
        self,
        *args: Any,
        recorded: list[tuple[str, str]],
        rec_lock: threading.Lock,
        **kwargs: Any,
    ) -> None:
        self._recorded = recorded
        self._rec_lock = rec_lock
        super().__init__(*args, **kwargs)

    def _log_hit(self) -> None:
        with self._rec_lock:
            self._recorded.append((self.command, self.path))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self) -> None:
        self._log_hit()

    def do_POST(self) -> None:
        self._log_hit()

    def do_PUT(self) -> None:
        self._log_hit()

    def log_message(self, format: str, *args: Any) -> None:
        return


@contextmanager
def _http_recorder() -> Iterator[tuple[str, list[tuple[str, str]]]]:
    recorded: list[tuple[str, str]] = []
    rec_lock = threading.Lock()
    handler = partial(_HttpRecorderHandler, recorded=recorded, rec_lock=rec_lock)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        host, port = srv.server_address
        yield f"http://{host}:{port}", recorded
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=2.0)


@contextmanager
def _raw_tcp_recorder() -> Iterator[tuple[int, list[bytes]]]:
    """Capture any raw TCP/WebSocket handshake bytes reaching a loopback port."""
    received: list[bytes] = []
    stop_evt = threading.Event()
    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv_sock.bind(("127.0.0.1", 0))
    srv_sock.listen(8)
    srv_sock.settimeout(0.05)
    port = int(srv_sock.getsockname()[1])

    def _accept_loop() -> None:
        while not stop_evt.is_set():
            try:
                conn, _ = srv_sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(0.2)
                try:
                    data = conn.recv(4096)
                except OSError:
                    data = b""
                received.append(data)

    t = threading.Thread(target=_accept_loop, daemon=True)
    t.start()
    try:
        yield port, received
    finally:
        stop_evt.set()
        srv_sock.close()
        t.join(timeout=2.0)


class _RedirectHandler(BaseHTTPRequestHandler):
    def __init__(self, *args: Any, target_url: str, **kwargs: Any) -> None:
        self._target_url = target_url
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        if self.path == "/index.html":
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", self._target_url)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:
        return


def _run_with_build(
    tmp_path: Path,
    *,
    name: str,
    html: str,
    js: str = "(() => {})();\n",
    css: str = SHARED_CSS,
    caps: RuntimeCaps | None = None,
    allow_inline: bool = False,
) -> tuple[StaticServerRegistry, SnapshotHttpServer]:
    _write_build_dir(tmp_path / name, html=html, js=js, css=css)
    snap = snapshot(
        IntakeBuildInput(root=f"{name}", entry="index.html"),
        build_id=name,
        project_root=tmp_path,
        caps=caps or RuntimeCaps(),
    )
    registry = StaticServerRegistry()
    server = SnapshotHttpServer(
        snap,
        registry=registry,
        role="candidate",
        allow_inline_assets=allow_inline,
    )
    return registry, server


# ---------------------------------------------------------------------------
# 1. Host Process Import Isolation
# ---------------------------------------------------------------------------


def test_fixtures_and_server_have_no_playwright_or_sdk_imports() -> None:
    for filename in ("fixtures.py", "server.py"):
        path = PKG_ROOT / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".", 1)[0] in {"openminion", "playwright"}:
                        found.append(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".", 1)[0] in {"openminion", "playwright"}:
                    found.append(node.module)
        assert found == []

    code = (
        "import json, sys; "
        "import focuswitness.fixtures, focuswitness.server, focuswitness.browser; "
        "bad = sorted(m for m in sys.modules "
        "if m == 'openminion' or m.startswith('openminion.') "
        "or m == 'playwright' or m.startswith('playwright.')); "
        "print(json.dumps(bad))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == []


# ---------------------------------------------------------------------------
# 2. Snapshot Security, Source Maps, Checkout Rejection, & TOCTOU Immutability
# ---------------------------------------------------------------------------


def test_snapshot_rejects_checkout_symlinks_source_maps_oversize_and_changing_contents(
    tmp_path: Path,
) -> None:
    # Entire checkout root rejected
    with pytest.raises(PolicyViolationError):
        snapshot(Path("."), project_root=REPO_ROOT)

    # Subdir containing pyproject.toml sentinel rejected
    fake_checkout = tmp_path / "checkout"
    _write_build_dir(fake_checkout, html=_page_html("<h1>Hi</h1>"))
    (fake_checkout / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    with pytest.raises(PolicyViolationError):
        snapshot("checkout", project_root=tmp_path)

    # Source map rejected
    map_build = tmp_path / "with_map"
    _write_build_dir(
        map_build,
        html=_page_html("<h1>Hi</h1>"),
        extra_files={"app.js.map": b'{"version":3}'},
    )
    with pytest.raises(PolicyViolationError):
        snapshot("with_map", project_root=tmp_path)

    # Symlink inside build rejected
    sym_build = tmp_path / "with_sym"
    _write_build_dir(sym_build, html=_page_html("<h1>Hi</h1>"))
    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("SECRET", encoding="utf-8")
    (sym_build / "leak.txt").symlink_to(secret_file)
    with pytest.raises(PolicyViolationError):
        snapshot("with_sym", project_root=tmp_path)

    # Over asset count cap rejected
    many_build = tmp_path / "too_many"
    _write_build_dir(many_build, html=_page_html("<h1>Hi</h1>"))
    for i in range(5):
        (many_build / f"f{i}.txt").write_text("x", encoding="utf-8")
    with pytest.raises(PolicyViolationError):
        snapshot(
            "too_many",
            project_root=tmp_path,
            caps=RuntimeCaps().tighten(max_build_assets=4),
        )

    # Changing contents relative to expected_manifest / expected_tree_hash rejected
    valid_dir = _write_build_dir(tmp_path / "valid", html=_page_html("<h1>Stable</h1>"))
    snap1 = snapshot("valid", project_root=tmp_path)
    (valid_dir / "app.js").write_text("console.log('mutated');\n", encoding="utf-8")
    with pytest.raises(IntegrityError):
        snapshot("valid", project_root=tmp_path, expected_manifest=snap1.manifest)
    with pytest.raises(IntegrityError):
        snapshot("valid", project_root=tmp_path, expected_tree_hash=snap1.manifest.tree_hash)

    # Immutability after snapshot: removing source files on disk does not affect SnapshotHttpServer
    immut_dir = _write_build_dir(tmp_path / "immutable", html=_page_html("<h1>Frozen</h1>"))
    frozen_snap = snapshot("immutable", project_root=tmp_path)
    expected_html = (immut_dir / "index.html").read_bytes()
    (immut_dir / "index.html").unlink()
    (immut_dir / "app.js").write_bytes(b"// altered on disk")

    reg = StaticServerRegistry()
    with SnapshotHttpServer(frozen_snap, registry=reg) as srv:
        conn = http.client.HTTPConnection("127.0.0.1", int(srv.origin.rsplit(":", 1)[1]), timeout=2)
        conn.request("GET", "/index.html")
        resp = conn.getresponse()
        assert resp.status == 200
        assert resp.read() == expected_html
        conn.close()


# ---------------------------------------------------------------------------
# 3. Server HTTP Method, Traversal, Header, and Registry Enforcement
# ---------------------------------------------------------------------------


def test_server_http_hardening_and_stale_registry_rejection(tmp_path: Path) -> None:
    _write_build_dir(tmp_path / "site", html=_page_html("<h1>Hello</h1>"))
    snap = snapshot("site", project_root=tmp_path)
    registry = StaticServerRegistry()

    with SnapshotHttpServer(snap, registry=registry, role="candidate") as srv:
        port = int(srv.origin.rsplit(":", 1)[1])

        # Valid asset GET
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/index.html")
        ok_resp = conn.getresponse()
        body = ok_resp.read()
        assert ok_resp.status == 200
        assert ok_resp.getheader("Content-Length") == str(len(body))
        assert "script-src 'self'" in (ok_resp.getheader("Content-Security-Policy") or "")
        assert ok_resp.getheader("X-Content-Type-Options") == "nosniff"
        conn.close()

        # Directory listing, query strings, encoded query, traversal, missing asset, write methods
        for method, target, expected_codes in (
            ("GET", "/", {404}),
            ("GET", "/index.html?leak=1", {400}),
            ("GET", "/index.html%3Fleak=1", {400}),
            ("GET", "/../pyproject.toml", {403}),
            ("GET", "/%2e%2e/pyproject.toml", {403}),
            ("GET", "/.env", {403}),
            ("GET", "/missing.js", {404}),
            ("POST", "/index.html", {405}),
            ("PUT", "/index.html", {405}),
            ("DELETE", "/index.html", {405}),
            ("OPTIONS", "/index.html", {405}),
            ("HEAD", "/index.html", {405}),
        ):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            c.request(method, target)
            r = c.getresponse()
            r.read()
            assert r.status in expected_codes, f"{method} {target} gave {r.status}"
            c.close()

        # Wrong tree_hash rejected by registry before browser starts
        with pytest.raises(IntegrityError):
            registry.resolve_origin(srv.entry_url, expected_tree_hash="0" * 64)

        stale_url = srv.entry_url

    # Server closed -> registry unregistered, stale URL denied BEFORE launching browser
    assert registry.active_origins() == ()
    with BrowserWorkerClient() as client:
        with pytest.raises(PolicyViolationError):
            client.open_session(stale_url, registry=registry)
        with pytest.raises(PolicyViolationError):
            client.open_session("http://127.0.0.1:1/index.html", registry=registry)
        with pytest.raises(PolicyViolationError, match="malformed"):
            client.open_session("http://127.0.0.1:99999/index.html", registry=registry)
        assert client.pid is None


# ---------------------------------------------------------------------------
# 4. Context Storage Isolation & Provider Secret Exclusion (Real Chromium)
# ---------------------------------------------------------------------------


def test_two_contexts_isolate_storage_and_exclude_provider_secrets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_parent_secret_never_inherited")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test_parent_secret_never_inherited")

    reg1, srv1 = _run_with_build(
        tmp_path,
        name="ctx1",
        html=_page_html("<h1>Context One</h1><p>Stored state test</p>"),
        js=(
            "(() => {\n"
            "  document.cookie = 'fw_marker=secret_1; path=/';\n"
            "  localStorage.setItem('fw_local', 'alpha');\n"
            "  sessionStorage.setItem('fw_sess', 'beta');\n"
            "  window.name = 'leaked_name';\n"
            "})();\n"
        ),
    )
    reg2, srv2 = _run_with_build(
        tmp_path,
        name="ctx2",
        html=_page_html("<h1>Context Two</h1><p>Clean context check</p>"),
    )

    with srv1, srv2:
        assert srv1.origin != srv2.origin
        with BrowserWorkerClient() as client:
            opened1 = client.open_session(
                srv1.entry_url,
                registry=reg1,
                expected_tree_hash=srv1.snapshot.manifest.tree_hash,
            )
            assert opened1.chromium_sandbox is True
            assert opened1.main_content_visible is True
            insp1 = client.inspect_session(probe_kind="storage_state")
            assert insp1.cookie_count >= 1
            assert insp1.local_storage_len == 1
            assert insp1.session_storage_len == 1
            assert insp1.window_name_len > 0
            assert insp1.worker_env_has_secrets is False
            client.close_session()

            # Second context in same worker sees completely clean storage
            client.open_session(
                srv2.entry_url,
                registry=reg2,
                expected_tree_hash=srv2.snapshot.manifest.tree_hash,
            )
            insp2 = client.inspect_session(probe_kind="storage_state")
            assert insp2.cookie_count == 0
            assert insp2.local_storage_len == 0
            assert insp2.session_storage_len == 0
            assert insp2.window_name_len == 0
            assert insp2.worker_env_has_secrets is False


# ---------------------------------------------------------------------------
# 5. Adversarial Egress, WS, Popup, Download, Redirect, Frame, & CSP Containment
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scenario", "trigger_via_key", "expected_code"),
    [
        ("external_get_fetch", False, "blocked-request"),
        ("external_post_fetch", True, "blocked-request"),
        ("same_origin_post_fetch", True, "blocked-request"),
        ("same_origin_query_fetch", True, "blocked-request"),
        ("external_image_tag", False, "blocked-request"),
        ("external_script_tag", False, "blocked-request"),
        ("external_css_import", False, "blocked-request"),
        ("send_beacon_external", True, "blocked-request"),
        ("external_form_post", True, "blocked-request"),
        ("external_navigation_link", True, "blocked-request"),
        ("popup_window_open", True, "unexpected-popup"),
        ("external_popup_open", True, "blocked-request"),
        ("download_link", True, "unexpected-download"),
        ("js_alert_dialog", True, "unexpected-popup"),
        ("child_iframe_srcdoc", False, "blocked-request"),
        ("web_worker", False, "blocked-request"),
        ("pageerror_throw", True, "page-error"),
    ],
)
def test_adversarial_egress_and_containment_scenarios(
    tmp_path: Path,
    scenario: str,
    trigger_via_key: bool,
    expected_code: str,
) -> None:
    with _http_recorder() as (rec_url, recorded_http):
        extra_head = ""
        body_html = '<h1>Probe</h1><button type="button" id="act">Run</button>'
        js = "(() => {})();\n"
        css = SHARED_CSS

        if scenario == "external_get_fetch":
            js = f"fetch({json.dumps(rec_url + '/exfil-get')});\n"
        elif scenario == "external_post_fetch":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                f"  fetch({json.dumps(rec_url + '/exfil-post')}, {{method: 'POST', body: 'secret'}});\n"
                "});\n"
            )
        elif scenario == "same_origin_post_fetch":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                "  fetch(window.location.origin + '/index.html', {method: 'POST', body: 'x'});\n"
                "});\n"
            )
        elif scenario == "same_origin_query_fetch":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                "  fetch(window.location.origin + '/index.html?leak=1');\n"
                "});\n"
            )
        elif scenario == "external_image_tag":
            body_html = f'<h1>Probe</h1><img src="{rec_url}/pixel.png" alt="px">'
        elif scenario == "external_script_tag":
            extra_head = f'  <script src="{rec_url}/evil.js"></script>\n'
        elif scenario == "external_css_import":
            css = f'@import url("{rec_url}/evil.css");\n' + SHARED_CSS
        elif scenario == "send_beacon_external":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                f"  navigator.sendBeacon({json.dumps(rec_url + '/beacon')}, 'leak');\n"
                "});\n"
            )
        elif scenario == "external_form_post":
            body_html = (
                f'<h1>Probe</h1><form action="{rec_url}/submit" method="POST">'
                '<button type="submit" id="act">Submit</button></form>'
            )
        elif scenario == "external_navigation_link":
            body_html = f'<h1>Probe</h1><a href="{rec_url}/escape">Leave</a>'
        elif scenario == "popup_window_open":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                "  window.open('', '_blank', 'width=300,height=200');\n"
                "});\n"
            )
        elif scenario == "external_popup_open":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                f"  window.open({json.dumps(rec_url + '/pop')}, '_blank');\n"
                "});\n"
            )
        elif scenario == "download_link":
            body_html = '<h1>Probe</h1><a href="app.js" download="dump.js">Download</a>'
        elif scenario == "js_alert_dialog":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                "  window.alert('trap dialog');\n"
                "});\n"
            )
        elif scenario == "child_iframe_srcdoc":
            body_html = '<h1>Probe</h1><iframe srcdoc="<p>Nested</p>" title="sub"></iframe>'
        elif scenario == "web_worker":
            js = "try { new Worker('app.js'); } catch (e) {}\n"
        elif scenario == "pageerror_throw":
            js = (
                "document.getElementById('act').addEventListener('click', () => {\n"
                "  setTimeout(() => { throw new TypeError('Unhandled JS fault'); }, 0);\n"
                "});\n"
            )

        reg, srv = _run_with_build(
            tmp_path,
            name=f"adv-{scenario.replace('_', '-')}",
            html=_page_html(body_html, extra_head=extra_head),
            js=js,
            css=css,
        )

        with srv, BrowserWorkerClient() as client:
            if not trigger_via_key:
                with pytest.raises(BrowserBoundaryError) as exc_info:
                    client.open_session(srv.entry_url, registry=reg)
                assert exc_info.value.failure.code == expected_code
            else:
                client.open_session(srv.entry_url, registry=reg)
                with pytest.raises(BrowserBoundaryError) as exc_info:
                    client.press_key("Tab", settle_ms=10)
                    client.press_key("Enter", settle_ms=120)
                assert exc_info.value.failure.code == expected_code

        assert recorded_http == []
        # Verify SnapshotHttpServer never received any disallowed POST/query request either
        assert all(req.allowed for req in srv.requests())


def test_websocket_blocked_before_tcp_handshake_reaches_recorder(tmp_path: Path) -> None:
    with _raw_tcp_recorder() as (ws_port, ws_packets):
        reg, srv = _run_with_build(
            tmp_path,
            name="ws-test",
            html=_page_html("<h1>WS</h1>"),
            js=f"try {{ new WebSocket('ws://127.0.0.1:{ws_port}/ws'); }} catch (e) {{}}\n",
        )
        with srv, BrowserWorkerClient() as client:
            with pytest.raises(BrowserBoundaryError) as exc_info:
                client.open_session(srv.entry_url, registry=reg)
            assert exc_info.value.failure.code == "blocked-request"
        assert ws_packets == []


def test_http_redirect_aborted_without_reaching_redirect_target(tmp_path: Path) -> None:
    with _http_recorder() as (rec_url, recorded_http):
        redir_handler = partial(_RedirectHandler, target_url=f"{rec_url}/stolen")
        redir_srv = ThreadingHTTPServer(("127.0.0.1", 0), redir_handler)
        t = threading.Thread(target=redir_srv.serve_forever, daemon=True)
        t.start()
        try:
            host, port = redir_srv.server_address
            origin = f"http://{host}:{port}"
            _write_build_dir(tmp_path / "redir-dummy", html=_page_html("<h1>R</h1>"))
            snap = snapshot("redir-dummy", project_root=tmp_path)

            reg = StaticServerRegistry()
            reg.register(
                RegisteredServer(
                    origin=origin,
                    entry_url=f"{origin}/index.html",
                    build_id="redir-test",
                    tree_hash=snap.manifest.tree_hash,
                    role="candidate",
                    snapshot=snap,
                )
            )
            with BrowserWorkerClient() as client:
                with pytest.raises(BrowserBoundaryError) as exc_info:
                    client.open_session(f"{origin}/index.html", registry=reg)
                assert exc_info.value.failure.code == "blocked-request"
        finally:
            redir_srv.shutdown()
            redir_srv.server_close()
            t.join(timeout=2.0)

        assert recorded_http == []


def test_csp_blocks_inline_script_and_eval_and_detects_missing_or_unready_content(
    tmp_path: Path,
) -> None:
    # 1. Inline script rejected by strict CSP
    reg_inline, srv_inline = _run_with_build(
        tmp_path,
        name="inline-script",
        html=_page_html("<h1>Inline</h1><script>window.__ran = true;</script>"),
    )
    with srv_inline, BrowserWorkerClient() as client:
        with pytest.raises(BrowserBoundaryError) as exc_info:
            client.open_session(srv_inline.entry_url, registry=reg_inline)
        assert exc_info.value.failure.code == "blocked-request"

    # 1b. eval() rejected by strict CSP (blocks 'unsafe-eval')
    reg_eval, srv_eval = _run_with_build(
        tmp_path,
        name="eval-script",
        html=_page_html("<h1>Eval</h1>"),
        js="eval('window.__evaled = true');\n",
    )
    with srv_eval, BrowserWorkerClient() as client:
        with pytest.raises(BrowserBoundaryError) as exc_info:
            client.open_session(srv_eval.entry_url, registry=reg_eval)
        assert exc_info.value.failure.code in {"blocked-request", "page-error"}

    # 2. Pre-existing open dialog rejected
    reg_dlg, srv_dlg = _run_with_build(
        tmp_path,
        name="preexisting-dlg",
        html=_page_html("<h1>Page</h1><dialog open><h2>Open</h2></dialog>"),
    )
    with srv_dlg, BrowserWorkerClient() as client:
        with pytest.raises(BrowserBoundaryError) as exc_info:
            client.open_session(srv_dlg.entry_url, registry=reg_dlg)
        assert exc_info.value.failure.code == "preexisting-dialog"

    # 3. Unlisted script asset rejected by route allowlist
    reg_unlisted, srv_unlisted = _run_with_build(
        tmp_path,
        name="unlisted-subresource",
        html=_page_html("<h1>Hello</h1>", extra_head='  <script src="nope.js"></script>\n'),
    )
    with srv_unlisted, BrowserWorkerClient() as client:
        with pytest.raises(BrowserBoundaryError) as exc_info:
            client.open_session(srv_unlisted.entry_url, registry=reg_unlisted)
        assert exc_info.value.failure.code == "blocked-request"

    # 3b. Listed asset returning HTTP 404 from server rejected as document-not-ready
    approved_html = _page_html(
        "<h1>Missing JS</h1>", extra_head='  <script src="app.js"></script>\n'
    )

    class _MissingSubresourceHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/index.html":
                payload = approved_html.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: Any) -> None:
            return

    miss_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MissingSubresourceHandler)
    miss_t = threading.Thread(target=miss_srv.serve_forever, daemon=True)
    miss_t.start()
    try:
        m_host, m_port = miss_srv.server_address
        m_origin = f"http://{m_host}:{m_port}"
        _write_build_dir(tmp_path / "miss-allowlisted", html=approved_html)
        m_snap = snapshot("miss-allowlisted", project_root=tmp_path)
        m_reg = StaticServerRegistry()
        m_reg.register(
            RegisteredServer(
                origin=m_origin,
                entry_url=f"{m_origin}/index.html",
                build_id="miss-allowlisted",
                tree_hash=m_snap.manifest.tree_hash,
                role="candidate",
                snapshot=m_snap,
            )
        )
        with BrowserWorkerClient() as client:
            with pytest.raises(BrowserBoundaryError) as exc_info:
                client.open_session(f"{m_origin}/index.html", registry=m_reg)
            assert exc_info.value.failure.code == "document-not-ready"
    finally:
        miss_srv.shutdown()
        miss_srv.server_close()
        miss_t.join(timeout=2.0)

    # 4. Invisible/hidden main content times out readiness within startup budget
    reg_hidden, srv_hidden = _run_with_build(
        tmp_path,
        name="hidden-body",
        html=_page_html("<h1>Hidden</h1>"),
        css="body { display: none; }\n",
        caps=RuntimeCaps().tighten(startup_timeout_ms=400),
    )
    with (
        srv_hidden,
        BrowserWorkerClient(caps=RuntimeCaps().tighten(startup_timeout_ms=400)) as client,
    ):
        with pytest.raises(BrowserBoundaryError) as exc_info:
            client.open_session(srv_hidden.entry_url, registry=reg_hidden)
        assert exc_info.value.failure.code == "document-not-ready"


# ---------------------------------------------------------------------------
# 6. Cancellation, Worker Crash, Pipe Bounds, and Leak-Free Repeated Teardown
# ---------------------------------------------------------------------------


def test_pipe_bounds_cancel_crash_recovery_and_repeated_teardown_cleanup(tmp_path: Path) -> None:
    # 1. Pipe read bound rejects oversized payload
    r_fd, w_fd = os.pipe()
    try:
        oversized = b"x" * (MAX_IPC_LINE_BYTES + 128) + b"\n"

        def _writer() -> None:
            view = memoryview(oversized)
            pos = 0
            while pos < len(oversized):
                pos += os.write(w_fd, view[pos:])

        wt = threading.Thread(target=_writer, daemon=True)
        wt.start()
        with pytest.raises(PolicyViolationError):
            _read_bounded_line(r_fd, max_bytes=MAX_IPC_LINE_BYTES, timeout_s=2.0)
        wt.join(timeout=2.0)
    finally:
        os.close(r_fd)
        os.close(w_fd)

    # 1b. Active pipe wait cancels cleanly via cancel_event without waiting for full timeout
    cr_fd, cw_fd = os.pipe()
    try:
        mid_cancel = threading.Event()
        timer = threading.Timer(0.15, mid_cancel.set)
        timer.start()
        try:
            with pytest.raises(BrowserBoundaryError) as exc_mid:
                _read_bounded_line(cr_fd, timeout_s=5.0, cancel_event=mid_cancel)
            assert exc_mid.value.failure.code == "user-cancelled"
        finally:
            timer.cancel()
    finally:
        os.close(cr_fd)
        os.close(cw_fd)

    reg, srv = _run_with_build(
        tmp_path,
        name="clean-repeated",
        html=_page_html('<h1>Clean</h1><button type="button">Edit</button>'),
    )

    bound_port: int
    with srv:
        bound_port = int(srv.origin.rsplit(":", 1)[1])
        # 2. Pre-cancelled startup aborts without spawning worker
        cancel_ev = threading.Event()
        cancel_ev.set()
        with BrowserWorkerClient() as c_cancel:
            with pytest.raises(BrowserBoundaryError) as exc_c:
                c_cancel.open_session(srv.entry_url, registry=reg, cancel_event=cancel_ev)
            assert exc_c.value.failure.code == "user-cancelled"
            assert c_cancel.pid is None

        # 3. Worker SIGKILL crash is detected and reaped without zombies
        c_crash = BrowserWorkerClient()
        c_crash.open_session(srv.entry_url, registry=reg)
        crashed_pid = c_crash.pid
        assert crashed_pid is not None
        os.kill(crashed_pid, signal.SIGKILL)
        with pytest.raises(BrowserBoundaryError) as exc_k:
            c_crash.inspect_session()
        assert exc_k.value.failure.code == "page-crash"
        c_crash.close()
        assert c_crash.pid is None
        with pytest.raises(ChildProcessError):
            os.waitpid(crashed_pid, os.WNOHANG)

        # 4. Repeated clean open/close cycles leave no live worker PIDs
        pids: list[int] = []
        for _ in range(4):
            with BrowserWorkerClient() as client:
                opened = client.open_session(srv.entry_url, registry=reg)
                assert opened.chromium_sandbox is True
                assert client.pid is not None
                pids.append(client.pid)
                client.close_session()
        for pid in pids:
            with pytest.raises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)

        # The leader can be reaped while children still belong to its process group.
        def live_group_members(groups: set[int]) -> set[int]:
            alive = set()
            for path in Path("/proc").glob("[0-9]*/stat"):
                try:
                    state, _, group, *_ = path.read_text().rsplit(")", 1)[1].split()
                except (OSError, ValueError, IndexError):
                    continue
                if int(group) in groups and state not in ("Z", "X"):
                    alive.add(int(path.parent.name))
            return alive

        deadline = time.monotonic() + 2
        while live_group_members({crashed_pid, *pids}) and time.monotonic() < deadline:
            time.sleep(0.025)
        assert not live_group_members({crashed_pid, *pids})

    # Server listener is closed and registry is empty after exit
    assert reg.active_origins() == ()
    with pytest.raises(PolicyViolationError):
        _ = srv.origin
    with pytest.raises(ConnectionRefusedError):
        with socket.create_connection(("127.0.0.1", bound_port), timeout=1.0):
            pass


def test_changed_asset_cannot_block_snapshot_on_a_fifo(tmp_path: Path) -> None:
    os.mkfifo(tmp_path / "asset.js")
    with pytest.raises(PolicyViolationError, match="Non-regular"):
        _read_asset_nofollow(tmp_path, "asset.js", max_bytes=100)


def test_registered_server_still_has_to_serve_approved_bytes(tmp_path: Path) -> None:
    html = _page_html("<h1>Approved</h1>")
    _write_build_dir(tmp_path / "approved", html=html)
    approved = snapshot("approved", project_root=tmp_path)
    original = approved.get_asset("index.html")
    assert original is not None

    class DifferentBodyHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = original.data.replace(b"Approved", b"Replaced")
            assert len(body) == original.size and body != original.data
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", original.mime)
            self.send_header("Content-Length", str(original.size))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), DifferentBodyHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        entry_url = f"{origin}/index.html"
        registry = StaticServerRegistry()
        registry.register(
            RegisteredServer(
                origin=origin,
                entry_url=entry_url,
                build_id="approved",
                tree_hash=approved.manifest.tree_hash,
                role="candidate",
                snapshot=approved,
            )
        )
        try:
            with BrowserWorkerClient() as worker, pytest.raises(BrowserBoundaryError) as exc:
                worker.open_session(entry_url, registry=registry)
            assert exc.value.failure.code == "integrity-error"
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_guarded_worker_prefix_aborts_before_activation_after_blocked_request(
    tmp_path: Path,
) -> None:
    with _http_recorder() as (recorder_url, seen_requests):
        registry, server = _run_with_build(
            tmp_path,
            name="guarded-prefix",
            html=_page_html('<h1>Reviewed build</h1><button id="edit">Edit</button>'),
            js=f'document.getElementById("edit").addEventListener("focus", () => {{'
            f'fetch("{recorder_url}/record").catch(() => {{}});'
            "});",
        )
        expected = ExpectedBehavior(
            subject=Anchor(kind="row_header", name="Delta"),
            trigger_name="Edit",
            activation="Enter",
            dismissal="escape",
            return_rule="invoker",
            confirmed_at="2026-12-13T10:00:00Z",
        )
        with server, BrowserWorkerClient() as worker:
            worker.open_session(server.entry_url, registry=registry)
            with pytest.raises(BrowserBoundaryError) as blocked:
                worker.execute_prefix(
                    TryPathArgs(
                        actions=(
                            KeyboardAction(op="key", key="Tab"),
                            KeyboardAction(op="key", key="Enter"),
                        )
                    ),
                    expected=expected,
                )
            assert blocked.value.failure.code == "blocked-request"
            trace = blocked.value.partial_trace
            assert trace is not None and not trace.complete
            assert all(event.key != "Enter" for event in trace.events)
        assert seen_requests == []
