"""Persistent model qualification state and registry reconciliation."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HEALTH_PATH = ROOT / "dashboard" / "runtime" / "model_health.json"
HEALTH_STATES = {
    "configured",
    "unconfigured",
    "untested",
    "healthy",
    "degraded",
    "unreachable",
    "offline",
    "unsupported",
}
PRODUCTION_ELIGIBLE_STATES = {"healthy"}
EXPERIMENTAL_ELIGIBLE_STATES = {"healthy", "untested"}
_SECRET_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?i)\bsk-(?:or-)?[A-Za-z0-9_-]{8,}\b"),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def health_path(path: Path | str | None = None) -> Path:
    configured = os.environ.get("FUSIONDESK_MODEL_HEALTH_PATH")
    return Path(path or configured or DEFAULT_HEALTH_PATH)


def load_health_state(path: Path | str | None = None) -> dict[str, Any]:
    target = health_path(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        data = {}
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    return {"version": 1, "updated_at": data.get("updated_at"), "models": models}


def save_health_state(data: Mapping[str, Any], path: Path | str | None = None) -> Path:
    target = health_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "updated_at": utc_now(),
        "models": dict(data.get("models") or {}),
    }
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(target)
    return target


def connector_configured(entry: Mapping[str, Any], environ: Mapping[str, str] | None = None) -> bool:
    env = environ or os.environ
    connector = str(entry.get("connector") or "")
    if connector == "openrouter":
        return bool(str(env.get("OPENROUTER_API_KEY") or "").strip())
    if connector == "local_mlx":
        return bool(str(env.get("FUSIONDESK_LOCAL_MODEL_URL") or "").strip())
    return False


def effective_health(
    entry: Mapping[str, Any],
    *,
    state: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    registry_state = str(entry.get("status") or "untested").casefold()
    if registry_state in {"offline", "unsupported"}:
        return registry_state
    if not connector_configured(entry, environ):
        return "unconfigured"
    records = (state or load_health_state()).get("models") or {}
    record = records.get(str(entry.get("provider_model") or ""))
    if isinstance(record, Mapping) and record.get("state") in HEALTH_STATES:
        return str(record["state"])
    return "untested"


def eligible(
    entry: Mapping[str, Any],
    *,
    experimental_override: bool = False,
    state: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> bool:
    current = effective_health(entry, state=state, environ=environ)
    if bool(entry.get("experimental_only")) and not experimental_override:
        return False
    allowed = EXPERIMENTAL_ELIGIBLE_STATES if experimental_override else PRODUCTION_ELIGIBLE_STATES
    return current in allowed and str(entry.get("connector") or "") == "openrouter" and bool(entry.get("provider_model"))


def record_probe(
    entry: Mapping[str, Any],
    *,
    requested_model: str,
    selected_model: str,
    actual_model: str | None,
    ok: bool,
    latency_ms: int,
    failure_reason: str = "",
    path: Path | str | None = None,
) -> dict[str, Any]:
    data = load_health_state(path)
    provider_model = str(entry.get("provider_model") or selected_model)
    previous = (data.get("models") or {}).get(provider_model) or {}
    if ok:
        state = "healthy"
    elif previous.get("state") == "healthy":
        state = "degraded"
    else:
        state = "unreachable"
    record = {
        "state": state,
        "configured": connector_configured(entry),
        "requested_model": requested_model,
        "normalized_model": provider_model,
        "selected_model": selected_model,
        "actual_model": actual_model,
        "provider": entry.get("connector"),
        "latency_ms": int(latency_ms),
        "ok": bool(ok),
        "failure_reason": sanitize_error(failure_reason),
        "probed_at": utc_now(),
    }
    data.setdefault("models", {})[provider_model] = record
    save_health_state(data, path)
    return record


def sanitize_error(message: str) -> str:
    cleaned = str(message or "")
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub(lambda match: f"{match.group(1)}[REDACTED]" if match.lastindex else "[REDACTED]", cleaned)
    for name in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        value = str(os.environ.get(name) or "").strip()
        if value:
            cleaned = cleaned.replace(value, "[REDACTED]")
    return cleaned[:2_000]


def reconcile_registries(
    profiles: list[Mapping[str, Any]],
    execution_entries: list[Mapping[str, Any]],
) -> dict[str, Any]:
    profile_ids = {str(item.get("id")) for item in profiles if item.get("id")}
    execution_profile_ids = {
        str(item.get("profile_id"))
        for item in execution_entries
        if item.get("profile_id")
    }
    duplicate_provider_models: list[str] = []
    seen: set[str] = set()
    for item in execution_entries:
        provider_model = str(item.get("provider_model") or "")
        if provider_model in seen and provider_model not in duplicate_provider_models:
            duplicate_provider_models.append(provider_model)
        seen.add(provider_model)
    return {
        "execution_without_profile": sorted(execution_profile_ids - profile_ids),
        "profiles_without_execution": sorted(profile_ids - execution_profile_ids),
        "duplicate_provider_models": sorted(duplicate_provider_models),
        "valid": not (execution_profile_ids - profile_ids) and not duplicate_provider_models,
    }
