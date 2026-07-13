"""Persisted last-known validation state for Reality Context."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_VALIDATION_STATE_PATH = ROOT / "dashboard" / "runtime" / "validation_state.json"
PYTEST_COMMAND = ".venv/bin/python3 -m pytest tests -q"
PYTEST_CANONICAL_ARGS = ("tests", "-q")
REGISTRY_VALIDATION_COMMAND = ".venv/bin/python3 scripts/validate_fusiondesk_registry.py"
SCHEMA_VERSION = 1

SECRET_KEY_PATTERN = re.compile(r"(api[_-]?key|token|secret|password|cookie|authorization|credential)", re.IGNORECASE)
SECRET_VALUE_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|sk-or-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validation_state_path(root: Path | str = ROOT, path: Path | str | None = None) -> Path:
    if path is not None:
        return Path(path)
    return Path(root).resolve() / "dashboard" / "runtime" / "validation_state.json"


def current_commit_sha(root: Path | str = ROOT) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(Path(root).resolve()),
        capture_output=True,
        text=True,
        timeout=2,
        check=False,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def read_validation_state(
    *,
    root: Path | str = ROOT,
    path: Path | str | None = None,
    current_sha: str | None = None,
) -> dict[str, Any]:
    root_path = Path(root).resolve()
    record_path = validation_state_path(root_path, path)
    current_sha = current_sha if current_sha is not None else current_commit_sha(root_path)

    if not record_path.exists():
        return _unknown_record(root_path, record_path, current_sha, "missing", "No persisted validation record found.")

    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return _unknown_record(
            root_path,
            record_path,
            current_sha,
            "malformed",
            f"Persisted validation record is malformed: {exc}",
        )

    if not isinstance(record, dict):
        return _unknown_record(root_path, record_path, current_sha, "malformed", "Persisted validation record is not a JSON object.")

    record_sha = str(record.get("commit_sha") or "")
    stale: bool | None
    currentness_reason = ""
    if not record_sha:
        stale = None
        record_status = "unknown_commit"
        currentness_reason = "Persisted validation record has no commit SHA; validation currentness cannot be proven."
    elif not current_sha:
        stale = None
        record_status = "unknown_current_commit"
        currentness_reason = "Current commit SHA could not be resolved; validation currentness cannot be proven."
    else:
        stale = record_sha != current_sha
        record_status = "stale" if stale else "current"

    result = {
        "schema_version": record.get("schema_version", SCHEMA_VERSION),
        "record_path": str(record_path),
        "record_status": record_status,
        "currentness_reason": currentness_reason,
        "timestamp": record.get("timestamp"),
        "commit_sha": record_sha,
        "current_commit_sha": current_sha,
        "repository_root": record.get("repository_root") or str(root_path),
        "duration_ms": record.get("duration_ms"),
        "pytest": _normalise_result(record.get("pytest"), "pytest", stale),
        "registry_validation": _normalise_result(record.get("registry_validation"), "registry_validation", stale),
    }
    return redact_validation_value(result)


def write_validation_result(
    *,
    kind: str,
    status: str,
    command: str,
    duration_ms: int | float,
    passed_count: int | None = None,
    failed_count: int | None = None,
    exit_code: int | None = None,
    error_summary: str = "",
    root: Path | str = ROOT,
    path: Path | str | None = None,
    commit_sha: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    if kind not in {"pytest", "registry_validation"}:
        raise ValueError(f"Unsupported validation kind: {kind}")
    if status not in {"passed", "failed", "unknown"}:
        raise ValueError(f"Unsupported validation status: {status}")

    root_path = Path(root).resolve()
    record_path = validation_state_path(root_path, path)
    record_path.parent.mkdir(parents=True, exist_ok=True)
    commit_sha = commit_sha if commit_sha is not None else current_commit_sha(root_path)
    timestamp = timestamp or utc_now()

    existing: dict[str, Any] = {}
    if record_path.exists():
        try:
            parsed = json.loads(record_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict) and str(parsed.get("commit_sha") or "") == commit_sha:
                existing = parsed
        except Exception:
            existing = {}

    pytest_result = existing.get("pytest") if isinstance(existing.get("pytest"), dict) else _unknown_result("pytest")
    registry_result = (
        existing.get("registry_validation")
        if isinstance(existing.get("registry_validation"), dict)
        else _unknown_result("registry_validation")
    )
    updated_result = {
        "status": status,
        "command": command,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "exit_code": exit_code,
        "duration_ms": round(float(duration_ms), 2),
        "timestamp": timestamp,
        "error_summary": error_summary or "",
        "scope": "canonical_full_suite" if kind == "pytest" else "registry_validation",
        "stale": False,
    }
    if kind == "pytest":
        pytest_result = updated_result
    else:
        registry_result = updated_result

    duration_total = 0.0
    for item in (pytest_result, registry_result):
        if isinstance(item, dict) and isinstance(item.get("duration_ms"), int | float):
            duration_total += float(item["duration_ms"])

    record = {
        "schema_version": SCHEMA_VERSION,
        "timestamp": timestamp,
        "commit_sha": commit_sha,
        "repository_root": str(root_path),
        "duration_ms": round(duration_total, 2),
        "pytest": pytest_result,
        "registry_validation": registry_result,
    }
    record = redact_validation_value(record)
    _atomic_write_json(record_path, record)
    return read_validation_state(root=root_path, path=record_path, current_sha=commit_sha)


def record_pytest_result_from_session(
    session: Any,
    exitstatus: int,
    *,
    root: Path | str = ROOT,
    path: Path | str | None = None,
) -> bool:
    if not is_canonical_pytest_session(session):
        return False
    started = getattr(session.config, "_fusiondesk_validation_started", None)
    duration_ms = 0.0
    if isinstance(started, int | float):
        duration_ms = (time.perf_counter() - started) * 1000
    terminal = session.config.pluginmanager.get_plugin("terminalreporter")
    stats = getattr(terminal, "stats", {}) if terminal is not None else {}
    passed_count = len(stats.get("passed", []))
    failed_reports = list(stats.get("failed", [])) + list(stats.get("error", []))
    failed_count = len(failed_reports)
    status = "passed" if int(exitstatus) == 0 else "failed"
    write_validation_result(
        kind="pytest",
        status=status,
        command=PYTEST_COMMAND,
        passed_count=passed_count,
        failed_count=failed_count,
        exit_code=int(exitstatus),
        duration_ms=duration_ms,
        error_summary=_pytest_error_summary(failed_reports),
        root=root,
        path=path,
    )
    return True


def is_canonical_pytest_session(session: Any) -> bool:
    invocation_params = getattr(session.config, "invocation_params", None)
    args = tuple(str(arg) for arg in (getattr(invocation_params, "args", ()) or ()))
    return args == PYTEST_CANONICAL_ARGS


def redact_validation_value(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if SECRET_KEY_PATTERN.search(str(key)):
                redacted[key] = "[REDACTED]"
            else:
                redacted[key] = redact_validation_value(item)
        return redacted
    if isinstance(value, list):
        return [redact_validation_value(item) for item in value]
    if isinstance(value, str):
        value = re.sub(r"(https?://)([^/@\s]+)@", r"\1[REDACTED]@", value)
        return SECRET_VALUE_PATTERN.sub("[REDACTED]", value)
    return value


def _unknown_record(root: Path, path: Path, current_sha: str, status: str, reason: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "record_path": str(path),
        "record_status": status,
        "timestamp": None,
        "commit_sha": None,
        "current_commit_sha": current_sha,
        "repository_root": str(root),
        "duration_ms": None,
        "pytest": _unknown_result("pytest", reason),
        "registry_validation": _unknown_result("registry_validation", reason),
    }


def _unknown_result(kind: str, reason: str = "No persisted validation record found.") -> dict[str, Any]:
    command = PYTEST_COMMAND if kind == "pytest" else REGISTRY_VALIDATION_COMMAND
    return {
        "status": "unknown",
        "command": command,
        "passed_count": None,
        "failed_count": None,
        "exit_code": None,
        "duration_ms": None,
        "timestamp": None,
        "error_summary": "",
        "reason": reason,
        "stale": None,
    }


def _normalise_result(value: Any, kind: str, stale: bool | None) -> dict[str, Any]:
    if not isinstance(value, dict):
        return _unknown_result(kind)
    result = _unknown_result(kind)
    result.update(value)
    if result.get("status") != "unknown":
        result.pop("reason", None)
        result["stale"] = stale
    else:
        result["stale"] = None
    return result


def _pytest_error_summary(reports: list[Any]) -> str:
    rows: list[str] = []
    for report in reports[:5]:
        nodeid = getattr(report, "nodeid", "unknown")
        longrepr = getattr(report, "longreprtext", "") or str(getattr(report, "longrepr", ""))
        summary = longrepr.strip().splitlines()[-1] if longrepr.strip() else "pytest reported a failure"
        rows.append(f"{nodeid}: {summary}")
    if len(reports) > 5:
        rows.append(f"... {len(reports) - 5} additional pytest failures omitted")
    return redact_validation_value("\n".join(rows))


def _atomic_write_json(path: Path, record: dict[str, Any]) -> None:
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp_path.replace(path)
