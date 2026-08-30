"""Evidence-producing Chrome DevTools Protocol runtime for FusionDesk."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[2]
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/microsoft-edge",
    "/opt/google/chrome/chrome",
)
LOOPBACK_FIXTURE_PATH = "/browser-control-test.html"
LOOPBACK_FIXTURE_PATHS = {LOOPBACK_FIXTURE_PATH, "/test/design-fixtures.html"}
LOOPBACK_READONLY_PATHS = {*LOOPBACK_FIXTURE_PATHS, "/"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class BrowserActionType(str, Enum):
    SESSION_CREATE = "SESSION_CREATE"
    NAVIGATE = "NAVIGATE"
    INSPECT = "INSPECT"
    EXTRACT_TEXT = "EXTRACT_TEXT"
    CLICK = "CLICK"
    TYPE = "TYPE"
    SCROLL = "SCROLL"
    SCREENSHOT = "SCREENSHOT"
    WAIT = "WAIT"
    SESSION_CLOSE = "SESSION_CLOSE"


class BrowserActionState(str, Enum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"


@dataclass
class BrowserSession:
    session_id: str
    created_at: str
    updated_at: str
    current_url: str
    title: str
    state: str
    browser_engine: str
    viewport: Mapping[str, int]
    mission_id: str
    approval_state: str
    evidence_directory: str


@dataclass(frozen=True)
class BrowserAction:
    action_id: str
    session_id: str
    action_type: BrowserActionType | str
    target: Mapping[str, Any] | str | None = None
    value: Any = None
    expected_result: Mapping[str, Any] | str | None = None
    approval_required: bool = False
    timeout_seconds: float = 10.0


@dataclass(frozen=True)
class BrowserObservation:
    url: str
    title: str
    visible_text: str
    interactable_elements: tuple[Mapping[str, Any], ...]
    accessibility_snapshot: tuple[Mapping[str, Any], ...]
    screenshot_path: str | None
    content_hash: str
    observed_at: str


@dataclass(frozen=True)
class BrowserActionResult:
    action_id: str
    state: BrowserActionState | str
    before_observation: BrowserObservation | None
    after_observation: BrowserObservation | None
    evidence: Mapping[str, Any]
    failure_reason: str
    completed_at: str

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["state"] = self.state.value if isinstance(self.state, BrowserActionState) else str(self.state)
        return payload


class BrowserRuntimeError(RuntimeError):
    code = "BROWSER_RUNTIME_ERROR"


class MissingBrowserRuntime(BrowserRuntimeError):
    code = "MISSING_RUNTIME"


class UnsafeBrowserTarget(BrowserRuntimeError):
    code = "UNSAFE_TARGET"


class AmbiguousBrowserTarget(BrowserRuntimeError):
    code = "AMBIGUOUS_TARGET"


class BrowserNavigationTimeout(BrowserRuntimeError):
    code = "NAVIGATION_TIMEOUT"


class _WebSocket:
    """Small RFC 6455 client sufficient for the local Chrome CDP endpoint."""

    def __init__(self, url: str, timeout: float):
        parsed = urlparse(url)
        if parsed.scheme != "ws" or not parsed.hostname:
            raise BrowserRuntimeError("Chrome returned an invalid DevTools WebSocket URL.")
        self.sock = socket.create_connection((parsed.hostname, parsed.port or 80), timeout=timeout)
        self.sock.settimeout(timeout)
        self.buffer = b""
        key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        path = parsed.path or "/"
        if parsed.query:
            path += f"?{parsed.query}"
        request = (
            f"GET {path} HTTP/1.1\r\nHost: {parsed.hostname}:{parsed.port or 80}\r\n"
            f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\nOrigin: http://127.0.0.1\r\n\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        headers = self._read_until(b"\r\n\r\n")
        if b" 101 " not in headers.split(b"\r\n", 1)[0]:
            raise BrowserRuntimeError(f"Chrome rejected the DevTools WebSocket handshake: {headers[:200]!r}")

    def _read_until(self, delimiter: bytes) -> bytes:
        while delimiter not in self.buffer:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise BrowserRuntimeError("Chrome closed the DevTools connection.")
            self.buffer += chunk
        value, self.buffer = self.buffer.split(delimiter, 1)
        return value + delimiter

    def _read_exact(self, size: int) -> bytes:
        while len(self.buffer) < size:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise BrowserRuntimeError("Chrome closed the DevTools connection.")
            self.buffer += chunk
        value, self.buffer = self.buffer[:size], self.buffer[size:]
        return value

    def send_json(self, payload: Mapping[str, Any]) -> None:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        mask = secrets.token_bytes(4)
        first = bytes([0x81])
        length = len(raw)
        if length < 126:
            header = first + bytes([0x80 | length])
        elif length < 65536:
            header = first + bytes([0x80 | 126]) + struct.pack("!H", length)
        else:
            header = first + bytes([0x80 | 127]) + struct.pack("!Q", length)
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(raw))
        self.sock.sendall(header + mask + masked)

    def receive_json(self, timeout: float | None = None) -> dict[str, Any]:
        if timeout is not None:
            self.sock.settimeout(timeout)
        fragments = bytearray()
        while True:
            first, second = self._read_exact(2)
            opcode = first & 0x0F
            length = second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if second & 0x80 else b""
            data = self._read_exact(length)
            if mask:
                data = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
            if opcode == 0x8:
                raise BrowserRuntimeError("Chrome closed the DevTools WebSocket.")
            if opcode == 0x9:
                self._send_control(0xA, data)
                continue
            if opcode in {0x0, 0x1}:
                fragments.extend(data)
                if first & 0x80:
                    return json.loads(fragments.decode("utf-8"))

    def _send_control(self, opcode: int, data: bytes) -> None:
        mask = secrets.token_bytes(4)
        masked = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
        self.sock.sendall(bytes([0x80 | opcode, 0x80 | len(data)]) + mask + masked)

    def close(self) -> None:
        try:
            self._send_control(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class _CDPClient:
    def __init__(self, websocket_url: str, timeout: float):
        self.websocket = _WebSocket(websocket_url, timeout)
        self.timeout = timeout
        self.next_id = 1
        self.events: list[dict[str, Any]] = []

    def command(self, method: str, params: Mapping[str, Any] | None = None, timeout: float | None = None) -> dict[str, Any]:
        command_id = self.next_id
        self.next_id += 1
        self.websocket.send_json({"id": command_id, "method": method, "params": dict(params or {})})
        deadline = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < deadline:
            message = self.websocket.receive_json(max(0.1, deadline - time.monotonic()))
            if message.get("id") == command_id:
                if message.get("error"):
                    raise BrowserRuntimeError(f"CDP {method} failed: {message['error']}")
                return dict(message.get("result") or {})
            if message.get("method"):
                self.events.append(message)
        raise BrowserNavigationTimeout(f"CDP command timed out: {method}")

    def wait_event(self, method: str, timeout: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for index, event in enumerate(self.events):
                if event.get("method") == method:
                    return self.events.pop(index)
            message = self.websocket.receive_json(max(0.1, deadline - time.monotonic()))
            if message.get("method") == method:
                return message
            if message.get("method"):
                self.events.append(message)
        raise BrowserNavigationTimeout(f"Timed out waiting for browser event {method}.")

    def evaluate(self, expression: str) -> Any:
        result = self.command(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
        )
        if result.get("exceptionDetails"):
            raise BrowserRuntimeError(f"Browser evaluation failed: {result['exceptionDetails']}")
        return ((result.get("result") or {}).get("value"))

    def close(self) -> None:
        self.websocket.close()


@dataclass
class _LiveSession:
    public: BrowserSession
    process: subprocess.Popen[bytes]
    cdp: _CDPClient
    profile: tempfile.TemporaryDirectory[str]
    action_ids: set[str] = field(default_factory=set)


class BrowserRuntime:
    """Owns process-local browser sessions and durable evidence artifacts."""

    def __init__(self, *, root: Path | str = ROOT, chrome_path: str | None = None):
        self.root = Path(root).resolve()
        self.chrome_path = chrome_path or self.detect_runtime().get("binary")
        self.sessions: dict[str, _LiveSession] = {}
        self.mission_sessions: dict[str, str] = {}
        self.last_verified_at: str | None = None
        self.verified_actions: set[str] = set()

    @classmethod
    def detect_runtime(cls) -> dict[str, Any]:
        candidates = [
            os.environ.get("FUSIONDESK_BROWSER"),
            shutil.which("google-chrome"),
            shutil.which("google-chrome-stable"),
            shutil.which("chromium"),
            shutil.which("chromium-browser"),
            shutil.which("microsoft-edge"),
            shutil.which("msedge"),
            *CHROME_PATHS,
        ]
        binary = next((str(Path(item)) for item in candidates if item and Path(item).is_file() and os.access(item, os.X_OK)), None)
        return {
            "state": "LIVE" if binary else "MISSING_RUNTIME",
            "browser_engine": "chrome_cdp" if binary else None,
            "binary": binary,
            "adapter": "fusiondesk.core.browser_runtime:BrowserRuntime",
        }

    def status(self) -> dict[str, Any]:
        detected = self.detect_runtime()
        return {
            **detected,
            "active_sessions": len(self.sessions),
            "last_verified_at": self.last_verified_at,
            "verified_actions": sorted(self.verified_actions),
            "recovery_classification": "restart-required",
        }

    def set_viewport(self, session_id: str, *, mission_id: str, width: int, height: int, mobile: bool = False) -> dict[str, Any]:
        live = self._resolve_session(session_id, mission_id)
        if width < 240 or height < 320:
            raise BrowserRuntimeError("Viewport dimensions are below the supported QA minimum.")
        live.cdp.command(
            "Emulation.setDeviceMetricsOverride",
            {"width": int(width), "height": int(height), "deviceScaleFactor": 1, "mobile": bool(mobile)},
        )
        live.public.viewport = {"width": int(width), "height": int(height)}
        live.public.updated_at = utc_now()
        return {"width": int(width), "height": int(height), "mobile": bool(mobile), "updated_at": live.public.updated_at}

    def set_reduced_motion(self, session_id: str, *, mission_id: str, enabled: bool = True) -> dict[str, Any]:
        live = self._resolve_session(session_id, mission_id)
        features = [{"name": "prefers-reduced-motion", "value": "reduce" if enabled else "no-preference"}]
        live.cdp.command("Emulation.setEmulatedMedia", {"media": "", "features": features})
        return {"reduced_motion": bool(enabled), "features": features, "updated_at": utc_now()}

    def set_page_zoom(self, session_id: str, *, mission_id: str, zoom: float) -> dict[str, Any]:
        if zoom < 1.0 or zoom > 2.0:
            raise BrowserRuntimeError("Design QA page zoom must be between 100% and 200%.")
        live = self._resolve_session(session_id, mission_id)
        original_width = int(live.public.viewport["width"])
        original_height = int(live.public.viewport["height"])
        effective_width = max(240, round(original_width / zoom))
        effective_height = max(320, round(original_height / zoom))
        live.cdp.command(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": effective_width,
                "height": effective_height,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )
        result = live.cdp.evaluate(
            f"""(() => {{
              return {{
                zoom: {float(zoom)!r},
                text_length: (document.body.innerText || '').trim().length,
                scroll_width: document.documentElement.scrollWidth,
                viewport_width: window.innerWidth,
                viewport_height: window.innerHeight
              }};
            }})()"""
        )
        return {
            **dict(result or {}),
            "source_viewport": {"width": original_width, "height": original_height},
            "effective_viewport": {"width": effective_width, "height": effective_height},
        }

    def evaluate_readonly(self, session_id: str, *, mission_id: str, expression: str) -> Any:
        """Evaluate bounded read-only QA observations in an owned browser session."""

        forbidden = ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "document.cookie", ".click(", ".submit(", ".remove(")
        if any(token in expression for token in forbidden):
            raise UnsafeBrowserTarget("Read-only browser evaluation rejected a mutating or storage/network expression.")
        live = self._resolve_session(session_id, mission_id)
        return live.cdp.evaluate(expression)

    def measure_zoom(self, session_id: str, *, mission_id: str, zoom: float = 2.0) -> dict[str, Any]:
        """Temporarily apply bounded page zoom, record layout evidence, then restore it."""

        if zoom < 1.0 or zoom > 2.0:
            raise BrowserRuntimeError("Accessibility QA zoom must be between 100% and 200%.")
        live = self._resolve_session(session_id, mission_id)
        original_width = int(live.public.viewport["width"])
        original_height = int(live.public.viewport["height"])
        effective_width = max(240, round(original_width / zoom))
        effective_height = max(320, round(original_height / zoom))
        live.cdp.command(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": effective_width,
                "height": effective_height,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )
        try:
            result = live.cdp.evaluate(
                f"""(() => {{
                  const root = document.documentElement;
                  const main = document.querySelector('main,[role="main"]');
                  const command = document.querySelector('#executiveForm');
                  const visible = element => {{
                    if (!element) return false;
                    const rect = element.getBoundingClientRect();
                    const style = getComputedStyle(element);
                    return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
                  }};
                  const commandRect = command ? command.getBoundingClientRect() : null;
                  return {{
                    zoom: {float(zoom)!r},
                    text_length: (document.body.innerText || '').trim().length,
                    main_visible: visible(main),
                    command_visible: visible(command),
                    command_rect: commandRect ? {{x: commandRect.x, y: commandRect.y, width: commandRect.width, height: commandRect.height}} : null,
                    viewport_width: window.innerWidth,
                    viewport_height: window.innerHeight,
                    scroll_width: root.scrollWidth
                  }};
                }})()"""
            )
            return {
                **dict(result or {}),
                "source_viewport": {"width": original_width, "height": original_height},
                "effective_viewport": {"width": effective_width, "height": effective_height},
            }
        finally:
            live.cdp.command(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": original_width,
                    "height": original_height,
                    "deviceScaleFactor": 1,
                    "mobile": original_width < 700,
                },
            )

    def execute(self, action: BrowserAction, *, mission_id: str) -> BrowserActionResult:
        action_type = action.action_type if isinstance(action.action_type, BrowserActionType) else BrowserActionType(str(action.action_type))
        events: list[dict[str, Any]] = []
        before: BrowserObservation | None = None
        after: BrowserObservation | None = None
        evidence: dict[str, Any] = {"action_type": action_type.value, "events": events}
        try:
            if action_type is BrowserActionType.SESSION_CREATE:
                events.append(self._event("browser.action.started", "Started SESSION_CREATE.", action_id=action.action_id))
                session = self.create_session(mission_id=mission_id, timeout=action.timeout_seconds, events=events)
                evidence.update({"session": asdict(session), "process_alive": True})
                self._mark_verified(action_type)
                events.append(self._event("browser.action.completed", "Completed SESSION_CREATE.", action_id=action.action_id))
                return self._result(action, BrowserActionState.COMPLETED, None, None, evidence)

            live = self._resolve_session(action.session_id, mission_id)
            if action.action_id in live.action_ids:
                raise BrowserRuntimeError(f"Browser action {action.action_id} was already executed; ambiguous replay blocked.")
            live.action_ids.add(action.action_id)
            before = self.observe(live)
            approval_reason = self._approval_reason(action, live.public)
            if approval_reason:
                live.public.approval_state = "PENDING"
                events.append(self._event("browser.approval.required", approval_reason, action_id=action.action_id))
                evidence.update({"approval_required": True, "approval_reason": approval_reason})
                return self._result(action, BrowserActionState.WAITING_FOR_APPROVAL, before, before, evidence, approval_reason)

            events.append(self._event("browser.action.started", f"Started {action_type.value}.", action_id=action.action_id))
            if action_type is BrowserActionType.NAVIGATE:
                requested = str(action.value or action.target or "").strip()
                allow_loopback = bool((action.target if isinstance(action.target, Mapping) else {}).get("allow_loopback"))
                self._validate_url(requested, allow_loopback=allow_loopback)
                events.append(self._event("browser.navigation.started", "Browser navigation started.", requested_url=requested))
                navigation = live.cdp.command("Page.navigate", {"url": requested}, timeout=action.timeout_seconds)
                if navigation.get("errorText"):
                    raise BrowserRuntimeError(f"Browser navigation failed: {navigation['errorText']}")
                if navigation.get("isDownload"):
                    raise UnsafeBrowserTarget("Browser navigation attempted a download.")
                try:
                    live.cdp.wait_event("Page.loadEventFired", action.timeout_seconds)
                except BrowserNavigationTimeout:
                    ready_state = str(live.cdp.evaluate("document.readyState") or "")
                    if ready_state not in {"interactive", "complete"}:
                        raise
                    events.append(
                        self._event(
                            "browser.navigation.ready_state_confirmed",
                            "Load event was not observed, but rendered document readiness was confirmed.",
                            ready_state=ready_state,
                        )
                    )
                after = self.observe(live)
                self._validate_url(after.url, allow_loopback=allow_loopback)
                evidence.update({"requested_url": requested, "final_url": after.url, "load_success": True, "redirected": requested != after.url})
                events.append(self._event("browser.navigation.completed", "Browser navigation completed.", final_url=after.url))
            elif action_type in {BrowserActionType.INSPECT, BrowserActionType.EXTRACT_TEXT}:
                after = before
                evidence.update({"visible_text_length": len(after.visible_text), "interactable_count": len(after.interactable_elements)})
                events.append(self._event("browser.inspection.completed", "Rendered page inspection completed."))
            elif action_type is BrowserActionType.CLICK:
                target = self._resolve_target(before, action.target)
                evidence["resolved_target"] = target
                events.append(self._event("browser.target.resolved", "Unique click target resolved.", target=target))
                selector = json.dumps(str(target["selector"]))
                clicked = live.cdp.evaluate(
                    f"(() => {{ const e=document.querySelector({selector}); if(!e) return false; e.click(); return true; }})()"
                )
                if clicked is not True:
                    raise BrowserRuntimeError("Resolved click target disappeared before the action.")
                time.sleep(0.1)
                after = self.observe(live)
                evidence["observable_change"] = before.content_hash != after.content_hash
                if not evidence["observable_change"]:
                    raise BrowserRuntimeError("Click completed but produced no expected observable page change.")
            elif action_type is BrowserActionType.TYPE:
                target = self._resolve_target(before, action.target, require_editable=True)
                if str(target.get("type") or "").casefold() == "password":
                    raise UnsafeBrowserTarget("Password and secret entry are not implemented.")
                evidence["resolved_target"] = target
                events.append(self._event("browser.target.resolved", "Unique editable target resolved.", target=target))
                selector = json.dumps(str(target["selector"]))
                value = str(action.value or "")
                encoded = json.dumps(value)
                typed = live.cdp.evaluate(
                    "(() => {"
                    f"const e=document.querySelector({selector}); if(!e) return null;"
                    "const p=Object.getPrototypeOf(e); const d=Object.getOwnPropertyDescriptor(p,'value');"
                    f"if(d&&d.set) d.set.call(e,{encoded}); else e.value={encoded};"
                    "e.dispatchEvent(new Event('input',{bubbles:true}));"
                    "e.dispatchEvent(new Event('change',{bubbles:true}));"
                    "return {value:e.value,formSubmitted:false}; })()"
                )
                after = self.observe(live)
                evidence.update({
                    "field_value": "[REDACTED]" if self._looks_secret(action.target) else (typed or {}).get("value"),
                    "field_value_verified": bool(typed and typed.get("value") == value),
                    "submission_occurred": False,
                    "value_redacted": self._looks_secret(action.target),
                })
            elif action_type is BrowserActionType.SCROLL:
                amount = int(action.value or 600)
                live.cdp.evaluate(f"window.scrollBy(0,{amount}); true")
                after = self.observe(live)
                evidence["scroll_y"] = live.cdp.evaluate("window.scrollY")
            elif action_type is BrowserActionType.SCREENSHOT:
                after = before
                screenshot_path, digest, size = self._capture_screenshot(live, action.action_id)
                after = BrowserObservation(**{**asdict(after), "screenshot_path": screenshot_path})
                evidence.update({"screenshot_path": screenshot_path, "screenshot_sha256": digest, "screenshot_bytes": size, "associated_url": after.url, "observed_at": after.observed_at})
                events.append(self._event("browser.screenshot.captured", "Browser screenshot captured.", path=screenshot_path, sha256=digest))
            elif action_type is BrowserActionType.WAIT:
                time.sleep(min(max(float(action.value or 0.1), 0.0), action.timeout_seconds))
                after = self.observe(live)
            elif action_type is BrowserActionType.SESSION_CLOSE:
                after = before
                self.close_session(live.public.session_id, events=events)
                evidence.update({"session_id": live.public.session_id, "closed": True})
                self._mark_verified(action_type)
                events.append(self._event("browser.action.completed", "Completed SESSION_CLOSE.", action_id=action.action_id))
                return self._result(action, BrowserActionState.COMPLETED, before, after, evidence)
            else:
                raise BrowserRuntimeError(f"Unsupported browser action: {action_type.value}")

            live.public.current_url = after.url if after else live.public.current_url
            live.public.title = after.title if after else live.public.title
            live.public.updated_at = utc_now()
            events.append(self._event("browser.action.completed", f"Completed {action_type.value}.", action_id=action.action_id))
            self._mark_verified(action_type)
            return self._result(action, BrowserActionState.COMPLETED, before, after, evidence)
        except (BrowserRuntimeError, socket.timeout, TimeoutError) as exc:
            if isinstance(exc, (socket.timeout, TimeoutError)):
                exc = BrowserNavigationTimeout("Browser action timed out.")
            evidence["failure_code"] = getattr(exc, "code", "BROWSER_RUNTIME_ERROR")
            events.append(self._event("browser.action.failed", str(exc), action_id=action.action_id))
            return self._result(action, BrowserActionState.FAILED, before, after, evidence, str(exc))

    def create_session(self, *, mission_id: str, timeout: float, events: list[dict[str, Any]]) -> BrowserSession:
        if not self.chrome_path or not Path(self.chrome_path).is_file():
            raise MissingBrowserRuntime("Chrome/Chromium runtime is not installed.")
        existing_id = self.mission_sessions.get(mission_id)
        if existing_id and existing_id in self.sessions:
            raise BrowserRuntimeError(f"Mission {mission_id} already owns browser session {existing_id}.")
        profile = tempfile.TemporaryDirectory(prefix="fusiondesk-browser-")
        process = subprocess.Popen(
            [
                self.chrome_path,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-sync",
                "--remote-debugging-port=0",
                "--remote-allow-origins=*",
                f"--user-data-dir={profile.name}",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=(os.name != "nt"),
        )
        try:
            port_file = Path(profile.name) / "DevToolsActivePort"
            deadline = time.monotonic() + timeout
            port_lines: list[str] = []
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise MissingBrowserRuntime("Chrome exited before creating its DevTools endpoint.")
                if port_file.exists():
                    try:
                        port_lines = port_file.read_text(encoding="utf-8").splitlines()
                    except OSError:
                        port_lines = []
                    if port_lines and port_lines[0].strip():
                        break
                time.sleep(0.05)
            if not port_lines:
                raise BrowserNavigationTimeout("Chrome DevTools endpoint did not start in time.")
            try:
                port = int(port_lines[0])
            except (TypeError, ValueError) as exc:
                raise MissingBrowserRuntime("Chrome DevTools endpoint returned an invalid port record.") from exc
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=timeout) as response:
                targets = json.loads(response.read().decode("utf-8"))
            target = next((item for item in targets if item.get("type") == "page"), None)
            if not target or not target.get("webSocketDebuggerUrl"):
                raise MissingBrowserRuntime("Chrome did not expose a controllable page target.")
            cdp = _CDPClient(str(target["webSocketDebuggerUrl"]), timeout)
            for domain in ("Page.enable", "Runtime.enable", "DOM.enable", "Accessibility.enable"):
                cdp.command(domain)
            try:
                cdp.command("Browser.setDownloadBehavior", {"behavior": "deny"})
            except BrowserRuntimeError:
                pass
        except Exception:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
            profile.cleanup()
            raise

        session_id = f"browser-{uuid.uuid4().hex[:12]}"
        evidence_dir = self.root / "flint" / "memory" / "browser_evidence" / mission_id / session_id
        evidence_dir.mkdir(parents=True, exist_ok=True)
        created = utc_now()
        public = BrowserSession(
            session_id=session_id,
            created_at=created,
            updated_at=created,
            current_url="about:blank",
            title="",
            state="ACTIVE",
            browser_engine="chrome_cdp",
            viewport={"width": 1280, "height": 900},
            mission_id=mission_id,
            approval_state="NOT_REQUIRED",
            evidence_directory=str(evidence_dir),
        )
        cdp.command("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        self.sessions[session_id] = _LiveSession(public, process, cdp, profile)
        self.mission_sessions[mission_id] = session_id
        events.append(self._event("browser.session.created", "Browser session created.", session_id=session_id, browser_engine="chrome_cdp"))
        return public

    def observe(self, live: _LiveSession) -> BrowserObservation:
        page = live.cdp.evaluate(_OBSERVE_SCRIPT)
        if not isinstance(page, Mapping):
            raise BrowserRuntimeError("Rendered-page observation returned no structured evidence.")
        ax = live.cdp.command("Accessibility.getFullAXTree").get("nodes") or []
        accessibility = tuple(
            {
                "role": ((node.get("role") or {}).get("value")),
                "name": ((node.get("name") or {}).get("value")),
                "ignored": bool(node.get("ignored")),
            }
            for node in ax[:300]
            if ((node.get("role") or {}).get("value")) or ((node.get("name") or {}).get("value"))
        )
        normalized = {
            "url": str(page.get("url") or ""),
            "title": str(page.get("title") or ""),
            "visible_text": str(page.get("visibleText") or "")[:100_000],
            "interactable_elements": tuple(page.get("interactables") or []),
            "accessibility_snapshot": accessibility,
            "screenshot_path": None,
            "observed_at": utc_now(),
        }
        hash_input = json.dumps({key: value for key, value in normalized.items() if key not in {"observed_at", "screenshot_path"}}, sort_keys=True, default=list)
        return BrowserObservation(**normalized, content_hash=hashlib.sha256(hash_input.encode("utf-8")).hexdigest())

    def close_session(self, session_id: str, *, events: list[dict[str, Any]] | None = None) -> None:
        live = self.sessions.pop(session_id, None)
        if not live:
            raise BrowserRuntimeError(f"Browser session is not active: {session_id}")
        live.public.state = "CLOSED"
        live.public.updated_at = utc_now()
        live.cdp.close()
        live.process.terminate()
        try:
            live.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            live.process.kill()
            live.process.wait(timeout=2)
        live.profile.cleanup()
        self.mission_sessions.pop(live.public.mission_id, None)
        if events is not None:
            events.append(self._event("browser.session.closed", "Browser session closed.", session_id=session_id))

    def close_all(self) -> None:
        for session_id in list(self.sessions):
            try:
                self.close_session(session_id)
            except Exception:
                pass

    def recovery_classification(self, persisted: Mapping[str, Any]) -> str:
        session_id = str(persisted.get("session_id") or "")
        pending = persisted.get("pending_action") or {}
        if session_id and session_id in self.sessions:
            return "recoverable"
        if str((pending if isinstance(pending, Mapping) else {}).get("action_type") or "") == BrowserActionType.CLICK.value:
            return "failed"
        return "restart-required"

    def _resolve_session(self, session_id: str, mission_id: str) -> _LiveSession:
        resolved = session_id or self.mission_sessions.get(mission_id, "")
        live = self.sessions.get(resolved)
        if not live:
            raise BrowserRuntimeError("Browser session is not active; restart-required recovery is needed.")
        if live.process.poll() is not None:
            raise BrowserRuntimeError("Browser process exited; session recovery requires a restart.")
        return live

    def _resolve_target(self, observation: BrowserObservation, target: Mapping[str, Any] | str | None, *, require_editable: bool = False) -> dict[str, Any]:
        criteria = dict(target) if isinstance(target, Mapping) else {"text": str(target or "")}
        ignored = {"allow_loopback", "approval_granted"}
        matches = []
        for element in observation.interactable_elements:
            if any(str(element.get(key) or "").casefold() != str(value).casefold() for key, value in criteria.items() if key not in ignored and value not in {None, ""}):
                continue
            if not element.get("visible") or element.get("disabled"):
                continue
            if require_editable and not element.get("editable"):
                continue
            matches.append(dict(element))
        if not matches:
            raise BrowserRuntimeError(f"No visible, enabled target matched {criteria}.")
        if len(matches) > 1:
            candidates = [{key: item.get(key) for key in ("role", "name", "label", "id", "selector")} for item in matches]
            raise AmbiguousBrowserTarget(f"Target is ambiguous; candidates: {json.dumps(candidates, sort_keys=True)}")
        return matches[0]

    def _capture_screenshot(self, live: _LiveSession, action_id: str) -> tuple[str, str, int]:
        result = live.cdp.command("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        raw = base64.b64decode(str(result.get("data") or ""))
        if not raw:
            raise BrowserRuntimeError("Chrome returned an empty screenshot.")
        path = Path(live.public.evidence_directory) / f"{action_id}.png"
        path.write_bytes(raw)
        return str(path), hashlib.sha256(raw).hexdigest(), len(raw)

    @staticmethod
    def _validate_url(url: str, *, allow_loopback: bool) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise UnsafeBrowserTarget("Browser navigation requires an HTTP(S) URL.")
        if parsed.username or parsed.password:
            raise UnsafeBrowserTarget("Credential-bearing browser URLs are prohibited.")
        if parsed.scheme != "https" and not (allow_loopback and parsed.hostname in {"127.0.0.1", "localhost"}):
            raise UnsafeBrowserTarget("Public browser navigation requires HTTPS.")
        try:
            addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)}
        except socket.gaierror as exc:
            raise UnsafeBrowserTarget(f"Browser target DNS resolution failed: {exc}") from exc
        for address in addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                normalized_path = parsed.path or "/"
                if not (allow_loopback and ip.is_loopback and normalized_path in LOOPBACK_READONLY_PATHS):
                    raise UnsafeBrowserTarget("Private-network browser targets are blocked.")

    def _approval_reason(self, action: BrowserAction, session: BrowserSession) -> str:
        if action.approval_required and not (isinstance(action.target, Mapping) and action.target.get("approval_granted")):
            return "This browser action requires explicit human approval."
        action_type = action.action_type if isinstance(action.action_type, BrowserActionType) else BrowserActionType(str(action.action_type))
        if action_type is BrowserActionType.TYPE:
            if self._looks_secret(action.target):
                raise UnsafeBrowserTarget("Password and secret entry are prohibited in this phase.")
            current = urlparse(session.current_url)
            local_fixture = current.hostname in {"127.0.0.1", "localhost"} and current.path in LOOPBACK_FIXTURE_PATHS
            if not local_fixture and not (isinstance(action.target, Mapping) and action.target.get("approval_granted")):
                return "Typing into an external form requires explicit human approval."
        if action_type is BrowserActionType.CLICK:
            text = json.dumps(action.target or {}).casefold()
            protected = ("submit", "purchase", "pay", "publish", "send", "delete", "accept", "login", "sign in", "download", "upload")
            if any(term in text for term in protected) and not (isinstance(action.target, Mapping) and action.target.get("approval_granted")):
                return "Potentially consequential browser click requires explicit human approval."
        return ""

    @staticmethod
    def _looks_secret(target: Mapping[str, Any] | str | None) -> bool:
        text = json.dumps(target or {}).casefold()
        return any(term in text for term in ("password", "secret", "token", "api key", "credential"))

    def _mark_verified(self, action_type: BrowserActionType) -> None:
        self.verified_actions.add(action_type.value)
        self.last_verified_at = utc_now()

    @staticmethod
    def _result(action: BrowserAction, state: BrowserActionState, before: BrowserObservation | None, after: BrowserObservation | None, evidence: Mapping[str, Any], failure: str = "") -> BrowserActionResult:
        return BrowserActionResult(action.action_id, state, before, after, dict(evidence), failure, utc_now())

    @staticmethod
    def _event(event: str, message: str, **metadata: Any) -> dict[str, Any]:
        return {"at": utc_now(), "stage": event, "type": event, "event": event, "message": message, **metadata}


_OBSERVE_SCRIPT = r"""
(() => {
  const visible = (e) => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0;
  };
  const role = (e) => e.getAttribute('role') || ({BUTTON:'button',A:'link',INPUT:'textbox',TEXTAREA:'textbox',SELECT:'combobox'}[e.tagName] || '');
  const label = (e) => {
    if (e.labels && e.labels.length) return [...e.labels].map(x => x.innerText.trim()).join(' ');
    return e.getAttribute('aria-label') || '';
  };
  const nodes = [...document.querySelectorAll('button,a[href],input,textarea,select,[role],[tabindex]')];
  const interactables = nodes.map((e, i) => {
    const r = e.getBoundingClientRect();
    const token = e.getAttribute('data-fusiondesk-target') || `fd-${i}`;
    e.setAttribute('data-fusiondesk-target', token);
    const lab = label(e);
    return {
      tag: e.tagName.toLowerCase(), id: e.id || '', role: role(e),
      name: e.getAttribute('aria-label') || lab || (e.innerText || '').trim() || e.getAttribute('name') || '',
      label: lab, text: (e.innerText || '').trim(), type: e.getAttribute('type') || '',
      selector: `[data-fusiondesk-target="${token}"]`, visible: visible(e),
      rect: {x:r.x, y:r.y, width:r.width, height:r.height},
      disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true',
      editable: ['INPUT','TEXTAREA','SELECT'].includes(e.tagName) && !e.readOnly && !e.disabled
    };
  });
  return {url: location.href, title: document.title, visibleText: (document.body?.innerText || '').trim(), interactables};
})()
"""


__all__ = [
    "AmbiguousBrowserTarget",
    "BrowserAction",
    "BrowserActionResult",
    "BrowserActionState",
    "BrowserActionType",
    "BrowserNavigationTimeout",
    "BrowserObservation",
    "BrowserRuntime",
    "BrowserSession",
    "MissingBrowserRuntime",
    "UnsafeBrowserTarget",
]
