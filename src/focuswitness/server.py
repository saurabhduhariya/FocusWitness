"""Constrained local loopback static HTTP server and host-owned server registry."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

from focuswitness.errors import IntegrityError, PolicyViolationError
from focuswitness.fixtures import BuildSnapshot

ServerRole = Literal["candidate", "reference", "standalone"]

_STRICT_CSP_BASE = (
    "default-src 'none'; "
    "script-src 'self'{script_extra}; "
    "style-src 'self'{style_extra}; "
    "img-src 'self'; "
    "font-src 'none'; "
    "connect-src 'none'; "
    "form-action 'none'; "
    "frame-src 'none'; "
    "child-src 'none'; "
    "worker-src 'none'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)


def build_csp_header(*, allow_inline_assets: bool = False) -> str:
    """Return strict Content-Security-Policy header for served static builds."""
    extra = " 'unsafe-inline'" if allow_inline_assets else ""
    return _STRICT_CSP_BASE.format(script_extra=extra, style_extra=extra)


@dataclass(frozen=True, slots=True)
class ServerRequestRecord:
    """Immutable log record of an HTTP request received by SnapshotHttpServer."""

    method: str
    raw_target: str
    status: int
    allowed: bool


@dataclass(frozen=True, slots=True)
class RegisteredServer:
    """Active host-owned loopback static build server registration."""

    origin: str
    entry_url: str
    build_id: str
    tree_hash: str
    role: ServerRole
    snapshot: BuildSnapshot
    csp_header: str = build_csp_header()


class StaticServerRegistry:
    """Thread-safe host registry of active loopback build origins."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_origin: dict[str, RegisteredServer] = {}

    def register(self, record: RegisteredServer) -> None:
        with self._lock:
            if record.origin in self._by_origin:
                raise PolicyViolationError(
                    f"Origin already registered: {record.origin}",
                    stage="intake",
                    code="scope-denied",
                )
            self._by_origin[record.origin] = record

    def unregister(self, origin: str) -> None:
        with self._lock:
            self._by_origin.pop(origin, None)

    def resolve_origin(
        self,
        url: str,
        *,
        expected_tree_hash: str | None = None,
    ) -> RegisteredServer:
        """Verify URL targets an active registered loopback server and optional tree hash."""
        try:
            parsed = urlsplit(url)
            port = parsed.port
        except ValueError as exc:
            raise PolicyViolationError(
                "Registered server URL is malformed",
                stage="intake",
                code="scope-denied",
            ) from exc
        if parsed.scheme != "http" or parsed.username is not None or parsed.password is not None:
            raise PolicyViolationError(
                "Registered server URL must be plain http without credentials",
                stage="intake",
                code="scope-denied",
            )
        if parsed.query or parsed.fragment:
            raise PolicyViolationError(
                "Registered server URL must not include query or fragment",
                stage="intake",
                code="scope-denied",
            )
        if parsed.hostname != "127.0.0.1" or port is None:
            raise PolicyViolationError(
                "Registered server URL must target numeric 127.0.0.1 with explicit port",
                stage="intake",
                code="scope-denied",
            )
        origin = f"http://127.0.0.1:{port}"
        with self._lock:
            entry = self._by_origin.get(origin)
        if entry is None:
            raise PolicyViolationError(
                "Server origin is not registered or is stale",
                stage="intake",
                code="scope-denied",
            )
        if expected_tree_hash is not None and entry.tree_hash != expected_tree_hash:
            raise IntegrityError(
                "Registered server tree_hash does not match expected build",
                stage="intake",
                code="integrity-error",
            )
        entry.snapshot.verify_integrity()
        return entry

    def active_origins(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._by_origin))


class _BoundedLoopbackHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True


class _SnapshotHttpHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(
        self,
        *args: Any,
        snapshot: BuildSnapshot,
        csp_header: str,
        records: list[ServerRequestRecord],
        records_lock: threading.Lock,
        **kwargs: Any,
    ) -> None:
        self._snapshot = snapshot
        self._csp_header = csp_header
        self._records = records
        self._records_lock = records_lock
        super().__init__(*args, **kwargs)

    def _record(self, method: str, status: int, *, allowed: bool) -> None:
        with self._records_lock:
            self._records.append(
                ServerRequestRecord(
                    method=method,
                    raw_target=self.path,
                    status=status,
                    allowed=allowed,
                )
            )

    def _reject(self, status: HTTPStatus, message: str) -> None:
        body = message.encode("utf-8")
        self._record(self.command, int(status), allowed=False)
        self.send_response(int(status))
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", self._csp_header)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if status == HTTPStatus.METHOD_NOT_ALLOWED:
            self.send_header("Allow", "GET")
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _serve_get(self) -> None:
        raw = self.path
        if "?" in raw or "#" in raw or "\\" in raw or "\x00" in raw:
            self._reject(HTTPStatus.BAD_REQUEST, "Disallowed target syntax")
            return
        decoded = unquote(raw)
        if (
            "?" in decoded
            or "#" in decoded
            or "\\" in decoded
            or "\x00" in decoded
            or not decoded.startswith("/")
        ):
            self._reject(HTTPStatus.BAD_REQUEST, "Disallowed target path")
            return
        rel = decoded.lstrip("/")
        if not rel or rel.endswith("/"):
            self._reject(HTTPStatus.NOT_FOUND, "Directory listing disabled")
            return
        segments = rel.split("/")
        if any(seg in ("", ".", "..") or seg.startswith(".") for seg in segments):
            self._reject(HTTPStatus.FORBIDDEN, "Path traversal or hidden path denied")
            return

        asset = self._snapshot.get_asset(rel)
        if asset is None:
            self._reject(HTTPStatus.NOT_FOUND, "Asset not in build manifest")
            return

        self._record("GET", int(HTTPStatus.OK), allowed=True)
        self.send_response(int(HTTPStatus.OK))
        self.send_header("Content-Type", asset.mime)
        self.send_header("Content-Length", str(asset.size))
        self.send_header("Content-Security-Policy", self._csp_header)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(asset.data)

    def do_GET(self) -> None:
        self._serve_get()

    def do_HEAD(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Only GET is allowed")

    def do_POST(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Write methods disabled")

    def do_PUT(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Write methods disabled")

    def do_PATCH(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Write methods disabled")

    def do_DELETE(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Write methods disabled")

    def do_OPTIONS(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Only GET is allowed")

    def do_CONNECT(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "Tunneling disabled")

    def do_TRACE(self) -> None:
        self._reject(HTTPStatus.METHOD_NOT_ALLOWED, "TRACE disabled")

    def log_message(self, format: str, *args: Any) -> None:
        return


class SnapshotHttpServer:
    """Single-build loopback HTTP server serving strictly prevalidated snapshot bytes."""

    def __init__(
        self,
        snapshot: BuildSnapshot,
        *,
        registry: StaticServerRegistry | None = None,
        role: ServerRole = "standalone",
        allow_inline_assets: bool = False,
        port: int = 0,
    ) -> None:
        snapshot.verify_integrity()
        self.snapshot = snapshot
        self.registry = registry
        self.role = role
        self.port = port
        self.csp_header = build_csp_header(allow_inline_assets=allow_inline_assets)
        self._records: list[ServerRequestRecord] = []
        self._records_lock = threading.Lock()
        self._httpd: _BoundedLoopbackHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._origin: str | None = None

    @property
    def origin(self) -> str:
        if self._origin is None:
            raise PolicyViolationError(
                "Server is not running",
                stage="intake",
                code="scope-denied",
            )
        return self._origin

    @property
    def entry_url(self) -> str:
        return f"{self.origin}/{self.snapshot.build_ref.entry}"

    @property
    def allowed_paths(self) -> tuple[str, ...]:
        return tuple(entry.path for entry in self.snapshot.manifest.assets)

    def requests(self) -> tuple[ServerRequestRecord, ...]:
        with self._records_lock:
            return tuple(self._records)

    def start(self) -> SnapshotHttpServer:
        if self._httpd is not None:
            return self
        self.snapshot.verify_integrity()
        handler = partial(
            _SnapshotHttpHandler,
            snapshot=self.snapshot,
            csp_header=self.csp_header,
            records=self._records,
            records_lock=self._records_lock,
        )
        httpd = _BoundedLoopbackHTTPServer(("127.0.0.1", self.port), handler)
        host, port = httpd.server_address
        origin = f"http://{host}:{port}"
        thread = threading.Thread(
            target=httpd.serve_forever,
            name=f"fw-static-{port}",
            daemon=True,
        )
        thread.start()
        self._httpd = httpd
        self._thread = thread
        self._origin = origin
        if self.registry is not None:
            try:
                self.registry.register(
                    RegisteredServer(
                        origin=origin,
                        entry_url=f"{origin}/{self.snapshot.build_ref.entry}",
                        build_id=self.snapshot.build_ref.id,
                        tree_hash=self.snapshot.manifest.tree_hash,
                        role=self.role,
                        snapshot=self.snapshot,
                        csp_header=self.csp_header,
                    )
                )
            except Exception:
                self.close()
                raise
        return self

    def close(self) -> None:
        origin = self._origin
        httpd = self._httpd
        thread = self._thread
        self._origin = None
        self._httpd = None
        self._thread = None
        if self.registry is not None and origin is not None:
            self.registry.unregister(origin)
        if httpd is not None:
            try:
                httpd.shutdown()
            finally:
                httpd.server_close()
        if thread is not None:
            thread.join(timeout=2.0)

    def __enter__(self) -> SnapshotHttpServer:
        return self.start()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


def allowed_manifest_urls(
    origin: str, manifest_paths: Mapping[str, Any] | tuple[str, ...]
) -> tuple[str, ...]:
    """Return sorted exact allowed same-origin URLs for a registered build manifest."""
    paths = tuple(manifest_paths.keys()) if isinstance(manifest_paths, Mapping) else manifest_paths
    return tuple(f"{origin}/{p}" for p in sorted(paths))
