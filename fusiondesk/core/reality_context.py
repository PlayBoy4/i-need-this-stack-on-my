"""Read-only Reality Context collection for FusionDesk engineering audits."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[2]
SECRET_KEY_PATTERN = re.compile(r"(api[_-]?key|token|secret|password|cookie|authorization|credential)", re.IGNORECASE)
SECRET_VALUE_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|sk-or-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if SECRET_KEY_PATTERN.search(str(key)):
                redacted[key] = "[REDACTED]"
            else:
                redacted[key] = redact_secrets(item)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        return SECRET_VALUE_PATTERN.sub("[REDACTED]", _redact_remote_credentials(value))
    return value


def is_reality_context_command(user_goal: str) -> bool:
    text = str(user_goal or "").casefold()
    if not text:
        return False
    engineering_terms = (
        "audit",
        "self-audit",
        "self audit",
        "execution pipeline",
        "execution path",
        "runtime",
        "runtime dispatcher",
        "filesystem task",
        "engineering state",
        "highest-priority blocker",
        "highest priority blocker",
        "self improvement",
        "self-improvement",
        "stage gate",
        "improve fusiondesk",
        "reliable real-world execution",
        "repository",
        "repo identity",
        "git state",
        "system health",
        "why you cannot",
        "why fusiondesk cannot",
        "diagnose fusiondesk",
        "current fusiondesk",
    )
    scope_terms = ("fusiondesk", "execution", "runtime", "repository", "repo", "git", "filesystem", "self")
    return any(term in text for term in engineering_terms) and any(term in text for term in scope_terms)


def build_reality_audit_prompt(user_goal: str, context: dict[str, Any]) -> str:
    return (
        f"User command:\n{user_goal}\n\n"
        f"{format_reality_context_for_prompt(context)}\n\n"
        "Use only the verified Reality Context below for internal FusionDesk engineering claims. "
        "Do not answer with a generic self-inspection refusal. If evidence is missing, mark it UNKNOWN. "
        "Separate FACT, INFERENCE, and UNKNOWN explicitly. Return these exact top-level fields:\n"
        "- audit_status\n"
        "- repository\n"
        "- runtime_components\n"
        "- execution_path\n"
        "- evidence\n"
        "- failures\n"
        "- bypasses\n"
        "- proposed_next_repair\n"
        "- validation_plan\n"
        "- confidence\n"
        "- context_collected_at"
    )


def format_reality_context_for_prompt(context: dict[str, Any]) -> str:
    return (
        "Reality Context (verified read-only evidence; secrets redacted):\n"
        f"{json.dumps(redact_secrets(context), indent=2, sort_keys=True)}"
    )


class RealityContextCollector:
    """Collects bounded, read-only evidence for FusionDesk self-audit missions."""

    def __init__(
        self,
        *,
        root: Path | str = ROOT,
        timeout_seconds: float = 2.0,
        dashboard_port: int | None = None,
        command_runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        urlopen: Callable[..., Any] | None = None,
    ):
        self.root = Path(root).resolve()
        self.timeout_seconds = timeout_seconds
        self.dashboard_port = dashboard_port or int(os.environ.get("CLAUDE_DASHBOARD_PORT", "4899"))
        self.command_runner = command_runner or subprocess.run
        self.urlopen = urlopen or urllib.request.urlopen

    def collect(
        self,
        *,
        mission_runtime: Any | None = None,
        command_center: Any | None = None,
        system_health: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        context: dict[str, Any] = {
            "context_collected_at": utc_now(),
            "collector": "RealityContextCollector",
            "read_only": True,
            "timeout_seconds": self.timeout_seconds,
            "repository": {},
            "runtime_components": {},
            "server_state": {},
            "validation_state": {},
            "execution_graph": {},
            "collector_failures": [],
        }
        self._safe_collect(context, "repository", lambda: self._collect_repository())
        self._safe_collect(context, "runtime_components", lambda: self._collect_runtime_components(mission_runtime, command_center))
        self._safe_collect(context, "server_state", lambda: self._collect_server_state(system_health))
        self._safe_collect(context, "validation_state", self._collect_validation_state)
        self._safe_collect(context, "execution_graph", self._collect_execution_graph)
        context["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return redact_secrets(context)

    def _safe_collect(self, context: dict[str, Any], key: str, collector: Callable[[], dict[str, Any]]) -> None:
        try:
            context[key] = collector()
        except subprocess.TimeoutExpired as exc:
            context[key] = {"ok": False, "error_type": "timeout", "error": str(exc)}
            context["collector_failures"].append({"collector": key, "error_type": "timeout", "error": str(exc)})
        except Exception as exc:
            context[key] = {"ok": False, "error_type": exc.__class__.__name__, "error": str(exc)}
            context["collector_failures"].append({"collector": key, "error_type": exc.__class__.__name__, "error": str(exc)})

    def _collect_repository(self) -> dict[str, Any]:
        return {
            "repo_root": self._git_value(["rev-parse", "--show-toplevel"]),
            "origin": self._git_value(["remote", "get-url", "origin"]),
            "remotes": self._git_value(["remote", "-v"]),
            "branch": self._git_value(["branch", "--show-current"]),
            "head": self._git_value(["rev-parse", "HEAD"]),
            "status_short": self._git_value(["status", "--short"]),
        }

    def _collect_runtime_components(self, mission_runtime: Any | None, command_center: Any | None) -> dict[str, Any]:
        runtime = mission_runtime or getattr(command_center, "mission_runtime", None)
        dispatcher = getattr(runtime, "runtime_dispatcher", None)
        seat_engine = getattr(runtime, "seat_engine", None)
        model_router = getattr(runtime, "model_router", None)
        execution_engine = getattr(runtime, "execution_engine", None)
        memory_dir = Path(getattr(runtime, "memory_dir", self.root / "flint" / "memory" / "missions"))
        judge_model = None
        try:
            if runtime:
                judge_model = runtime._model_key_for_seat("judge")
        except Exception as exc:
            judge_model = f"unknown: {exc}"
        return {
            "executive_command_center": _component_state(command_center),
            "mission_runtime": _component_state(runtime),
            "runtime_dispatcher": _component_state(dispatcher),
            "seat_assignment_engine": _component_state(seat_engine),
            "model_router": _component_state(model_router),
            "execution_engine": _component_state(execution_engine),
            "judge_model_configured": judge_model,
            "memory_adapter": {
                "status": "configured",
                "type": "Flint/Obsidian file adapter",
                "path": str(memory_dir),
                "exists": memory_dir.exists(),
            },
        }

    def _collect_server_state(self, system_health: dict[str, Any] | None) -> dict[str, Any]:
        port_process = self._port_process_status()
        api_health = self._api_health()
        return {
            "dashboard_port": self.dashboard_port,
            "port_process_status": port_process,
            "api_health": system_health if system_health is not None else api_health,
            "recent_structured_runtime_errors": self._recent_runtime_errors(),
        }

    def _collect_validation_state(self) -> dict[str, Any]:
        return {
            "pytest": {
                "status": "unknown",
                "reason": "Reality Context is read-only and does not rerun tests unless explicitly requested.",
            },
            "registry_validation": {
                "status": "unknown",
                "reason": "Reality Context is read-only and does not rerun registry validation unless explicitly requested.",
            },
        }

    def _collect_execution_graph(self) -> dict[str, Any]:
        return {
            "normal_command_route": [
                "dashboard/server.py route_remote_command or /api/executive/commands",
                "ExecutiveCommandCenter.run_command",
                "ExecutiveCommandCenter.delegate",
                "MissionRuntime.run_mission_from_executive_command_center",
                "MissionRuntime.execute_mission",
                "RuntimeDispatcher.dispatch",
                "model/tool runtime",
                "judge arbitration",
                "Flint/Obsidian mission memory save and recall",
                "verified response",
            ],
            "diagnostic_bypasses": [
                "/api/model/generate is explicit model diagnostic",
                "/api/reality/smoke is explicit runtime smoke diagnostic",
                "/api/system/health is explicit health diagnostic",
                "/api/diagnostics/* is BugReady diagnostic/recovery",
            ],
            "missing_or_partial_runtimes": [
                "interactive browser control is not configured; browser_open uses macOS open when available",
                "connector layer remains partial outside the local filesystem/browser/safe shell/model runtimes",
                "validation state is not persisted as a last-known test record",
            ],
        }

    def _git_value(self, args: list[str]) -> str | dict[str, Any]:
        result = self._run(["git", *args])
        if result.returncode != 0:
            return {"ok": False, "command": " ".join(["git", *args]), "stderr": result.stderr.strip(), "exit_code": result.returncode}
        return redact_secrets(result.stdout.strip())

    def _port_process_status(self) -> dict[str, Any]:
        result = self._run(["lsof", "-nP", f"-iTCP:{self.dashboard_port}", "-sTCP:LISTEN"])
        return {
            "ok": result.returncode == 0,
            "command": "lsof -nP " + shlex.quote(f"-iTCP:{self.dashboard_port}") + " -sTCP:LISTEN",
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "exit_code": result.returncode,
        }

    def _api_health(self) -> dict[str, Any]:
        try:
            with self.urlopen(f"http://127.0.0.1:{self.dashboard_port}/api/system/health", timeout=min(1.0, self.timeout_seconds)) as response:
                raw = response.read(80_000).decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {"raw": raw[:1000]}
            return {"ok": True, "url": f"http://127.0.0.1:{self.dashboard_port}/api/system/health", "response": redact_secrets(parsed)}
        except urllib.error.URLError as exc:
            return {"ok": False, "url": f"http://127.0.0.1:{self.dashboard_port}/api/system/health", "error": str(exc)}
        except Exception as exc:
            return {"ok": False, "url": f"http://127.0.0.1:{self.dashboard_port}/api/system/health", "error": str(exc)}

    def _recent_runtime_errors(self) -> list[str]:
        log_path = self.root / "dashboard" / "logs" / "fusiondesk-debug.log"
        if not log_path.exists():
            return []
        text = log_path.read_text(encoding="utf-8", errors="replace")[-40_000:]
        rows = []
        for line in text.splitlines()[-200:]:
            lowered = line.casefold()
            if "mission.failed" in lowered or "error" in lowered or "traceback" in lowered:
                rows.append(redact_secrets(line)[:1000])
        return rows[-20:]

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return self.command_runner(
            args,
            cwd=str(self.root),
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )


def _component_state(component: Any | None) -> dict[str, Any]:
    if component is None:
        return {"status": "missing", "class": None}
    return {"status": "available", "class": component.__class__.__name__}


def _redact_remote_credentials(value: str) -> str:
    return re.sub(r"(https?://)([^/@\s]+)@", r"\1[REDACTED]@", value)
