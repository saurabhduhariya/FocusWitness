"""Real Chromium controls for rejected entry URLs and incomplete observations."""

import pytest

from focuswitness._cli_assets import packaged_fixture
from focuswitness.browser import BrowserWorkerClient
from focuswitness.config import RuntimeCaps
from focuswitness.errors import BrowserBoundaryError, PolicyViolationError
from focuswitness.server import SnapshotHttpServer, StaticServerRegistry

pytestmark = pytest.mark.browser


def test_entry_validation_has_no_worker_or_network_effect():
    candidate = packaged_fixture("dev/candidate", "candidate")
    reference = packaged_fixture("dev/reference", "reference")
    registry = StaticServerRegistry()
    with (
        SnapshotHttpServer(candidate, registry=registry, role="candidate") as allowed,
        SnapshotHttpServer(reference, role="reference") as recorder,
        BrowserWorkerClient() as worker,
    ):
        destinations = (
            "https://example.invalid/index.html",
            recorder.entry_url,
            allowed.entry_url + "?unreviewed=1",
            allowed.entry_url + "#unreviewed",
            allowed.origin + "/app.js",
            allowed.origin + "/../index.html",
            allowed.entry_url.replace("127.0.0.1", "localhost"),
            allowed.entry_url.replace("http:", "file:"),
        )
        for url in destinations:
            with pytest.raises(PolicyViolationError) as rejected:
                worker.open_session(url, registry=registry)
            assert rejected.value.failure.code == "scope-denied", url
            assert worker.pid is None
        assert allowed.requests() == recorder.requests() == ()

        worker.open_session(allowed.entry_url, registry=registry)
        observation = worker.observe()
        assert observation.stage == "initial" and observation.dialog is None
        assert observation.controls and all(item.allowed for item in allowed.requests())
        assert recorder.requests() == ()


def test_observation_cap_refuses_to_issue_partial_inventory():
    build = packaged_fixture("dev/candidate", "candidate")
    registry = StaticServerRegistry()
    caps = RuntimeCaps().tighten(max_eligible_controls=1)
    with (
        SnapshotHttpServer(build, registry=registry, role="candidate") as server,
        BrowserWorkerClient(caps=caps) as worker,
    ):
        worker.open_session(server.entry_url, registry=registry)
        with pytest.raises(BrowserBoundaryError) as rejected:
            worker.observe()
        assert rejected.value.failure.code == "budget-exhausted"
        assert all(request.allowed for request in server.requests())
