"""Runtime dispatcher for FusionDesk mission steps.

This module owns real side effects for Phase 1 mission execution. It keeps the
surface deliberately small: workspace-scoped files, a strict shell allowlist,
browser open, OpenRouter model calls, judge arbitration, and memory proof.
"""

from __future__ import annotations

import hashlib
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[2]


class RuntimeDispatcher:
    """Dispatch structured workflow steps to approved runtimes."""

    def __init__(
        self,
        *,
        root: Path | str = ROOT,
        model_router: Any | None = None,
        command_runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ):
        self.root = Path(root).resolve()
        self.model_router = model_router
        self.command_runner = command_runner or subprocess.run

    def dispatch(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        result = {**step, "status": "running", "output": None, "error": None, "proof": {}}
        if step.get("approval_required"):
            result["status"] = "waiting_for_approval"
            result["error"] = "Step requires approval before execution."
            result["proof"] = {"approval_required": True}
            return result

        step_type = str(step.get("step_type") or "")
        try:
            if step_type == "file_create":
                result.update(self._file_create(step))
            elif step_type == "file_read":
                result.update(self._file_read(step))
            elif step_type == "file_update":
                result.update(self._file_update(step))
            elif step_type == "directory_list":
                result.update(self._directory_list(step))
            elif step_type == "browser_open":
                result.update(self._browser_open(step))
            elif step_type == "shell_command":
                result.update(self._shell_command(step))
            elif step_type == "model_call":
                result.update(self._model_call(step, mission=mission, seat_plan=seat_plan))
            elif step_type == "judge":
                result.update(self._judge(step, mission=mission, seat_plan=seat_plan))
            elif step_type == "memory_save":
                result.update(self._memory_save(step))
            else:
                raise RuntimeError(f"Unsupported runtime step type: {step_type}")
            result["status"] = "completed"
        except Exception as exc:
            result["status"] = "failed"
            result["error"] = str(exc)
        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return result

    def sha256(self, path: Path | str) -> str:
        resolved = self._resolve_workspace_path(path)
        digest = hashlib.sha256()
        with resolved.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _file_create(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        content = str(inputs.get("content") or "")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        proof = self._file_proof(path)
        return {"output": {"path": str(path), "content": content}, "proof": proof}

    def _file_read(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"File does not exist: {path.relative_to(self.root)}")
        content = path.read_text(encoding="utf-8")
        return {"output": {"path": str(path), "content": content}, "proof": self._file_proof(path)}

    def _file_update(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"File does not exist: {path.relative_to(self.root)}")
        content = str(inputs.get("content") or "")
        before = self.sha256(path)
        path.write_text(content, encoding="utf-8")
        proof = self._file_proof(path)
        proof["previous_sha256"] = before
        return {"output": {"path": str(path), "content": content}, "proof": proof}

    def _directory_list(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path") or ".")
        if not path.exists() or not path.is_dir():
            raise NotADirectoryError(f"Directory does not exist: {path.relative_to(self.root)}")
        entries = sorted(item.name for item in path.iterdir())
        return {
            "output": {"path": str(path), "entries": entries},
            "proof": {"path": str(path), "exists": True, "entry_count": len(entries)},
        }

    def _browser_open(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        url = str(inputs.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("browser_open requires an http or https URL.")
        return self._run_command(["open", url], timeout=int(step.get("timeout") or 10), runtime="browser")

    def _shell_command(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        command = str(inputs.get("command") or "").strip()
        if not command:
            raise ValueError("shell_command requires command input.")
        args = shlex.split(command)
        if not self._shell_allowed(args):
            raise PermissionError(f"Shell command is not allowlisted: {command}")
        return self._run_command(args, timeout=int(step.get("timeout") or 15), runtime="safe_shell")

    def _model_call(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        if not self.model_router:
            raise RuntimeError("model_call failed: OpenRouter model runtime is not configured.")
        inputs = dict(step.get("inputs") or {})
        prompt = str(inputs.get("prompt") or mission.get("user_goal") or "").strip()
        execution = self.model_router.route(
            task=prompt,
            seat_plan=seat_plan,
            memory_context=inputs.get("memory_context") or {"recap": prompt},
        )
        if not execution.get("ok"):
            raise RuntimeError(execution.get("message") or "model_call failed: model runtime returned ok=false.")
        return {
            "output": execution.get("answer") or execution.get("message") or "",
            "proof": {"execution": execution.get("execution", {}), "ok": bool(execution.get("ok"))},
        }

    def _judge(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        if not self.model_router:
            raise RuntimeError("judge failed: OpenRouter model runtime is not configured.")
        inputs = dict(step.get("inputs") or {})
        judge_plan = inputs.get("seat_plan") or seat_plan
        prompt = str(inputs.get("prompt") or f"Judge and finalize this mission: {mission.get('user_goal')}")
        execution = self.model_router.route(
            task=prompt,
            seat_plan=judge_plan,
            memory_context=inputs.get("memory_context") or {"recap": prompt},
        )
        if not execution.get("ok"):
            raise RuntimeError(execution.get("message") or "judge failed: model runtime returned ok=false.")
        return {
            "output": execution.get("answer") or execution.get("message") or "",
            "proof": {"execution": execution.get("execution", {}), "ok": bool(execution.get("ok"))},
        }

    def _memory_save(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = inputs.get("path")
        if not path:
            raise ValueError("memory_save requires path input.")
        resolved = self._resolve_workspace_path(path)
        proof = self._file_proof(resolved) if resolved.exists() else {"path": str(resolved), "exists": False}
        return {"output": {"path": str(resolved)}, "proof": proof}

    def _run_command(self, args: list[str], *, timeout: int, runtime: str) -> dict[str, Any]:
        started = time.perf_counter()
        proc = self.command_runner(
            args,
            cwd=str(self.root),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        proof = {
            "runtime": runtime,
            "command": " ".join(shlex.quote(arg) for arg in args),
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "elapsed_ms": elapsed_ms,
        }
        if proc.returncode != 0:
            raise RuntimeError(f"{runtime} command failed with exit code {proc.returncode}: {proc.stderr.strip()}")
        return {"output": {"stdout": proc.stdout, "stderr": proc.stderr, "exit_code": proc.returncode}, "proof": proof}

    def _resolve_workspace_path(self, value: Any) -> Path:
        if value is None or str(value).strip() == "":
            raise ValueError("A workspace-relative path is required.")
        raw = Path(str(value).strip()).expanduser()
        resolved = raw if raw.is_absolute() else self.root / raw
        resolved = resolved.resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise PermissionError(f"Path escapes FusionDesk workspace: {value}")
        return resolved

    def _file_proof(self, path: Path) -> dict[str, Any]:
        return {
            "path": str(path),
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
            "sha256": self.sha256(path) if path.exists() and path.is_file() else None,
        }

    @staticmethod
    def _shell_allowed(args: list[str]) -> bool:
        if not args:
            return False
        if args[0] in {"pwd", "ls", "cat", "mkdir", "echo"}:
            return True
        if len(args) >= 2 and args[0] == "git" and args[1] in {"status", "log", "diff"}:
            return True
        return False
