#!/usr/bin/env python3
from dotenv import load_dotenv
from pathlib import Path
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

import os

import json
import importlib.util
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import socket
import traceback
import concurrent.futures
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fusiondesk.core import (
    BugReadyAgent,
    ExecutiveCommandCenter,
    ExecutivePlanner,
    ExecutiveView,
    MissionRuntime,
    PresenceEngine,
    PlannerFailure,
    RealityContextCollector,
    SeatAssignmentEngine,
)
from fusiondesk.core.execution import (
    model_registry_for_api,
    model_status,
    resolve_executable_model,
)
from fusiondesk.core.reality_context import capability_access_report
from fusiondesk.core.executive_event_stream import ExecutiveEventStream
from fusiondesk.core.openai_compat import OpenAICompatibilityAPI, OpenAICompatibilityError

STATIC = ROOT / "dashboard" / "static"
LOG_DIR = ROOT / "dashboard" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
RUNTIME_DIR = ROOT / "dashboard" / "runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
TRACE_LOG = LOG_DIR / "fusiondesk-debug.log"
SESSION_STORE_PATH = RUNTIME_DIR / "sessions.json"
INCIDENT_STORE_PATH = RUNTIME_DIR / "incidents.json"
CAPABILITY_MATRIX_PATH = ROOT / "fusiondesk" / "capabilities" / "matrix.json"
CONNECTOR_REGISTRY_PATH = ROOT / "fusiondesk" / "connectors" / "registry.json"
TRADEMASTER_STATS = ROOT / "flint" / "memory" / "trading" / "stats.md"
TRADEMASTER_LESSONS = ROOT / "flint" / "memory" / "trading" / "lessons" / "premium_reload_lessons.md"
TRADEMASTER_REVIEWS = ROOT / "flint" / "memory" / "trading" / "reviews"
REALITY_SMOKE_DIR = ROOT / "flint" / "memory" / "reality_smoke"

HOST = os.environ.get("CLAUDE_DASHBOARD_HOST", "127.0.0.1")
PORT = int(os.environ.get("CLAUDE_DASHBOARD_PORT", "4899"))
FLINT_URL = "https://github.com/Chintanpatel24/flint"
FLINT_INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/Chintanpatel24/flint/main/install.sh | bash"
MLX_PORT = int(os.environ.get("MLX_PORT", "4000"))
MLX_URL = f"http://127.0.0.1:{MLX_PORT}"
MODEL = os.environ.get("MLX_MODEL", "mlx-community/Qwen3.5-4B-4bit")
MLX_PYTHON = Path.home() / ".local" / "mlx-server" / "bin" / "python3"
MLX_SERVER = Path.home() / ".local" / "mlx-native-server" / "server.py"
CLAUDE_BIN = "/opt/homebrew/bin/claude"
DESKTOP_COMMAND = Path.home() / "Desktop" / "Claude Local.command"
PHONE_CONFIG = Path.home() / ".claude" / "screen-to-phone-config.sh"
PHONE_SEND = Path.home() / ".claude" / "imessage-send.sh"
MODEL_CACHE = Path.home() / ".cache" / "huggingface" / "hub" / "models--mlx-community--Qwen3.5-4B-4bit"
MLX_LOG = Path("/tmp/mlx-server.log")
CODEX_BIN = os.environ.get("CODEX_BIN", "codex")
STAGE_TIMEOUT_SECONDS = 30
LOCAL_CHAT_ENABLED = os.environ.get("LOCAL_CHAT_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}
DEFAULT_CHAT_ROUTE = os.environ.get("DEFAULT_CHAT_ROUTE", "fusiondesk").strip().casefold()
FUSIONDESK_AGENT_CLI_ENABLED = os.environ.get("FUSIONDESK_AGENT_CLI_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_ALLOWED_CHAT_ID = os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "").strip()
TELEGRAM_BOT_MODE = os.environ.get("TELEGRAM_BOT_ENABLED", "auto").strip().casefold()
TELEGRAM_BOT_ENABLED = (
    bool(TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_ID)
    if TELEGRAM_BOT_MODE == "auto"
    else TELEGRAM_BOT_MODE in {"1", "true", "yes", "on"}
)
FUSIONDESK_INTENT_PHRASES = (
    "use fusiondesk",
    "assign seats",
    "trademaster",
    "marketing campaign",
    "fusiondesk",
)
LOCAL_CHAT_DISABLED_MESSAGE = "Local chat is disabled. Use FusionDesk commands or enable local model."
QWEN_TIMEOUT_FALLBACK_MESSAGE = "Local Qwen is taking too long. Use FusionDesk commands or try again after restarting the local model."
MAX_SESSION_MESSAGES = 200


class SessionStore:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()

    def _read_unlocked(self) -> dict:
        if not self.path.exists():
            return {"sessions": {}}
        try:
            return json.loads(self.path.read_text())
        except Exception:
            return {"sessions": {}}

    def _write_unlocked(self, data: dict) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
        tmp.replace(self.path)

    def get(self, session_id: str) -> dict:
        with self.lock:
            data = self._read_unlocked()
            sessions = data.setdefault("sessions", {})
            session = sessions.setdefault(
                session_id,
                {"id": session_id, "created_at": time.time(), "updated_at": time.time(), "messages": []},
            )
            self._write_unlocked(data)
            return json.loads(json.dumps(session))

    def messages(self, session_id: str) -> list[dict]:
        return self.get(session_id).get("messages", [])

    def append_message(self, session_id: str, role: str, content: str, status: str = "done", metadata: dict | None = None) -> dict:
        with self.lock:
            data = self._read_unlocked()
            sessions = data.setdefault("sessions", {})
            session = sessions.setdefault(
                session_id,
                {"id": session_id, "created_at": time.time(), "updated_at": time.time(), "messages": []},
            )
            message = {
                "id": str(uuid.uuid4()),
                "role": role,
                "content": content,
                "status": status,
                "created_at": time.time(),
                "updated_at": time.time(),
                "metadata": metadata or {},
            }
            session.setdefault("messages", []).append(message)
            session["messages"] = session["messages"][-MAX_SESSION_MESSAGES:]
            session["updated_at"] = time.time()
            self._write_unlocked(data)
            return json.loads(json.dumps(message))

    def update_message(
        self,
        session_id: str,
        message_id: str,
        *,
        content: str | None = None,
        status: str | None = None,
        metadata: dict | None = None,
    ) -> dict | None:
        with self.lock:
            data = self._read_unlocked()
            session = data.setdefault("sessions", {}).get(session_id)
            if not session:
                return None
            for message in session.get("messages", []):
                if message.get("id") == message_id:
                    if content is not None:
                        message["content"] = content
                    if status is not None:
                        message["status"] = status
                    if metadata:
                        existing = message.setdefault("metadata", {})
                        existing.update(metadata)
                    message["updated_at"] = time.time()
                    session["updated_at"] = time.time()
                    self._write_unlocked(data)
                    return json.loads(json.dumps(message))
        return None

    def clear(self, session_id: str) -> None:
        with self.lock:
            data = self._read_unlocked()
            data.setdefault("sessions", {})[session_id] = {
                "id": session_id,
                "created_at": time.time(),
                "updated_at": time.time(),
                "messages": [],
            }
            self._write_unlocked(data)


SESSION_STORE = SessionStore(SESSION_STORE_PATH)
MISSION_RUNTIME = MissionRuntime.load()
EXECUTIVE_COMMAND_CENTER = ExecutiveCommandCenter(mission_runtime=MISSION_RUNTIME)
OPENAI_COMPATIBILITY_API = OpenAICompatibilityAPI(EXECUTIVE_COMMAND_CENTER)
EXECUTIVE_PLANNER = EXECUTIVE_COMMAND_CENTER.executive_planner
EXECUTIVE_VIEW = ExecutiveView()
BUGREADY_AGENT = BugReadyAgent(INCIDENT_STORE_PATH)
TELEGRAM_SERVICE = None


def normalize_session_id(value: object | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return str(uuid.uuid4())
    cleaned = re.sub(r"[^a-zA-Z0-9_.:-]", "", raw)
    return cleaned[:96] or str(uuid.uuid4())


def clean_fact_value(value: str) -> str:
    value = str(value).strip(" .,!?\n\t")
    for splitter in (" and my ", " but ", " also ", " because ", " when "):
        if splitter in value.casefold():
            index = value.casefold().index(splitter)
            value = value[:index].strip(" .,!?\n\t")
    return value


def extract_user_facts(messages: list[dict]) -> dict[str, str]:
    facts: dict[str, str] = {}
    user_text = "\n".join(
        str(message.get("content", ""))
        for message in messages
        if message.get("role") == "user" and str(message.get("content", "")).strip()
    )
    patterns = {
        "name": [
            r"\bmy name is\s+([A-Z][A-Za-z0-9_' -]{1,40})",
            r"\bi am\s+([A-Z][A-Za-z0-9_' -]{1,40})",
            r"\bi'm\s+([A-Z][A-Za-z0-9_' -]{1,40})",
            r"\bcall me\s+([A-Z][A-Za-z0-9_' -]{1,40})",
        ],
        "birthday": [
            r"\bmy birthday is\s+([A-Za-z0-9, /\-]{3,40})",
            r"\bmy bday is\s+([A-Za-z0-9, /\-]{3,40})",
            r"\bbirthday:\s*([A-Za-z0-9, /\-]{3,40})",
            r"\bborn on\s+([A-Za-z0-9, /\-]{3,40})",
        ],
    }
    for fact, fact_patterns in patterns.items():
        for pattern in fact_patterns:
            matches = re.findall(pattern, user_text, flags=re.IGNORECASE)
            if matches:
                value = clean_fact_value(str(matches[-1]))
                if value:
                    facts[fact] = value
    return facts


def session_memory_recap(messages: list[dict], limit: int = 8) -> str:
    facts = extract_user_facts(messages)
    lines = []
    if facts:
        lines.append("Known facts: " + ", ".join(f"{key}={value}" for key, value in facts.items()))
    recent = [
        message
        for message in messages
        if message.get("role") in {"user", "assistant"}
        and message.get("status", "done") != "running"
        and str(message.get("content", "")).strip()
    ][-limit:]
    if recent:
        lines.append("Recent conversation:")
        for message in recent:
            role = "User" if message.get("role") == "user" else "FusionDesk"
            content = re.sub(r"\s+", " ", str(message.get("content", ""))).strip()
            if len(content) > 220:
                content = content[:220] + "..."
            lines.append(f"- {role}: {content}")
    return "\n".join(lines) if lines else "No prior session memory available."


def tool_state_for_plan(plan: dict) -> dict[str, str]:
    selected = set(plan.get("connectors", []))
    openrouter_key = bool(os.environ.get("OPENROUTER_API_KEY"))
    agent_reach_active = os.environ.get("AGENT_REACH_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}
    polygon_active = bool(os.environ.get("POLYGON_API_KEY"))
    runpod_active = bool(os.environ.get("RUNPOD_API_KEY"))
    github_active = bool(os.environ.get("GITHUB_TOKEN"))
    browser_active = os.environ.get("BROWSER_AUTOMATION_ENABLED", "false").strip().casefold() in {"1", "true", "yes", "on"}
    local = health().get("status", "offline")
    state = {
        "openrouter": "active" if openrouter_key else "inactive: OPENROUTER_API_KEY missing",
        "local_qwen": f"{local}; plain local chat enabled={LOCAL_CHAT_ENABLED}",
        "internet_access": "active through agent_reach" if agent_reach_active and "agent_reach" in selected else "inactive for this response",
        "agent_reach": "active" if agent_reach_active else "registered only; not active",
        "polygon_io": "active" if polygon_active else "registered only; live market data unavailable",
        "github": "active" if github_active else "registered only; GitHub API unavailable",
        "browser_automation": "active" if browser_active else "registered only; browser automation unavailable",
        "local_filesystem": "active for configured dashboard files only" if "local_filesystem" in selected else "not selected",
        "runpod": "active" if runpod_active else "registered only; GPU jobs unavailable",
    }
    for connector in sorted(selected - set(state)):
        state[connector] = "selected; no runtime status checker configured"
    return state


def build_fusiondesk_memory_context(messages: list[dict], plan: dict) -> dict:
    facts = extract_user_facts(messages)
    return {
        "facts": facts,
        "recap": session_memory_recap(messages),
        "tool_state": tool_state_for_plan(plan),
    }


class StageTimeout(RuntimeError):
    def __init__(self, stage: str):
        super().__init__(f"Timed out at stage: {stage}")
        self.stage = stage


def run_stage(stage: str, func):
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(func)
    try:
        return future.result(timeout=STAGE_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError as exc:
        raise StageTimeout(stage) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def trace(stage: str, **fields) -> None:
    safe_fields = {}
    for key, value in fields.items():
        if isinstance(value, str) and len(value) > 500:
            value = value[:500] + "...[truncated]"
        safe_fields[key] = value
    line = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "stage": stage,
        **safe_fields,
    }
    try:
        TRACE_LOG.open("a").write(json.dumps(line, default=str) + "\n")
    except Exception:
        pass
    print(f"[FusionDeskTrace] {stage} {safe_fields}", flush=True)


def default_chat_route() -> str:
    return DEFAULT_CHAT_ROUTE if DEFAULT_CHAT_ROUTE in {"qwen", "fusiondesk", "disabled"} else "fusiondesk"


def local_chat_disabled_response() -> dict:
    return {
        "ok": False,
        "message": LOCAL_CHAT_DISABLED_MESSAGE,
        "route": "disabled",
        "router_status": "Disabled",
        "seat_engine_status": "Bypassed",
        "local_model_status": "Disabled",
        "local_chat_enabled": LOCAL_CHAT_ENABLED,
        "default_chat_route": default_chat_route(),
    }


def qwen_timeout_response(stage: str, detail: str) -> dict:
    return {
        "ok": False,
        "message": QWEN_TIMEOUT_FALLBACK_MESSAGE,
        "detail": detail,
        "error_stage": stage,
        "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
        "route": "local_model",
        "router_status": "Local Model",
        "seat_engine_status": "Bypassed",
        "local_model_status": "Online but slow",
        "friendly_fallback": True,
    }


def run(cmd: list[str], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)


def health() -> dict:
    try:
        with urllib.request.urlopen(f"{MLX_URL}/health", timeout=1.5) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception:
        return {"status": "offline", "model": MODEL}


def lsof_port_pid(port: int) -> str | None:
    try:
        out = run(["/usr/sbin/lsof", "-ti", f"tcp:{port}"], timeout=3).stdout.strip()
        return out.splitlines()[0] if out else None
    except Exception:
        return None


def phone_target() -> str:
    if not PHONE_CONFIG.exists():
        return "not configured"
    for line in PHONE_CONFIG.read_text(errors="ignore").splitlines():
        if line.startswith("BUDDY="):
            return line.split("=", 1)[1].strip().strip('"')
    return "not configured"


def claude_version() -> str:
    if not Path(CLAUDE_BIN).exists():
        return "not installed"
    try:
        return run([CLAUDE_BIN, "--version"], timeout=6).stdout.strip() or "installed"
    except Exception:
        return "installed"


def lan_url() -> str:
    ip = "127.0.0.1"
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            pass
    return f"http://{ip}:{PORT}"


def backend_health() -> dict:
    local = health()
    telegram = telegram_status()
    return {
        "ok": True,
        "status": "ok",
        "service": "fusiondesk-dashboard",
        "host": HOST,
        "port": PORT,
        "lanUrl": lan_url(),
        "sessionStore": str(SESSION_STORE_PATH),
        "sessionStoreReady": SESSION_STORE_PATH.parent.exists(),
        "fusiondesk": "ready",
        "localQwen": local.get("status", "offline"),
        "agentCliEnabled": FUSIONDESK_AGENT_CLI_ENABLED,
        "routes": ["fusiondesk", "trademaster", "local_qwen"],
        "telegram": telegram,
    }


def cli_binary_status(binary: str) -> dict:
    if "/" in binary:
        path = Path(binary)
        return {"configured": str(path), "installed": path.exists(), "detail": "path exists" if path.exists() else "path missing"}
    try:
        proc = run(["/usr/bin/which", binary], timeout=3)
        found = proc.stdout.strip()
        return {"configured": binary, "installed": proc.returncode == 0 and bool(found), "detail": found or "not found on PATH"}
    except Exception as exc:
        return {"configured": binary, "installed": False, "detail": str(exc)}


def model_registry_runtime_status() -> dict:
    registry = model_registry_for_api()
    rows = registry.get("models", [])

    def find(*needles: str) -> dict:
        lowered_needles = [needle.casefold() for needle in needles]
        for row in rows:
            haystack = " ".join(str(row.get(key) or "") for key in ("label", "seat", "provider_model")).casefold()
            if any(needle in haystack for needle in lowered_needles):
                return row
        return {}

    qwen_health = health()
    claude_cli = cli_binary_status(CLAUDE_BIN)
    codex_cli = cli_binary_status(CODEX_BIN)
    return {
        "openrouter": {
            "status": "Configured" if os.environ.get("OPENROUTER_API_KEY") else "Not Connected",
            "detail": "OPENROUTER_API_KEY present" if os.environ.get("OPENROUTER_API_KEY") else "OPENROUTER_API_KEY missing",
        },
        "claude": {
            "status": "CLI available but disabled" if claude_cli["installed"] and not FUSIONDESK_AGENT_CLI_ENABLED else "CLI enabled" if claude_cli["installed"] else "Not Connected",
            "detail": f"{claude_cli['detail']}; FUSIONDESK_AGENT_CLI_ENABLED={FUSIONDESK_AGENT_CLI_ENABLED}",
        },
        "codex": {
            "status": "CLI available but disabled" if codex_cli["installed"] and not FUSIONDESK_AGENT_CLI_ENABLED else "CLI enabled" if codex_cli["installed"] else "Not Connected",
            "detail": f"{codex_cli['detail']}; FUSIONDESK_AGENT_CLI_ENABLED={FUSIONDESK_AGENT_CLI_ENABLED}",
        },
        "deepseek": find("deepseek"),
        "fable": find("fable"),
        "glm": find("glm"),
        "local_qwen": {
            "status": "Connected" if qwen_health.get("status") == "ok" and LOCAL_CHAT_ENABLED else "Disabled" if not LOCAL_CHAT_ENABLED else "Offline",
            "detail": f"health={qwen_health.get('status', 'offline')}; LOCAL_CHAT_ENABLED={LOCAL_CHAT_ENABLED}; model={MODEL}",
        },
    }


def runtime_reality_audit() -> dict:
    model_runtime = model_registry_runtime_status()
    reality_context = RealityContextCollector(root=ROOT).collect(
        mission_runtime=MISSION_RUNTIME,
        command_center=EXECUTIVE_COMMAND_CENTER,
        system_health=system_health(),
    )
    components = [
        {
            "component": "Executive Command",
            "status": "Partial",
            "real": "Delegates to MissionRuntime, saves executive JSON memory, and can reach OpenRouter through missions.",
            "not_connected": "No independent CEO worker fleet, scheduler, or live autonomous agent pool.",
            "files": ["dashboard/server.py", "fusiondesk/core/executive_command_center.py"],
        },
        {
            "component": "Missions",
            "status": "Real",
            "real": "Creates mission records, assigns seats, dispatches runtime steps through RuntimeDispatcher, runs judge arbitration, and writes/recalls Flint mission JSON.",
            "not_connected": "Tasks are generated records around model calls; no durable multi-process worker queue yet.",
            "files": ["fusiondesk/core/mission_runtime.py", "flint/memory/missions"],
        },
        {
            "component": "TradeMaster",
            "status": "Partial",
            "real": "Trade review route enters Executive Command Center, MissionRuntime, RuntimeDispatcher filesystem steps, Judge arbitration, and Flint mission memory.",
            "not_connected": "Review grades and lesson extraction are deterministic template logic; Polygon/live market data is not wired into the runner.",
            "files": ["dashboard/server.py", "fusiondesk/core/mission_runtime.py", "flint/memory/trading"],
        },
        {
            "component": "Chat",
            "status": "Real",
            "real": "FusionDesk commands bypass local Qwen and execute through Executive Command Center, MissionRuntime, RuntimeDispatcher, and OpenRouter behind the model router.",
            "not_connected": "Plain local chat depends on optional MLX/Qwen and is disabled by default.",
            "files": ["dashboard/server.py", "dashboard/static/app.js", "fusiondesk/core/mission_runtime.py", "fusiondesk/core/runtime_dispatcher.py"],
        },
        {
            "component": "Seats",
            "status": "Real",
            "real": "SeatAssignmentEngine reads registries and returns selected skill, seats, connectors, models, confidence, and warnings.",
            "not_connected": "Seat assignment alone is planning; execution only happens through Chat/Missions/Executive.",
            "files": ["fusiondesk/core/seats.py", "fusiondesk/skills/registry.json"],
        },
        {
            "component": "Stack / Model Start Button",
            "status": "Partial" if MLX_PYTHON.exists() and MLX_SERVER.exists() else "Broken",
            "real": "Start/Stop uses a real local MLX server process if the server files exist.",
            "not_connected": "Local Qwen is not available unless MLX server files exist, port 4000 starts, and LOCAL_CHAT_ENABLED=true.",
            "files": ["dashboard/server.py"],
        },
        {
            "component": "Brain",
            "status": "Not Connected",
            "real": "Flint/Obsidian references and local memory folders exist.",
            "not_connected": "No live Flint sync, Obsidian rewrite flow, graph query, or memory retrieval engine is wired to commands.",
            "files": ["dashboard/static/index.html", "fusiondesk/references/tool-notes.json"],
        },
        {
            "component": "Agent List / Active Agents",
            "status": "Not Connected",
            "real": "Registered seats exist in the registry.",
            "not_connected": "No persistent agent runtime is running. Previous Active Agents value was derived from saved task records.",
            "files": ["fusiondesk/registry/seats.json", "fusiondesk/core/executive_command_center.py"],
        },
        {
            "component": "Completed Tasks Count",
            "status": "Partial",
            "real": "Count comes from saved mission task records.",
            "not_connected": "It is not proof of real external task completion or active worker execution.",
            "files": ["fusiondesk/core/executive_command_center.py"],
        },
    ]
    return {
        "ok": True,
        "summary": "FusionDesk has real OpenRouter execution, mission persistence, seat assignment, chat routing, and deterministic TradeMaster file output. Several dashboard labels previously implied live agents/connectors that are registry-only or reference-only.",
        "models": model_runtime,
        "reality_context": reality_context,
        "components": components,
        "smoke_endpoint": "/api/reality/smoke",
    }


def reality_smoke_check() -> dict:
    runtime = MISSION_RUNTIME
    dispatcher = getattr(runtime, "runtime_dispatcher", None)
    model_router = getattr(runtime, "model_router", None)
    execution_engine = getattr(runtime, "execution_engine", None)
    memory_dir = Path(getattr(runtime, "memory_dir", ROOT / "flint" / "memory" / "missions"))
    registry = model_registry_for_api()
    checks = {
        "executive_command_center": EXECUTIVE_COMMAND_CENTER.__class__.__name__ == "ExecutiveCommandCenter",
        "mission_runtime": runtime.__class__.__name__ == "MissionRuntime",
        "runtime_dispatcher": dispatcher is not None and dispatcher.__class__.__name__ == "RuntimeDispatcher",
        "model_router": model_router is not None,
        "execution_engine": execution_engine is not None,
        "memory_path_exists": memory_dir.exists(),
        "model_registry_loaded": bool(registry.get("models")),
    }
    return {
        "ok": all(checks.values()),
        "endpoint": "/api/reality/smoke",
        "type": "read_only_runtime_smoke",
        "checks": checks,
        "runtime": {
            "command_center": EXECUTIVE_COMMAND_CENTER.__class__.__name__,
            "mission_runtime": runtime.__class__.__name__,
            "runtime_dispatcher": dispatcher.__class__.__name__ if dispatcher else None,
            "model_router": model_router.__class__.__name__ if model_router else None,
            "execution_engine": execution_engine.__class__.__name__ if execution_engine else None,
            "memory_path": str(memory_dir),
            "judge_model": runtime._model_key_for_seat("judge"),
        },
        "models": {
            "fallback_chain": registry.get("fallback_chain", []),
            "count": len(registry.get("models", [])),
        },
    }


def flint_status() -> dict:
    candidates = [
        Path.home() / ".flint",
        Path("/Applications/Flint.app"),
        Path.home() / "Applications" / "Flint.app",
    ]
    found = [str(path) for path in candidates if path.exists()]
    return {
        "installed": bool(found),
        "paths": found,
        "url": FLINT_URL,
        "installCommand": FLINT_INSTALL_COMMAND,
        "summary": "Local-first markdown notes, graph, infinite canvas, and optional AI memory.",
    }


def read_tail(path: Path, limit: int = 10000) -> str:
    if not path.exists():
        return ""
    data = path.read_bytes()
    return data[-limit:].decode("utf-8", errors="replace")


def read_text_file(path: Path, fallback: str = "") -> str:
    try:
        return path.read_text(errors="replace")
    except Exception:
        return fallback


def capability_matrix() -> dict:
    if not CAPABILITY_MATRIX_PATH.exists():
        return {"ok": False, "message": "Capability matrix not found.", "capabilities": []}
    try:
        data = json.loads(CAPABILITY_MATRIX_PATH.read_text())
    except Exception as exc:
        return {"ok": False, "message": f"Capability matrix could not be read: {exc}", "capabilities": []}
    return {"ok": True, **data}


def read_json_file(path: Path, fallback: dict | None = None) -> dict:
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else (fallback or {})
    except Exception:
        return fallback or {}


def connector_health_rows() -> list[dict]:
    registry = read_json_file(CONNECTOR_REGISTRY_PATH, {"connectors": []})
    rows = []
    for connector in registry.get("connectors", []):
        connector_id = connector.get("id", "")
        required = connector.get("required_config") or []
        configured = all(bool(os.environ.get(key)) for key in required)
        if connector_id == "local_filesystem":
            health_label = "Connected" if ROOT.exists() else "Error"
            detail = str(ROOT)
        elif connector_id == "openrouter":
            health_label = "Configured" if configured else "Not Connected"
            detail = "OPENROUTER_API_KEY present" if configured else "OPENROUTER_API_KEY missing"
        elif not required:
            health_label = "Not Connected" if connector.get("status") == "planned" else "Configured"
            detail = "No runtime adapter wired" if connector.get("status") == "planned" else "No required config"
        else:
            health_label = "Configured" if configured else "Not Connected"
            missing = [key for key in required if not os.environ.get(key)]
            detail = "All required config present" if configured else f"Missing: {', '.join(missing)}"
        rows.append(
            {
                "id": connector_id,
                "name": connector.get("name") or connector_id,
                "category": connector.get("category"),
                "registry_status": connector.get("status"),
                "health": health_label,
                "detail": detail,
                "required_config": required,
                "capabilities": connector.get("capabilities") or [],
            }
        )
    return rows


def capability_access_snapshot() -> dict:
    return capability_access_report(
        root=ROOT,
        runtime_dispatcher=MISSION_RUNTIME.runtime_dispatcher,
    )


def last_execution_from_sessions() -> dict:
    data = SESSION_STORE._read_unlocked()
    latest: dict | None = None
    for session in data.get("sessions", {}).values():
        for message in session.get("messages", []):
            metadata = message.get("metadata") or {}
            execution = metadata.get("execution")
            if not execution:
                continue
            candidate = {
                "message_id": message.get("id"),
                "session_id": session.get("id"),
                "status": message.get("status"),
                "updated_at": message.get("updated_at"),
                "execution": execution,
            }
            if latest is None or float(candidate.get("updated_at") or 0) > float(latest.get("updated_at") or 0):
                latest = candidate
    return latest or {"status": "Not Connected", "execution": None}


def memory_health() -> dict:
    mission_dir = ROOT / "flint" / "memory" / "missions"
    return {
        "session_store": "Connected" if SESSION_STORE_PATH.parent.exists() else "Not Connected",
        "session_store_path": str(SESSION_STORE_PATH),
        "mission_memory": "Connected" if mission_dir.exists() else "Not Connected",
        "mission_memory_path": str(mission_dir),
        "saved_missions": len(list(mission_dir.glob("*.json"))) if mission_dir.exists() else 0,
        "flint": "Connected" if (ROOT / "flint" / "memory").exists() else "Not Connected",
    }


def system_health() -> dict:
    models = model_status()
    model_rows = models.get("models", [])
    successes = sum(int(row.get("success_count") or 0) for row in model_rows)
    failures = sum(int(row.get("failure_count") or 0) for row in model_rows)
    total = successes + failures
    last_execution = models.get("last_execution") or last_execution_from_sessions()
    latency = None
    if isinstance(last_execution, dict):
        latency = last_execution.get("latency_ms") or (last_execution.get("execution") or {}).get("latency_ms")
    capability_access = capability_access_snapshot()
    return {
        "ok": True,
        "router_status": "Ready",
        "execution_engine_status": "Configured" if os.environ.get("OPENROUTER_API_KEY") else "Not Connected",
        "seat_assignment_status": "Ready",
        "streaming_status": "Ready",
        "model_health": models,
        "connector_health": connector_health_rows(),
        "capability_access": capability_access,
        "memory_health": memory_health(),
        "last_execution_result": last_execution,
        "failover_chain": models.get("fallback_chain") or models.get("available_models") or [],
        "latency_ms": latency,
        "cost": "Not Connected",
        "success_rate": round(successes / total, 3) if total else None,
        "success_count": successes,
        "failure_count": failures,
        "model_orchestrator": model_rows,
    }


def presence_snapshot() -> dict:
    """Build renderer-neutral Presence state from real FusionDesk evidence."""
    engine = PresenceEngine()
    current_health = system_health()
    engine.ingest_health_state(current_health)

    command = None
    commands = EXECUTIVE_COMMAND_CENTER.list_commands()
    if commands:
        command = EXECUTIVE_COMMAND_CENTER.get_command(str(commands[0].get("id") or ""))

    mission = (command or {}).get("mission") or None
    if not mission and command:
        mission_id = ((command.get("mission") or {}).get("id") or command.get("mission_id"))
        if mission_id:
            mission = MISSION_RUNTIME.get_mission(str(mission_id))
    if not mission:
        missions = MISSION_RUNTIME.list_missions()
        if missions:
            mission = MISSION_RUNTIME.get_mission(str(missions[0].get("id") or ""))

    if mission:
        engine.ingest_mission(mission)
        for step in (mission.get("execution") or {}).get("runtime_steps", []) or []:
            engine.ingest_runtime_step(step, mission_id=mission.get("id"))

    snapshot = engine.snapshot()
    return {
        "ok": True,
        "presence": snapshot,
        "command_id": (command or {}).get("id"),
        "mission_id": (mission or {}).get("id"),
        "source": "system_health + latest Executive command + mission progress_events + runtime_steps",
    }


def executive_view_snapshot(
    *,
    command_id: str | None = None,
    mission_id: str | None = None,
    command_center: ExecutiveCommandCenter | None = None,
    runtime: MissionRuntime | None = None,
    health: dict | None = None,
) -> dict:
    """Return a read-only Executive projection from persisted runtime records."""
    center = command_center or EXECUTIVE_COMMAND_CENTER
    mission_runtime = runtime or MISSION_RUNTIME
    command = center.get_command(command_id) if command_id else None
    if command is None and not command_id:
        commands = center.list_commands()
        if commands:
            command = center.get_command(str(commands[0].get("id") or ""))

    selected_mission_id = mission_id or ((command or {}).get("mission") or {}).get("id") or (command or {}).get("mission_id")
    mission = mission_runtime.get_mission(str(selected_mission_id)) if selected_mission_id else None
    if mission is None and command:
        mission = command.get("mission") or None

    executive = EXECUTIVE_VIEW.build(
        command=command,
        mission=mission,
        system_health=health if health is not None else system_health(),
    )
    return {
        "ok": True,
        "executive": executive.to_dict(),
        "command_id": (command or {}).get("id"),
        "mission_id": (mission or {}).get("id"),
        "source": {
            "command": "ExecutiveCommandCenter persisted command memory" if command else None,
            "mission": "MissionRuntime persisted mission memory" if mission else None,
            "timeline": "mission.progress_events",
        },
    }


def diagnostics_snapshot(extra: dict | None = None) -> dict:
    try:
        current_health = system_health()
        health_endpoint = {"ok": bool(current_health.get("ok")), "status": "ok"}
    except Exception as exc:
        current_health = {"ok": False, "message": str(exc)}
        health_endpoint = {"ok": False, "status": "failure", "error": str(exc)}

    port_pid = lsof_port_pid(PORT)
    own_pid = str(os.getpid())
    snapshot = {
        "health_endpoint": health_endpoint,
        "system_health": current_health,
        "model_health": current_health.get("model_health", {}) if isinstance(current_health, dict) else {},
        "openrouter_api_key_present": bool(os.environ.get("OPENROUTER_API_KEY")),
        "python_dependencies": [
            {"name": "dotenv", "ok": importlib.util.find_spec("dotenv") is not None},
        ],
        "dashboard_port": {
            "port": PORT,
            "pid": port_pid,
            "own_pid": own_pid,
            "conflict": bool(port_pid and port_pid != own_pid),
        },
    }
    if extra:
        snapshot.update(extra)
    return snapshot


def diagnostics_incidents(agent: BugReadyAgent | None = None, *, include_resolved: bool = False) -> dict:
    agent = agent or BUGREADY_AGENT
    incidents = agent.list_incidents(include_resolved=include_resolved)
    return {
        "ok": True,
        "incidents": incidents,
        "active_count": len([incident for incident in incidents if incident.get("status") in {"open", "diagnosing", "recovering", "needs_approval"}]),
        "active_alert": agent.active_alert(),
    }


def diagnostics_scan(payload: dict | None = None, agent: BugReadyAgent | None = None) -> dict:
    payload = payload or {}
    agent = agent or BUGREADY_AGENT
    snapshot = diagnostics_snapshot(payload.get("snapshot") if isinstance(payload.get("snapshot"), dict) else payload)
    incidents = agent.diagnose(snapshot)
    return {
        "ok": True,
        "incidents": incidents,
        "active_count": len(incidents),
        "active_alert": agent.active_alert(),
    }


def diagnostics_recover(payload: dict, agent: BugReadyAgent | None = None) -> dict:
    agent = agent or BUGREADY_AGENT
    incident_id = str(payload.get("incident_id") or "").strip()
    action = payload.get("action") or ""
    incidents = agent.list_incidents(include_resolved=True)
    incident = next((item for item in incidents if item.get("incident_id") == incident_id), None)
    if not incident:
        return {"ok": False, "message": "Incident not found.", "status": "not_found"}
    recovery_action: str | dict = action
    if isinstance(payload.get("validation"), dict):
        recovery_action = {"action": action, "validation": payload["validation"]}
    updated = agent.recover(incident, recovery_action)
    return {
        "ok": updated.get("status") in {"resolved", "diagnosing", "recovering", "needs_approval"},
        "incident": updated,
        "active_alert": agent.active_alert(),
    }


def trademaster_status() -> dict:
    reviews = sorted(TRADEMASTER_REVIEWS.glob("*.md")) if TRADEMASTER_REVIEWS.exists() else []
    recent_reviews = [
        {"name": path.name, "path": str(path), "preview": read_text_file(path)[:1000]}
        for path in reviews[-5:]
    ]
    return {
        "ok": True,
        "stats": read_text_file(TRADEMASTER_STATS, "# TradeMaster Stats\n\nNo stats generated yet."),
        "lessons": read_text_file(TRADEMASTER_LESSONS, "# TradeMaster Lessons\n\nNo lessons generated yet."),
        "reviewCount": len(reviews),
        "recentReviews": recent_reviews,
        "runner": "ExecutiveCommandCenter.run_command -> MissionRuntime -> RuntimeDispatcher",
    }


def run_trademaster_review(payload: dict, command_center: ExecutiveCommandCenter | None = None) -> dict:
    review_payload = {
        "ticker": str(payload.get("ticker") or "IWM").strip(),
        "direction": str(payload.get("direction") or "Bullish").strip(),
        "entry": str(payload.get("entry") or "").strip(),
        "exit": str(payload.get("exit") or "").strip(),
        "thesis": str(payload.get("thesis") or "").strip(),
        "notes": str(payload.get("notes") or "").strip(),
    }
    user_goal = f"TradeMaster review payload: {json.dumps(review_payload, sort_keys=True)}"
    try:
        command = (command_center or EXECUTIVE_COMMAND_CENTER).run_command(user_goal)
    except Exception as exc:
        trace("trademaster.review.error", error=str(exc), traceback=traceback.format_exc())
        return {"ok": False, "message": f"Trade review failed: {exc}"}

    mission = command.get("mission") or {}
    proof = mission.get("proof") or {}
    saved = proof.get("output_file_path")
    ok = command.get("status") == "complete" and bool(saved)
    message = f"Trade review saved: {saved}" if ok else (mission.get("final_answer") or command.get("report") or "Trade review failed.")
    return {
        "ok": ok,
        "message": message,
        "saved": str(saved) if saved else None,
        "trademaster": trademaster_status(),
        "command": command,
        "mission": mission,
    }


def mission_response(
    payload: dict,
    runtime: MissionRuntime | None = None,
    command_center: ExecutiveCommandCenter | None = None,
) -> dict:
    user_goal = str(payload.get("user_goal") or payload.get("goal") or payload.get("task") or "").strip()
    if not user_goal:
        return {"ok": False, "message": "user_goal is required."}
    center = command_center
    if center is None and runtime is not None:
        runtime_memory_dir = getattr(runtime, "memory_dir", ROOT / "flint" / "memory" / "missions")
        center = ExecutiveCommandCenter(
            mission_runtime=runtime,
            memory_dir=Path(runtime_memory_dir).parent / "executive",
        )
    center = center or EXECUTIVE_COMMAND_CENTER
    command = center.run_command(user_goal)
    mission = command.get("mission") or {}
    return {"ok": True, "mission": mission, "command": command}


def executive_command_response(
    payload: dict,
    command_center: ExecutiveCommandCenter | None = None,
    health: dict | None = None,
) -> dict:
    user_goal = str(payload.get("user_goal") or payload.get("goal") or payload.get("command") or "").strip()
    if not user_goal:
        return {"ok": False, "message": "user_goal is required."}
    command = (command_center or EXECUTIVE_COMMAND_CENTER).run_command(user_goal)
    executive = EXECUTIVE_VIEW.build(
        command=command,
        mission=command.get("mission") or None,
        system_health=health or {},
    )
    return {"ok": True, "command": command, "executive": executive.to_dict()}


def executive_contract_command_response(
    payload: dict,
    command_center: ExecutiveCommandCenter | None = None,
) -> dict:
    raw_command = str(payload.get("command") or "").strip()
    if not raw_command:
        return {"ok": False, "message": "command is required.", "status_code": 400}
    center = command_center or EXECUTIVE_COMMAND_CENTER
    try:
        command_record = center.run_command(
            raw_command,
            source=str(payload.get("source") or "api"),
            expected_response_type=str(payload.get("response_style") or "detailed"),
        )
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "status_code": 400}
    mission = command_record.get("mission") or {}
    verification = mission.get("verification_status") or mission.get("verification") or {}
    return {
        "ok": command_record.get("status") != "failed",
        "command": command_record.get("command_contract"),
        "command_state": {
            "command_id": command_record.get("id"),
            "status": command_record.get("status"),
            "events": command_record.get("progress_events") or [],
            "memory_reference": command_record.get("memory_path"),
        },
        "route": command_record.get("route_decision"),
        "mission_id": mission.get("id"),
        "mission_state": mission.get("current_state") or mission.get("status"),
        "response": command_record.get("response"),
        "verification": verification,
        "flint_record": command_record.get("memory_path"),
    }


def executive_contract_command_status(
    command_id: str,
    command_center: ExecutiveCommandCenter | None = None,
) -> dict:
    center = command_center or EXECUTIVE_COMMAND_CENTER
    command_record = center.get_command(command_id)
    if not command_record:
        return {"ok": False, "message": "Executive command not found.", "status_code": 404}
    saved_mission = command_record.get("mission") or {}
    mission_id = saved_mission.get("id")
    mission = center.mission_runtime.get_mission(mission_id) if mission_id else None
    mission = mission or saved_mission
    verification = mission.get("verification_status") or mission.get("verification") or {}
    return {
        "ok": True,
        "command": command_record.get("command_contract"),
        "command_state": {
            "command_id": command_record.get("id"),
            "status": command_record.get("status"),
            "events": command_record.get("progress_events") or [],
            "memory_reference": command_record.get("memory_path"),
        },
        "route": command_record.get("route_decision"),
        "mission_id": mission_id,
        "mission_state": mission.get("current_state") or mission.get("status"),
        "response": command_record.get("response"),
        "verification": verification,
        "flint_record": command_record.get("memory_path"),
    }


def executive_plan_response(
    payload: dict,
    planner: ExecutivePlanner | None = None,
) -> dict:
    raw_command = str(payload.get("command") or "").strip()
    if not raw_command:
        return {"ok": False, "message": "command is required.", "status_code": 400}
    active_planner = planner or EXECUTIVE_PLANNER
    try:
        result = active_planner.plan_text(raw_command, source=str(payload.get("source") or "api"))
    except (ValueError, TypeError) as exc:
        return {"ok": False, "message": str(exc), "status_code": 400}
    except PlannerFailure as exc:
        return {
            "ok": False,
            "message": str(exc),
            "status": "FAILED",
            "events": exc.events,
            "status_code": 500,
        }
    return {
        "ok": True,
        **result,
        "evidence": (result.get("plan") or {}).get("evidence") or [],
    }


def executive_plan_status(
    plan_id: str,
    planner: ExecutivePlanner | None = None,
) -> dict:
    result = (planner or EXECUTIVE_PLANNER).get_plan(plan_id)
    if not result:
        return {"ok": False, "message": "Executive plan not found.", "status_code": 404}
    return {
        "ok": True,
        **result,
        "evidence": (result.get("plan") or {}).get("evidence") or [],
    }


def mission_lifecycle_response(
    mission_id: str,
    action: str,
    payload: dict,
    command_center: ExecutiveCommandCenter | None = None,
) -> dict:
    try:
        mission = (command_center or EXECUTIVE_COMMAND_CENTER).manage_mission(mission_id, action, payload)
    except KeyError as exc:
        return {"ok": False, "message": str(exc), "status_code": 404}
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "status_code": 409}
    return {"ok": True, "mission": mission, "action": action}


def clean_chat_text(text: str) -> str:
    text = text.strip()
    for start, end in (("<think>", "</think>"), ("<|channel>thought", "<channel|>")):
        while start in text and end in text:
            before, rest = text.split(start, 1)
            _, after = rest.split(end, 1)
            text = (before + after).strip()
    if text.startswith("Thinking Process:"):
        chunks = [chunk.strip() for chunk in text.split("\n\n") if chunk.strip()]
        if chunks:
            text = chunks[-1]
    if text.startswith("Action: Output"):
        text = text.splitlines()[-1].strip()
    return text.strip().strip('"')


def _strip_command_prefix(prompt: str, prefixes: tuple[str, ...]) -> str:
    lowered = prompt.strip().casefold()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            return prompt.strip()[len(prefix):].strip(" :-\n\t")
    return prompt.strip()


def _run_cli_command(command_template: str | None, default_command: list[str], prompt: str, route: str) -> dict:
    if not FUSIONDESK_AGENT_CLI_ENABLED:
        return {
            "ok": False,
            "message": f"{route} routing is configured but CLI execution is disabled. Set FUSIONDESK_AGENT_CLI_ENABLED=true to enable it.",
            "route": route,
            "router_status": route,
            "seat_engine_status": "Bypassed",
            "local_model_status": "Bypassed",
        }

    if command_template:
        rendered = command_template.replace("{prompt}", prompt)
        cmd = shlex.split(rendered)
        if "{prompt}" not in command_template:
            cmd.append(prompt)
    else:
        cmd = default_command

    try:
        proc = run(cmd, timeout=180)
    except Exception as exc:
        return {
            "ok": False,
            "message": f"{route} command failed to start: {exc}",
            "route": route,
            "router_status": route,
            "seat_engine_status": "Bypassed",
            "local_model_status": "Bypassed",
        }
    output = (proc.stdout or proc.stderr or "").strip()
    return {
        "ok": proc.returncode == 0,
        "message": output or f"{route} returned no output.",
        "route": route,
        "router_status": route,
        "seat_engine_status": "Bypassed",
        "local_model_status": "Bypassed",
        "returncode": proc.returncode,
    }


def run_claude_code_command(prompt: str) -> dict:
    command_template = os.environ.get("CLAUDE_CODE_COMMAND")
    return _run_cli_command(
        command_template,
        [CLAUDE_BIN, "-p", prompt],
        prompt,
        "claude_code",
    )


def run_codex_command(prompt: str) -> dict:
    command_template = os.environ.get("CODEX_COMMAND")
    return _run_cli_command(
        command_template,
        [CODEX_BIN, "exec", "--skip-git-repo-check", prompt],
        prompt,
        "codex",
    )


def route_remote_command(prompt: str, history: list[dict] | None = None) -> dict:
    text = prompt.strip()
    lowered = text.casefold()
    if not text:
        return {"ok": False, "message": "Type a command first.", "route": "empty"}
    if lowered in {"/health", "health", "status"}:
        return {"ok": True, "message": json.dumps(backend_health(), indent=2), "route": "health", "health": backend_health()}
    if lowered.startswith("/claude ") or lowered.startswith("claude code ") or lowered.startswith("claude:"):
        task = _strip_command_prefix(text, ("/claude", "claude code", "claude:"))
        return executive_command_chat(task, history=history or [])
    if lowered.startswith("/codex ") or lowered.startswith("codex:") or lowered.startswith("codex "):
        task = _strip_command_prefix(text, ("/codex", "codex:", "codex"))
        return executive_command_chat(task, history=history or [])
    if lowered.startswith("/trademaster ") or "trademaster" in lowered:
        task = _strip_command_prefix(text, ("/trademaster",))
        return executive_command_chat(f"Use FusionDesk {task}", history=history or [])
    return executive_command_chat(text, history or [])


def start_model() -> dict:
    current = health()
    if current.get("status") == "ok":
        return {"ok": True, "message": "Model server is already running.", "health": current}

    if not MLX_PYTHON.exists() or not MLX_SERVER.exists():
        return {"ok": False, "message": "MLX Python/server is not installed."}

    log = MLX_LOG.open("ab", buffering=0)
    env = os.environ.copy()
    env["MLX_MODEL"] = MODEL
    env["MLX_PORT"] = str(MLX_PORT)
    subprocess.Popen(
        [str(MLX_PYTHON), str(MLX_SERVER)],
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        env=env,
        start_new_session=True,
    )

    deadline = time.time() + 35
    while time.time() < deadline:
        current = health()
        if current.get("status") == "ok":
            return {"ok": True, "message": "Model server is online.", "health": current}
        time.sleep(1)
    return {"ok": False, "message": "Model server did not answer yet. Check logs.", "log": read_tail(MLX_LOG)}


def stop_model() -> dict:
    pid = lsof_port_pid(MLX_PORT)
    if not pid:
        return {"ok": True, "message": "Model server is already stopped."}
    try:
        os.kill(int(pid), signal.SIGTERM)
        return {"ok": True, "message": f"Stopped model server PID {pid}."}
    except Exception as exc:
        return {"ok": False, "message": f"Could not stop PID {pid}: {exc}"}


def open_claude() -> dict:
    if not DESKTOP_COMMAND.exists():
        return {"ok": False, "message": "Desktop Claude Local.command was not found."}
    proc = run(["/usr/bin/open", str(DESKTOP_COMMAND)], timeout=5)
    return {"ok": proc.returncode == 0, "message": "Opening Claude Local." if proc.returncode == 0 else proc.stderr}


def send_phone_test() -> dict:
    if not PHONE_SEND.exists():
        return {"ok": False, "message": "Phone bridge is not installed."}
    msg = "Claude Stack Dashboard test message."
    proc = run([str(PHONE_SEND), msg], timeout=30)
    return {"ok": proc.returncode == 0, "message": "Sent phone test message." if proc.returncode == 0 else proc.stderr}


def telegram_status() -> dict:
    service = TELEGRAM_SERVICE
    return {
        "enabled": TELEGRAM_BOT_ENABLED,
        "activation": "auto" if TELEGRAM_BOT_MODE == "auto" else "explicit",
        "configured": bool(TELEGRAM_BOT_TOKEN),
        "chatRestricted": bool(TELEGRAM_ALLOWED_CHAT_ID),
        "allowedChatId": bool(TELEGRAM_ALLOWED_CHAT_ID),
        "running": bool(service and service.is_alive()),
        "lastError": getattr(service, "last_error", "") if service else "",
        "lastUpdateId": getattr(service, "last_update_id", None) if service else None,
    }


class TelegramBotService(threading.Thread):
    def __init__(self, token: str):
        super().__init__(daemon=True)
        self.token = token
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.stop_event = threading.Event()
        self.last_error = ""
        self.last_update_id = None

    def api(self, method: str, payload: dict | None = None, timeout: int = 35) -> dict:
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["content-type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}/{method}", data=data, headers=headers, method="POST" if payload else "GET")
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8"))

    def send_message(self, chat_id: int | str, text: str) -> None:
        chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)] or [""]
        for chunk in chunks:
            self.api("sendMessage", {"chat_id": chat_id, "text": chunk})

    def chat_allowed(self, chat_id: int | str) -> bool:
        return not TELEGRAM_ALLOWED_CHAT_ID or str(chat_id) == TELEGRAM_ALLOWED_CHAT_ID

    def handle_message(self, message: dict) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = str(message.get("text") or "").strip()
        if not chat_id or not text:
            return
        if not self.chat_allowed(chat_id):
            self.send_message(chat_id, "FusionDesk rejected this chat. Set TELEGRAM_ALLOWED_CHAT_ID to this chat id if it is yours.")
            return

        trace("telegram.command.received", chat_id=chat_id, text=text)
        session_id = f"telegram:{chat_id}"
        SESSION_STORE.append_message(session_id, "user", text, metadata={"source": "telegram"})
        result = route_remote_command(text, SESSION_STORE.messages(session_id))
        response = result.get("message") or json.dumps(result, indent=2)
        SESSION_STORE.append_message(
            session_id,
            "assistant",
            response,
            metadata={"source": "telegram", "route": result.get("route")},
        )
        self.send_message(chat_id, response)
        trace("telegram.command.returned", chat_id=chat_id, ok=result.get("ok"), route=result.get("route"))

    def run(self) -> None:
        offset = None
        trace("telegram.start")
        while not self.stop_event.is_set():
            try:
                query = {"timeout": 25}
                if offset is not None:
                    query["offset"] = offset
                url = f"{self.base_url}/getUpdates?{urlencode(query)}"
                with urllib.request.urlopen(url, timeout=35) as res:
                    data = json.loads(res.read().decode("utf-8"))
                for update in data.get("result", []):
                    update_id = update.get("update_id")
                    if update_id is not None:
                        offset = update_id + 1
                        self.last_update_id = update_id
                    message = update.get("message") or update.get("edited_message")
                    if message:
                        self.handle_message(message)
                self.last_error = ""
            except Exception as exc:
                self.last_error = str(exc)
                trace("telegram.error", error=str(exc))
                time.sleep(5)


def start_telegram_service() -> None:
    global TELEGRAM_SERVICE
    if not TELEGRAM_BOT_ENABLED:
        return
    if not TELEGRAM_BOT_TOKEN:
        trace("telegram.disabled", reason="missing_token")
        return
    if TELEGRAM_SERVICE and TELEGRAM_SERVICE.is_alive():
        return
    TELEGRAM_SERVICE = TelegramBotService(TELEGRAM_BOT_TOKEN)
    TELEGRAM_SERVICE.start()


def open_flint_github() -> dict:
    proc = run(["/usr/bin/open", FLINT_URL], timeout=5)
    return {"ok": proc.returncode == 0, "message": "Opening Flint GitHub." if proc.returncode == 0 else proc.stderr}


def chat(prompt: str, history: list[dict]) -> dict:
    trace("chat.enter", prompt=prompt)
    stage = "local_model_health"
    if health().get("status") != "ok":
        trace("chat.health.offline_return_unavailable")
        return {
            "ok": False,
            "message": "Local model unavailable at stage: local_model_health",
            "error_stage": "local_model_health",
            "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
            "route": "local_model",
            "router_status": "Local Model",
            "seat_engine_status": "Bypassed",
            "local_model_status": "Unavailable: local_model_health",
        }

    messages = []
    for item in history[-12:]:
        role = item.get("role")
        content = item.get("content", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": "claude-sonnet-4-6",
        "max_tokens": 768,
        "messages": messages,
    }
    req = urllib.request.Request(
        f"{MLX_URL}/v1/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": "sk-local"},
        method="POST",
    )
    try:
        stage = "local_model_generation"
        trace("chat.mlx.request.start", url=f"{MLX_URL}/v1/messages")
        with urllib.request.urlopen(req, timeout=STAGE_TIMEOUT_SECONDS) as res:
            data = json.loads(res.read().decode("utf-8"))
        trace("chat.mlx.request.returned", usage=data.get("usage", {}))
        stage = "local_model_response_parse"
        text = "\n".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")
        message = clean_chat_text(text)
        if not message or message == "(No output)":
            trace("chat.empty_response", error_stage=stage)
            return {
                "ok": False,
                "message": "Local model returned no text at stage: local_model_response_parse",
                "error_stage": "local_model_response_parse",
                "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
                "route": "local_model",
                "router_status": "Local Model",
                "seat_engine_status": "Bypassed",
                "local_model_status": "No text: local_model_response_parse",
            }
        result = {
            "ok": True,
            "message": message,
            "usage": data.get("usage", {}),
            "route": "local_model",
            "router_status": "Local Model",
            "seat_engine_status": "Bypassed",
            "local_model_status": "Online",
        }
        trace("chat.return", ok=True)
        return result
    except urllib.error.HTTPError as exc:
        message = exc.read().decode("utf-8", errors="replace")
        trace("chat.mlx.http_error", status=exc.code, message=message, error_stage=stage)
        return {
            "ok": False,
            "message": f"Local model HTTP error at stage: {stage}",
            "detail": message,
            "error_stage": stage,
            "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
            "route": "local_model",
            "router_status": "Local Model",
            "seat_engine_status": "Bypassed",
            "local_model_status": f"HTTP error: {stage}",
        }
    except TimeoutError as exc:
        trace("chat.timeout", error=str(exc), error_stage=stage, traceback=traceback.format_exc())
        return qwen_timeout_response(stage, str(exc))
    except Exception as exc:
        is_timeout = "timed out" in str(exc).casefold()
        trace("chat.exception", error=str(exc), error_stage=stage, timeout=is_timeout, traceback=traceback.format_exc())
        if is_timeout:
            return qwen_timeout_response(stage, str(exc))
        status = f"Timed out: {stage}" if is_timeout else f"Unavailable: {stage}"
        return {
            "ok": False,
            "message": f"Local model unavailable at stage: {stage}",
            "detail": str(exc),
            "error_stage": stage,
            "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
            "route": "local_model",
            "router_status": "Local Model",
            "seat_engine_status": "Bypassed",
            "local_model_status": status,
        }


def is_fusiondesk_chat(prompt: str) -> bool:
    normalized = prompt.strip().casefold()
    return any(phrase in normalized for phrase in FUSIONDESK_INTENT_PHRASES)


def chat_route(prompt: str) -> str:
    if is_fusiondesk_chat(prompt):
        return "fusiondesk_assign"
    route = default_chat_route()
    if route == "fusiondesk":
        return "fusiondesk_default"
    if route == "disabled":
        return "disabled"
    return "qwen"


def route_chat(prompt: str, history: list[dict]) -> dict:
    route = chat_route(prompt)
    if route in {"fusiondesk_assign", "fusiondesk_default", "qwen"}:
        trace("router.route", route_selected="executive_command_center", skipped_local_model=True)
        return executive_command_chat(prompt, history=history)
    if route == "disabled":
        trace("router.route", route_selected="executive_command_center", skipped_local_model=True, reason="normal_command")
        return executive_command_chat(prompt, history=history)
    trace("router.route", route_selected="executive_command_center", skipped_local_model=True)
    return executive_command_chat(prompt, history=history)


def fusiondesk_task_from_prompt(prompt: str) -> str:
    task = prompt.strip()
    lowered = task.casefold()
    if lowered.startswith("use fusiondesk"):
        task = task[len("use fusiondesk"):].strip(" :-\n\t") or prompt.strip()
    return task


def executive_command_chat(prompt: str, history: list[dict] | None = None) -> dict:
    trace("executive_command_chat.enter", prompt=prompt)
    task = fusiondesk_task_from_prompt(prompt)
    result = executive_command_response({"user_goal": task})
    command = result.get("command") or {}
    mission = command.get("mission") or {}
    message = mission.get("final_answer") or command.get("report") or result.get("message") or ""
    execution = mission.get("execution") or {}
    response = {
        "ok": bool(result.get("ok")) and command.get("status") == "complete",
        "message": message,
        "command": command,
        "mission": mission,
        "execution": execution,
        "route": "executive_command_center",
        "router_status": "Executive Command Center",
        "seat_engine_status": "Executed" if mission.get("seat_plan") else "Unavailable",
        "local_model_status": "Bypassed",
    }
    trace("executive_command_chat.return", ok=response["ok"], mission_id=mission.get("id"))
    return response


def fusiondesk_chat(prompt: str, history: list[dict] | None = None) -> dict:
    return executive_command_chat(prompt, history=history)


def seat_assignment(payload: dict) -> dict:
    trace("seat_assignment.enter", keys=sorted(payload.keys()))
    task = str(payload.get("task", "")).strip()
    if not task:
        trace("seat_assignment.reject", reason="missing_task")
        return {"ok": False, "message": "Task is required."}

    skill = str(payload.get("skill") or payload.get("selected_skill") or "").strip() or None
    mode = str(payload.get("mode") or "").strip() or None
    cost = str(payload.get("costPreference") or payload.get("cost_preference") or "balanced").strip()
    quality = str(payload.get("qualityPreference") or payload.get("quality_preference") or "balanced").strip()
    available_models = payload.get("available_models")
    if available_models is not None and not isinstance(available_models, list):
        available_models = None
    connector_requirements = payload.get("connector_requirements")
    if connector_requirements is not None and not isinstance(connector_requirements, list):
        connector_requirements = None

    try:
        trace(
            "seat_assignment.engine.start",
            task=task,
            skill=skill,
            mode=mode,
            cost=cost,
            quality=quality,
        )
        result = run_stage(
            "seat_assignment.engine",
            lambda: SeatAssignmentEngine.load().assign(
                task=task,
                selected_skill=skill,
                mode=mode,
                available_models=available_models,
                connector_requirements=connector_requirements,
                cost_preference=cost,
                quality_preference=quality,
            ),
        )
        trace(
            "seat_assignment.engine.returned",
            selected_skill=result.get("selected_skill"),
            mode=result.get("mode"),
            confidence=result.get("confidence"),
        )
        return {"ok": True, **result}
    except StageTimeout as exc:
        trace("seat_assignment.timeout", error_stage=exc.stage)
        return {
            "ok": False,
            "message": str(exc),
            "error_stage": exc.stage,
            "stage_timeout_seconds": STAGE_TIMEOUT_SECONDS,
        }
    except Exception as exc:
        trace("seat_assignment.exception", error=str(exc), traceback=traceback.format_exc())
        return {"ok": False, "message": str(exc)}


def model_generate_response(payload: dict, model_router=None) -> dict:
    requested_model = str(payload.get("model") or "").strip()
    prompt = str(payload.get("prompt") or "").strip()
    if not requested_model or not prompt:
        return {
            "ok": False,
            "model": requested_model or None,
            "text": "",
            "error": "model and prompt are required.",
            "raw": None,
            "status": "invalid_request",
        }
    provider_model = resolve_executable_model(requested_model)
    if not provider_model:
        return {
            "ok": False,
            "model": requested_model,
            "text": "",
            "error": f"Model is not active in the execution registry: {requested_model}",
            "raw": None,
            "status": "inactive_model",
        }
    router = model_router or MISSION_RUNTIME.model_router
    if not router:
        return {
            "ok": False,
            "model": provider_model,
            "text": "",
            "error": "Model Router is not configured.",
            "raw": None,
            "status": "not_connected",
        }
    plan = {
        "task": prompt,
        "selected_skill": "diagnostics.model_generate",
        "mode": "SOLO",
        "connectors": ["openrouter"],
        "seat_assignments": [{"seat": "judge", "model": requested_model, "reason": "Explicit model diagnostic"}],
        "preferred_models": [requested_model],
        "strict_preferred_models": True,
        "warnings": [],
    }
    result = router.route(task=prompt, seat_plan=plan, memory_context={"recap": "Explicit model health check."})
    ok = bool(result.get("ok"))
    execution = result.get("execution") or {}
    return {
        "ok": ok,
        "model": execution.get("model") or provider_model,
        "text": result.get("answer") or result.get("message") or "" if ok else "",
        "error": "" if ok else result.get("message") or "Model execution failed.",
        "raw": {"execution": execution, "stage": result.get("stage")},
        "status": "success" if ok else "error",
    }


def status() -> dict:
    h = health()
    pid = lsof_port_pid(MLX_PORT)
    server_status = h.get("status", "offline")
    if not LOCAL_CHAT_ENABLED:
        local_qwen_status = "Disabled"
    elif server_status == "ok":
        local_qwen_status = "Online but slow"
    else:
        local_qwen_status = "Error"
    return {
        "model": MODEL,
        "modelCached": MODEL_CACHE.exists(),
        "server": server_status,
        "serverModel": h.get("model", MODEL),
        "serverPid": pid,
        "fusiondeskStatus": "Ready",
        "localQwenStatus": local_qwen_status,
        "localChatEnabled": LOCAL_CHAT_ENABLED,
        "defaultChatRoute": default_chat_route(),
        "sessionStoreReady": SESSION_STORE_PATH.parent.exists(),
        "agentCliEnabled": FUSIONDESK_AGENT_CLI_ENABLED,
        "telegram": telegram_status(),
        "claude": claude_version(),
        "phoneTarget": phone_target(),
        "phoneReady": PHONE_SEND.exists() and PHONE_CONFIG.exists(),
        "desktopLauncher": DESKTOP_COMMAND.exists(),
        "lanUrl": lan_url(),
        "flint": flint_status(),
        "log": read_tail(MLX_LOG, 6000),
    }




class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        (LOG_DIR / "dashboard.log").open("a").write(f"{time.strftime('%H:%M:%S')} {fmt % args}\n")

    def send_json(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        trace("http.response.start", path=getattr(self, "path", ""), code=code, bytes=len(body))
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("cache-control", "no-store, max-age=0")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        trace("http.response.sent", path=getattr(self, "path", ""), code=code)

    def send_stream_event(self, payload: dict) -> bool:
        try:
            self.wfile.write(json.dumps(payload).encode("utf-8") + b"\n")
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, OSError) as exc:
            trace("stream.client_disconnected", error=str(exc))
            return False

    def send_openai_event_stream(self, chunks: list[dict]) -> None:
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-store, max-age=0")
        self.send_header("connection", "keep-alive")
        self.send_header("x-accel-buffering", "no")
        self.end_headers()
        try:
            for chunk in chunks:
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
                self.wfile.flush()
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError) as exc:
            trace("openai.stream.client_disconnected", error=str(exc))
        self.close_connection = True

    def openai_authorized(self) -> bool:
        expected = os.environ.get("FUSIONDESK_API_KEY", "").strip()
        if not expected:
            return True
        supplied = self.headers.get("Authorization", "").strip()
        return supplied == f"Bearer {expected}"

    def require_openai_authorization(self) -> bool:
        if self.openai_authorized():
            return True
        error = OpenAICompatibilityError(
            "Invalid FusionDesk API key.",
            status_code=401,
            error_type="authentication_error",
            code="invalid_api_key",
        )
        self.send_json(error.to_dict(), error.status_code)
        return False

    def send_executive_event_stream(
        self,
        snapshot_provider,
        *,
        last_event_id: str | None = None,
    ) -> None:
        """Stream persisted Executive events; no synthetic mission events are created."""
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-store, max-age=0")
        self.send_header("connection", "keep-alive")
        self.send_header("x-accel-buffering", "no")
        self.end_headers()
        stream = ExecutiveEventStream(snapshot_provider)
        for frame in stream.frames(last_event_id=last_event_id):
            try:
                self.wfile.write(frame.encode())
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError) as exc:
                trace("executive.events.client_disconnected", error=str(exc))
                return
        self.close_connection = True

    def stream_fusiondesk_chat(self, prompt: str, session_id: str | None = None) -> None:
        task = fusiondesk_task_from_prompt(prompt)
        trace("stream.executive.start", task=task)
        self.send_response(200)
        self.send_header("content-type", "application/x-ndjson")
        self.send_header("cache-control", "no-store, max-age=0")
        self.end_headers()

        assistant_id = None
        if session_id:
            SESSION_STORE.append_message(session_id, "user", prompt, metadata={"source": "dashboard", "route": "fusiondesk"})
            assistant = SESSION_STORE.append_message(
                session_id,
                "assistant",
                "Thinking...",
                status="running",
                metadata={"source": "dashboard", "route": "fusiondesk"},
            )
            assistant_id = assistant["id"]

        result = executive_command_chat(task, history=SESSION_STORE.messages(session_id) if session_id else [])
        command = result.get("command") or {}
        mission = result.get("mission") or {}
        self.send_stream_event(
            {
                "type": "plan",
                "route": "executive_command_center",
                "mission_id": mission.get("id"),
                "workflow": mission.get("workflow"),
                "seat_assignments": (mission.get("seat_plan") or {}).get("seat_assignments"),
                "runtime_steps": mission.get("runtime_steps") or (mission.get("execution") or {}).get("runtime_steps"),
            }
        )
        message = result.get("message") or ""
        if session_id and assistant_id:
            SESSION_STORE.update_message(
                session_id,
                assistant_id,
                content=message,
                status="done" if result.get("ok") else "error",
                metadata={"command_id": command.get("id"), "mission_id": mission.get("id"), "execution": result.get("execution", {})},
            )
        self.send_stream_event({"type": "done" if result.get("ok") else "error", "message": message, "command": command, "mission": mission})
        trace("stream.executive.sent", task=task, ok=result.get("ok"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path in {"/health", "/api/health"}:
            self.send_json(backend_health())
            return
        if path == "/v1/models":
            if not self.require_openai_authorization():
                return
            self.send_json(OPENAI_COMPATIBILITY_API.models())
            return
        if path == "/api/status":
            self.send_json(status())
            return
        if path == "/api/system/health":
            self.send_json(system_health())
            return
        if path == "/api/presence":
            self.send_json(presence_snapshot())
            return
        if path == "/api/diagnostics/incidents":
            include_resolved = (query.get("include_resolved") or ["false"])[0].casefold() in {"1", "true", "yes"}
            self.send_json(diagnostics_incidents(include_resolved=include_resolved))
            return
        if path == "/api/reality/audit":
            self.send_json(runtime_reality_audit())
            return
        if path == "/api/reality/smoke":
            self.send_json(reality_smoke_check())
            return
        if path == "/api/executive":
            self.send_json(EXECUTIVE_COMMAND_CENTER.dashboard_snapshot(system_health()))
            return
        if path == "/api/executive/view":
            self.send_json(
                executive_view_snapshot(
                    command_id=(query.get("command_id") or [None])[0],
                    mission_id=(query.get("mission_id") or [None])[0],
                )
            )
            return
        if path == "/api/executive/events":
            command_id = (query.get("command_id") or [None])[0]
            mission_id = (query.get("mission_id") or [None])[0]
            self.send_executive_event_stream(
                lambda: executive_view_snapshot(command_id=command_id, mission_id=mission_id),
                last_event_id=self.headers.get("Last-Event-ID") or (query.get("last_event_id") or [None])[0],
            )
            return
        if path == "/api/executive/commands":
            self.send_json({"ok": True, "commands": EXECUTIVE_COMMAND_CENTER.list_commands()})
            return
        if path.startswith("/api/executive/command/"):
            command_id = path.rsplit("/", 1)[-1]
            result = executive_contract_command_status(command_id)
            status_code = int(result.pop("status_code", 200))
            self.send_json(result, status_code)
            return
        if path.startswith("/api/executive/plan/"):
            plan_id = path.rsplit("/", 1)[-1]
            result = executive_plan_status(plan_id)
            status_code = int(result.pop("status_code", 200))
            self.send_json(result, status_code)
            return
        if path.startswith("/api/executive/commands/"):
            command_id = path.rsplit("/", 1)[-1]
            command = EXECUTIVE_COMMAND_CENTER.get_command(command_id)
            if command:
                self.send_json({"ok": True, "command": command})
            else:
                self.send_json({"ok": False, "message": "Executive command not found."}, 404)
            return
        if path == "/api/models/status":
            self.send_json(model_status())
            return
        if path == "/api/models":
            self.send_json({"ok": True, **model_registry_for_api()})
            return
        if path == "/api/capabilities":
            self.send_json(capability_matrix())
            return
        if path == "/api/capabilities/access":
            self.send_json({"ok": True, **capability_access_snapshot()})
            return
        if path == "/api/missions":
            self.send_json({"ok": True, "missions": MISSION_RUNTIME.list_missions()})
            return
        if path.startswith("/api/missions/"):
            mission_id = path.rsplit("/", 1)[-1]
            mission = MISSION_RUNTIME.get_mission(mission_id)
            if mission:
                self.send_json({"ok": True, "mission": mission})
            else:
                self.send_json({"ok": False, "message": "Mission not found."}, 404)
            return
        if path == "/api/trademaster/status":
            self.send_json(trademaster_status())
            return
        if path == "/api/session":
            session_id = normalize_session_id((query.get("session_id") or [""])[0])
            session = SESSION_STORE.get(session_id)
            messages = session.get("messages", [])
            self.send_json({
                "ok": True,
                "session_id": session_id,
                "messages": messages,
                "facts": extract_user_facts(messages),
                "memory_recap": session_memory_recap(messages),
            })
            return
        if path == "/assets/logo.png":
            self.serve_file(ROOT / "assets" / "icons" / "claude-local-thumbnail.png", "image/png")
            return
        target = STATIC / ("index.html" if path == "/" else path.lstrip("/"))
        if target.resolve().is_relative_to(STATIC.resolve()) and target.exists():
            ctype = (
                "text/html"
                if target.suffix == ".html"
                else "text/css"
                if target.suffix == ".css"
                else "application/json"
                if target.suffix == ".json"
                else "application/javascript"
            )
            self.serve_file(target, ctype)
            return
        self.send_error(404)

    def serve_file(self, path: Path, ctype: str) -> None:
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("content-type", ctype)
        self.send_header("cache-control", "no-store, max-age=0")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(body or "{}")
        except json.JSONDecodeError:
            payload = {}
        path = urlparse(self.path).path
        trace("ui.request", path=path, method="POST", bytes=length)
        trace("router.enter", path=path)
        if path == "/v1/chat/completions":
            if not self.require_openai_authorization():
                return
            try:
                if payload.get("stream"):
                    chunks = list(OPENAI_COMPATIBILITY_API.chat_completion_chunks(payload))
                    self.send_openai_event_stream(chunks)
                else:
                    self.send_json(OPENAI_COMPATIBILITY_API.chat_completion(payload))
            except OpenAICompatibilityError as exc:
                self.send_json(exc.to_dict(), exc.status_code)
            return
        openai_parts = path.strip("/").split("/")
        if (
            len(openai_parts) == 5
            and openai_parts[:3] == ["v1", "fusiondesk", "missions"]
            and openai_parts[4] == "cancel"
        ):
            if not self.require_openai_authorization():
                return
            try:
                result = OPENAI_COMPATIBILITY_API.cancel_mission(
                    openai_parts[3],
                    reason=str(payload.get("reason") or "Cancelled by Open WebUI client."),
                )
                self.send_json(result)
            except OpenAICompatibilityError as exc:
                self.send_json(exc.to_dict(), exc.status_code)
            return
        actions = {
            "/api/model/start": start_model,
            "/api/model/stop": stop_model,
            "/api/claude/open": open_claude,
            "/api/phone/test": send_phone_test,
            "/api/flint/github": open_flint_github,
        }
        if path in actions:
            self.send_json(actions[path]())
            return
        if path == "/api/chat":
            prompt = str(payload.get("prompt", "")).strip()
            if not prompt:
                self.send_json({"ok": False, "message": "Type a message first."}, 400)
                return
            session_id = normalize_session_id(payload.get("session_id"))
            history = payload.get("history") or SESSION_STORE.messages(session_id)
            SESSION_STORE.append_message(session_id, "user", prompt, metadata={"source": "dashboard"})
            trace("router.chat", prompt=prompt)
            result = route_remote_command(prompt, history)
            SESSION_STORE.append_message(
                session_id,
                "assistant",
                result.get("message", ""),
                status="done" if result.get("ok") else "error",
                metadata={"source": "dashboard", "route": result.get("route")},
            )
            self.send_json(result)
            return
        if path == "/api/chat/stream":
            prompt = str(payload.get("prompt", "")).strip()
            if not prompt:
                self.send_json({"ok": False, "message": "Type a message first."}, 400)
                return
            session_id = normalize_session_id(payload.get("session_id"))
            route = chat_route(prompt)
            trace("router.chat.stream", prompt=prompt, route=route)
            if route in {"fusiondesk_assign", "fusiondesk_default"}:
                trace("router.route", route_selected=route, skipped_local_model=True)
                self.stream_fusiondesk_chat(prompt, session_id)
                return
            history = payload.get("history") or SESSION_STORE.messages(session_id)
            SESSION_STORE.append_message(session_id, "user", prompt, metadata={"source": "dashboard"})
            result = route_remote_command(prompt, history)
            SESSION_STORE.append_message(
                session_id,
                "assistant",
                result.get("message", ""),
                status="done" if result.get("ok") else "error",
                metadata={"source": "dashboard", "route": result.get("route")},
            )
            self.send_json(result)
            return
        if path == "/api/fusiondesk/assign":
            trace("router.fusiondesk.assign_endpoint", route_selected="executive_command_center", skipped_local_model=True)
            task = str(payload.get("task") or payload.get("user_goal") or payload.get("goal") or "").strip()
            if not task:
                self.send_json({"ok": False, "message": "Task is required."}, 400)
                return
            result = executive_command_response({"user_goal": task})
            self.send_json(result, 200 if result.get("ok") else 400)
            return
        if path == "/api/model/generate":
            trace("router.model.generate", route_selected="model_router", skipped_local_model=True)
            result = model_generate_response(payload)
            self.send_json(result, 200 if result.get("ok") else 502)
            return
        if path == "/api/diagnostics/scan":
            trace("router.diagnostics.scan", route_selected="bugready", skipped_local_model=True)
            result = diagnostics_scan(payload)
            self.send_json(result, 200 if result.get("ok") else 500)
            return
        if path == "/api/diagnostics/recover":
            trace("router.diagnostics.recover", route_selected="bugready", skipped_local_model=True)
            result = diagnostics_recover(payload)
            self.send_json(result, 200 if result.get("ok") else 404)
            return
        mission_parts = path.strip("/").split("/")
        if len(mission_parts) == 4 and mission_parts[:2] == ["api", "missions"]:
            mission_id, action = mission_parts[2], mission_parts[3]
            if action in {"approve", "reject", "resume", "pause", "cancel", "recover"}:
                trace(
                    "router.missions.lifecycle",
                    route_selected="executive_command_center",
                    mission_id=mission_id,
                    action=action,
                    skipped_local_model=True,
                )
                result = mission_lifecycle_response(mission_id, action, payload)
                status_code = int(result.pop("status_code", 200 if result.get("ok") else 409))
                self.send_json(result, status_code)
                return
        if path == "/api/missions":
            trace("router.missions.create", route_selected="executive_command_center", skipped_local_model=True)
            result = mission_response(payload)
            self.send_json(result, 200 if result.get("ok") else 400)
            return
        if path == "/api/executive/commands":
            trace("router.executive.command", route_selected="executive_command_center", skipped_local_model=True)
            result = executive_command_response(payload)
            self.send_json(result, 200 if result.get("ok") else 400)
            return
        if path == "/api/executive/command":
            trace("router.executive.command.contract", route_selected="executive_router", skipped_local_model=True)
            result = executive_contract_command_response(payload)
            status_code = int(result.pop("status_code", 200 if result.get("ok") else 422))
            self.send_json(result, status_code)
            return
        if path == "/api/executive/plan":
            trace("router.executive.plan", route_selected="executive_planner", skipped_local_model=True)
            result = executive_plan_response(payload)
            status_code = int(result.pop("status_code", 200 if result.get("ok") else 500))
            self.send_json(result, status_code)
            return
        if path == "/api/command":
            prompt = str(payload.get("prompt", "")).strip()
            session_id = normalize_session_id(payload.get("session_id"))
            if not prompt:
                self.send_json({"ok": False, "message": "Type a command first."}, 400)
                return
            SESSION_STORE.append_message(session_id, "user", prompt, metadata={"source": "dashboard-command"})
            result = route_remote_command(prompt, SESSION_STORE.messages(session_id))
            SESSION_STORE.append_message(
                session_id,
                "assistant",
                result.get("message", ""),
                status="done" if result.get("ok") else "error",
                metadata={"source": "dashboard-command", "route": result.get("route")},
            )
            self.send_json(result)
            return
        if path == "/api/session/clear":
            session_id = normalize_session_id(payload.get("session_id"))
            SESSION_STORE.clear(session_id)
            self.send_json({"ok": True, "message": "Session cleared.", "session_id": session_id})
            return
        if path == "/api/trademaster/review":
            self.send_json(run_trademaster_review(payload))
            return
        self.send_error(404)


def main() -> None:
    start_telegram_service()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Claude Stack Dashboard: http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
