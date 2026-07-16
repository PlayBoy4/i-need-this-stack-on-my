import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from fusiondesk.core import (
    BrowserAction,
    BrowserActionType,
    BrowserRuntime,
    MissionLifecycle,
    RuntimeDispatcher,
    VerificationContract,
    VerificationEvidence,
    VerificationRequest,
    VerificationState,
)
from fusiondesk.core.browser_runtime import AmbiguousBrowserTarget, UnsafeBrowserTarget


FIXTURE = b"""<!doctype html><html><head><title>FusionDesk Browser Test</title></head><body>
<h1>FusionDesk Browser Control Proof</h1>
<p id="status">Browser proof ready</p>
<button id="proof" type="button" onclick="document.getElementById('status').textContent='Browser proof completed'">Run browser proof</button>
<label for="proof-input">Proof text</label><input id="proof-input" type="text">
<button type="button" disabled>Disabled action</button>
<button type="button">Duplicate action</button><button type="button">Duplicate action</button>
<p>No form was submitted.</p></body></html>"""


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/browser-control-test.html?redirect=1":
            self.send_response(302)
            self.send_header("Location", "/browser-control-test.html")
            self.end_headers()
            return
        if self.path != "/browser-control-test.html":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(FIXTURE)))
        self.end_headers()
        self.wfile.write(FIXTURE)

    def log_message(self, *_args):
        return


@pytest.fixture
def fixture_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/browser-control-test.html"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def action(action_type, *, action_id=None, target=None, value=None, approval_required=False, timeout=10):
    return BrowserAction(
        action_id=action_id or action_type.casefold(),
        session_id="",
        action_type=action_type,
        target=target,
        value=value,
        expected_result={},
        approval_required=approval_required,
        timeout_seconds=timeout,
    )


def test_runtime_detection_reports_real_chrome_or_missing_runtime():
    status = BrowserRuntime.detect_runtime()
    assert status["state"] in {"LIVE", "MISSING_RUNTIME"}
    assert bool(status["binary"]) is (status["state"] == "LIVE")


def test_missing_runtime_state_never_fabricates_session(tmp_path):
    runtime = BrowserRuntime(root=tmp_path, chrome_path=str(tmp_path / "missing-chrome"))
    result = runtime.execute(action("SESSION_CREATE"), mission_id="mission-missing")
    assert result.state == "FAILED"
    assert result.evidence["failure_code"] == "MISSING_RUNTIME"
    assert runtime.sessions == {}


def test_real_chrome_session_navigation_inspection_interaction_and_evidence(tmp_path, fixture_server):
    if BrowserRuntime.detect_runtime()["state"] != "LIVE":
        pytest.skip("Chrome/Chromium is not installed")
    runtime = BrowserRuntime(root=tmp_path)
    mission_id = "mission-browser-live"
    created = runtime.execute(action("SESSION_CREATE", action_id="create"), mission_id=mission_id)
    session_id = created.evidence["session"]["session_id"]
    assert created.state == "COMPLETED"
    assert created.evidence["process_alive"] is True

    navigated = runtime.execute(
        action("NAVIGATE", action_id="navigate", target={"allow_loopback": True}, value=fixture_server),
        mission_id=mission_id,
    )
    assert navigated.state == "COMPLETED"
    assert navigated.after_observation.url == fixture_server
    assert navigated.after_observation.title == "FusionDesk Browser Test"

    inspected = runtime.execute(action("INSPECT", action_id="inspect"), mission_id=mission_id)
    assert "FusionDesk Browser Control Proof" in inspected.after_observation.visible_text
    assert "Browser proof ready" in inspected.after_observation.visible_text
    assert inspected.after_observation.accessibility_snapshot

    initial_shot = runtime.execute(action("SCREENSHOT", action_id="initial-shot"), mission_id=mission_id)
    initial_path = Path(initial_shot.evidence["screenshot_path"])
    assert initial_path.stat().st_size > 0
    assert hashlib.sha256(initial_path.read_bytes()).hexdigest() == initial_shot.evidence["screenshot_sha256"]

    clicked = runtime.execute(
        action("CLICK", action_id="click", target={"role": "button", "name": "Run browser proof"}),
        mission_id=mission_id,
    )
    assert clicked.state == "COMPLETED"
    assert clicked.evidence["observable_change"] is True
    assert "Browser proof completed" in clicked.after_observation.visible_text
    assert clicked.before_observation.content_hash != clicked.after_observation.content_hash

    typed = runtime.execute(
        action(
            "TYPE",
            action_id="type",
            target={"role": "textbox", "label": "Proof text"},
            value="FusionDesk browser execution proof",
        ),
        mission_id=mission_id,
    )
    assert typed.state == "COMPLETED"
    assert typed.evidence["field_value_verified"] is True
    assert typed.evidence["submission_occurred"] is False

    scrolled = runtime.execute(action("SCROLL", action_id="scroll", value=200), mission_id=mission_id)
    assert scrolled.state == "COMPLETED"
    assert scrolled.after_observation.url == fixture_server

    ambiguous = runtime.execute(
        action("CLICK", action_id="ambiguous", target={"role": "button", "name": "Duplicate action"}),
        mission_id=mission_id,
    )
    assert ambiguous.state == "FAILED"
    assert ambiguous.evidence["failure_code"] == AmbiguousBrowserTarget.code
    assert "candidates" in ambiguous.failure_reason

    disabled = runtime.execute(
        action("CLICK", action_id="disabled", target={"role": "button", "name": "Disabled action"}),
        mission_id=mission_id,
    )
    assert disabled.state == "FAILED"
    assert "No visible, enabled target" in disabled.failure_reason

    final_shot = runtime.execute(action("SCREENSHOT", action_id="final-shot"), mission_id=mission_id)
    assert final_shot.evidence["screenshot_sha256"] != initial_shot.evidence["screenshot_sha256"]

    redirected = runtime.execute(
        action("NAVIGATE", action_id="redirect", target={"allow_loopback": True}, value=f"{fixture_server}?redirect=1"),
        mission_id=mission_id,
    )
    assert redirected.state == "COMPLETED"
    assert redirected.evidence["redirected"] is True
    assert redirected.evidence["final_url"] == fixture_server

    closed = runtime.execute(action("SESSION_CLOSE", action_id="close"), mission_id=mission_id)
    assert closed.state == "COMPLETED"
    assert closed.evidence["closed"] is True
    assert session_id not in runtime.sessions


def test_unsafe_scheme_and_private_network_are_blocked():
    with pytest.raises(UnsafeBrowserTarget):
        BrowserRuntime._validate_url("file:///etc/passwd", allow_loopback=False)
    with pytest.raises(UnsafeBrowserTarget):
        BrowserRuntime._validate_url("http://127.0.0.1/private", allow_loopback=True)
    with pytest.raises(UnsafeBrowserTarget):
        BrowserRuntime._validate_url("http://user:pass@example.com/", allow_loopback=False)


def test_approved_loopback_is_restricted_to_fixture_path():
    BrowserRuntime._validate_url("http://127.0.0.1:4899", allow_loopback=True)
    BrowserRuntime._validate_url("http://127.0.0.1:4899/", allow_loopback=True)
    BrowserRuntime._validate_url("http://127.0.0.1:4899/browser-control-test.html", allow_loopback=True)
    with pytest.raises(UnsafeBrowserTarget):
        BrowserRuntime._validate_url("http://127.0.0.1:4899/api/system/health", allow_loopback=True)


def test_external_typing_and_consequential_click_require_approval(tmp_path):
    runtime = BrowserRuntime(root=tmp_path)
    session = type("Session", (), {"current_url": "https://example.com/form"})()
    external_type = action("TYPE", target={"role": "textbox", "label": "Message"}, value="draft")
    submit = action("CLICK", target={"role": "button", "name": "Submit payment"})
    assert "approval" in runtime._approval_reason(external_type, session).casefold()
    assert "approval" in runtime._approval_reason(submit, session).casefold()


def test_secret_entry_is_blocked_and_result_does_not_echo_value(tmp_path, fixture_server):
    if BrowserRuntime.detect_runtime()["state"] != "LIVE":
        pytest.skip("Chrome/Chromium is not installed")
    runtime = BrowserRuntime(root=tmp_path)
    runtime.execute(action("SESSION_CREATE", action_id="secret-create"), mission_id="mission-secret")
    runtime.execute(action("NAVIGATE", action_id="secret-nav", target={"allow_loopback": True}, value=fixture_server), mission_id="mission-secret")
    secret = "do-not-persist-this-secret"
    result = runtime.execute(
        action("TYPE", action_id="secret-type", target={"role": "textbox", "label": "Password"}, value=secret),
        mission_id="mission-secret",
    )
    runtime.close_all()
    assert result.state == "FAILED"
    assert secret not in json.dumps(result.to_dict())


def test_navigation_timeout_returns_failure_without_success_claim(tmp_path, monkeypatch):
    runtime = BrowserRuntime(root=tmp_path)
    fake_public = type("Public", (), {"session_id": "s", "current_url": "about:blank", "title": "", "updated_at": "", "approval_state": "NOT_REQUIRED"})()
    class FakeCDP:
        def command(self, *_args, **_kwargs):
            return {}
        def wait_event(self, *_args, **_kwargs):
            raise TimeoutError("timeout")
    fake_live = type("Live", (), {"public": fake_public, "process": type("P", (), {"poll": lambda self: None})(), "cdp": FakeCDP(), "action_ids": set()})()
    runtime.sessions["s"] = fake_live
    runtime.mission_sessions["m"] = "s"
    monkeypatch.setattr(runtime, "observe", lambda _live: type("Obs", (), {"url": "about:blank", "title": "", "visible_text": "", "interactable_elements": (), "accessibility_snapshot": (), "screenshot_path": None, "content_hash": "x", "observed_at": "now"})())
    monkeypatch.setattr(runtime, "_validate_url", lambda *_args, **_kwargs: None)
    result = runtime.execute(action("NAVIGATE", action_id="timeout", value="https://example.com", timeout=0.1), mission_id="m")
    assert result.state == "FAILED"
    assert result.evidence["failure_code"] == "NAVIGATION_TIMEOUT"


def test_lifecycle_persists_browser_state_and_evidence(tmp_path):
    lifecycle = MissionLifecycle(tmp_path)
    mission = lifecycle.initialize({"id": "browser-life", "user_goal": "browser proof"})
    mission["runtime_steps"] = [{"step_id": "step-01", "step_type": "browser_action", "inputs": {"action_type": "SESSION_CREATE"}, "status": "pending"}]
    lifecycle.checkpoint_before_step(mission, 0)
    result = {
        **mission["runtime_steps"][0],
        "status": "completed",
        "output": {},
        "verification": {"state": "VERIFIED", "capability_used": "browser.session.create"},
        "proof": {
            "browser_action_type": "SESSION_CREATE",
            "browser_action_id": "create",
            "session": {"session_id": "browser-test", "state": "ACTIVE", "current_url": "about:blank"},
            "screenshot_path": str(tmp_path / "proof.png"),
        },
    }
    lifecycle.checkpoint_after_step(mission, 0, result)
    loaded = lifecycle.load("browser-life")
    assert loaded["browser_session"]["session_id"] == "browser-test"
    assert loaded["completed_browser_actions"] == ["create"]
    assert loaded["browser_evidence_references"] == [str(tmp_path / "proof.png")]
    assert loaded["browser_recovery_classification"] == "restart-required"


def test_restart_recovery_never_replays_ambiguous_click(tmp_path):
    lifecycle = MissionLifecycle(tmp_path)
    mission = lifecycle.initialize({"id": "browser-recover", "user_goal": "browser proof"})
    mission.update({
        "current_state": "EXECUTING",
        "status": "executing",
        "browser_session": {"session_id": "lost", "state": "ACTIVE"},
        "runtime_steps": [{"step_id": "click", "step_type": "browser_action", "inputs": {"action_type": "CLICK"}, "status": "executing"}],
    })
    lifecycle.persist(mission)
    recovered = lifecycle.recover(mission)
    assert recovered["current_state"] == "FAILED"
    assert recovered["browser_recovery_classification"] == "failed"
    assert recovered["recovery_decision"] == "fail_safely"


def test_browser_verification_fails_when_evidence_is_missing():
    request = VerificationRequest(
        mission_id="browser-verify",
        capability_used="browser.screenshot",
        runtime_used="browser_control",
        input_summary={},
        expected_result={},
        actual_result={"status": "completed", "output": {}, "error": None},
        evidence=(VerificationEvidence("runtime_proof", "browser_control", {"proof": {"browser_state": "COMPLETED", "browser_action_type": "SCREENSHOT", "browser_action_id": "shot"}, "output": {}}),),
        verification_method="browser screenshot proof",
    )
    result = VerificationContract().verify(request)
    assert result.state is VerificationState.FAILED
    assert any(reason.code == "screenshot_missing" for reason in result.failure_reasons)


def test_runtime_dispatcher_exposes_browser_capability_mappings():
    required = {
        "browser.session.create", "browser.navigate", "browser.inspect", "browser.extract_text",
        "browser.click", "browser.type", "browser.scroll", "browser.screenshot", "browser.session.close",
    }
    assert required <= set(RuntimeDispatcher.CAPABILITY_RUNTIMES)
