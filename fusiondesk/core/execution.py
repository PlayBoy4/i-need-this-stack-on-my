"""Execute FusionDesk plans through connector adapters."""

from __future__ import annotations

import json
import inspect
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .model_health import (
    connector_configured,
    effective_health,
    eligible as model_is_eligible,
    load_health_state,
    record_probe,
)


OPENROUTER_URL = os.environ.get("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")
MODEL_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "registry" / "models.json"


DEFAULT_MODEL_PRIORITY = [
    "openai/gpt-4o-mini",
    "google/gemini-2.5-flash",
    "deepseek/deepseek-v4-flash",
    "openai/gpt-5.6-luna",
    "openai/gpt-5.6-terra",
    "anthropic/claude-sonnet-5",
    "openai/gpt-5.6-sol",
    "anthropic/claude-opus-4.8",
]


def load_model_registry() -> dict[str, Any]:
    try:
        return json.loads(MODEL_REGISTRY_PATH.read_text())
    except Exception:
        return {
            "version": "fallback",
            "policy": "Fallback registry used because fusiondesk/registry/models.json could not be loaded.",
            "fallback_chain": list(DEFAULT_MODEL_PRIORITY),
            "models": [
                {
                    "label": model,
                    "seat": model,
                    "provider_model": model,
                    "status": "active",
                    "connector": "openrouter",
                    "aliases": [model],
                }
                for model in DEFAULT_MODEL_PRIORITY
            ],
        }


def model_registry_entries() -> list[dict[str, Any]]:
    return list(load_model_registry().get("models", []))


def model_registry_for_api() -> dict[str, Any]:
    registry = load_model_registry()
    health = load_health_state()
    return {
        "version": registry.get("version"),
        "policy": registry.get("policy"),
        "fallback_chain": active_fallback_chain(),
        "models": [
            {
                "label": item.get("label"),
                "seat": item.get("seat"),
                "provider_model": item.get("provider_model"),
                "status": item.get("status"),
                "connector": item.get("connector"),
                "profile_id": item.get("profile_id"),
                "configured": connector_configured(item),
                "health_state": effective_health(item, state=health),
                "eligible": model_is_eligible(item, state=health),
                "experimental_only": bool(item.get("experimental_only")),
            }
            for item in registry.get("models", [])
        ],
    }


def _model_lookup() -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for item in model_registry_entries():
        keys = [
            item.get("label"),
            item.get("seat"),
            item.get("provider_model"),
            *(item.get("aliases") or []),
            *(item.get("deprecated_aliases") or []),
        ]
        for key in keys:
            if key:
                lookup[str(key).casefold()] = item
    return lookup


def _is_executable_model(
    item: dict[str, Any],
    *,
    experimental_override: bool = False,
    health_probe: bool = False,
) -> bool:
    if health_probe:
        return (
            item.get("status") not in {"offline", "unsupported"}
            and item.get("connector") == "openrouter"
            and bool(item.get("provider_model"))
            and connector_configured(item)
        )
    return model_is_eligible(item, experimental_override=experimental_override)


def active_fallback_chain(*, experimental_override: bool = False) -> list[str]:
    active = {
        item.get("provider_model")
        for item in model_registry_entries()
        if _is_executable_model(item, experimental_override=experimental_override)
    }
    chain = [
        model
        for model in load_model_registry().get("fallback_chain", DEFAULT_MODEL_PRIORITY)
        if model in active
    ]
    return chain


def resolve_executable_model(
    model: str,
    *,
    experimental_override: bool = False,
    health_probe: bool = False,
) -> str | None:
    item = _model_lookup().get(str(model).casefold())
    if not item:
        return None
    if not _is_executable_model(item, experimental_override=experimental_override, health_probe=health_probe):
        return None
    return str(item["provider_model"])


def model_registry_entry(model: str | None) -> dict[str, Any] | None:
    if not model:
        return None
    item = _model_lookup().get(str(model).casefold())
    return dict(item) if item else None


def validate_model_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate every explicitly assigned model against one health snapshot."""

    experimental_override = bool(plan.get("experimental_model_override"))
    requested: list[dict[str, str]] = []
    for item in plan.get("seat_assignments") or []:
        if not isinstance(item, dict) or not item.get("model"):
            continue
        requested.append(
            {
                "seat": str(item.get("seat") or "unassigned"),
                "model": str(item["model"]),
            }
        )
    if not requested:
        for model in plan.get("preferred_models") or []:
            requested.append({"seat": "preferred", "model": str(model)})

    health = load_health_state()
    assignments: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for assignment in requested:
        entry = model_registry_entry(assignment["model"])
        if entry is None:
            failures.append(
                {
                    "code": "MODEL_NOT_REGISTERED",
                    "seat": assignment["seat"],
                    "model": assignment["model"],
                    "message": (
                        f"Assigned model {assignment['model']} for seat {assignment['seat']} "
                        "is absent from the execution registry."
                    ),
                }
            )
            continue
        state = effective_health(entry, state=health)
        executable = model_is_eligible(
            entry,
            experimental_override=experimental_override,
            state=health,
        )
        resolved = str(entry.get("provider_model") or "")
        result = {
            **assignment,
            "provider_model": resolved or None,
            "health_state": state,
            "configured": connector_configured(entry),
            "eligible": executable,
        }
        assignments.append(result)
        if not executable:
            failures.append(
                {
                    "code": "MODEL_NOT_ELIGIBLE",
                    **result,
                    "message": (
                        f"Assigned model {assignment['model']} for seat {assignment['seat']} "
                        f"is not eligible for execution (health={state})."
                    ),
                }
            )
    if not requested:
        failures.append(
            {
                "code": "MODEL_ASSIGNMENT_MISSING",
                "seat": None,
                "model": None,
                "message": "The execution plan has no assigned or preferred model.",
            }
        )
    return {
        "ok": not failures,
        "experimental_override": experimental_override,
        "assignments": assignments,
        "failures": failures,
    }


def model_max_output_tokens(model: str) -> int:
    item = _model_lookup().get(str(model).casefold()) or {}
    value = item.get("max_output_tokens", 4096)
    try:
        return max(1, min(int(value), 16_384))
    except (TypeError, ValueError):
        return 4096


MODEL_PRIORITY = [
    str(model)
    for model in load_model_registry().get("fallback_chain", DEFAULT_MODEL_PRIORITY)
    if model_registry_entry(str(model))
]
MODEL_STATUS = {
    "available_models": list(MODEL_PRIORITY),
    "active_model": None,
    "failed_models": [],
    "fallback_chain": [],
    "skipped_models": [],
    "last_execution": None,
}
MODEL_METRICS: dict[str, dict[str, Any]] = {}


class ModelInvocationError(RuntimeError):
    def __init__(self, message: str, code: int | str | None = None):
        super().__init__(message)
        self.code = code


def model_status() -> dict[str, Any]:
    return {
        "available_models": list(active_fallback_chain()),
        "active_model": MODEL_STATUS["active_model"],
        "failed_models": list(MODEL_STATUS["failed_models"]),
        "fallback_chain": list(MODEL_STATUS["fallback_chain"]),
        "skipped_models": list(MODEL_STATUS["skipped_models"]),
        "last_execution": MODEL_STATUS["last_execution"],
        "models": model_orchestrator_metrics(),
    }


def reset_model_status() -> None:
    MODEL_STATUS["active_model"] = None
    MODEL_STATUS["failed_models"] = []
    MODEL_STATUS["fallback_chain"] = []
    MODEL_STATUS["skipped_models"] = []
    MODEL_STATUS["last_execution"] = None


def mark_model_attempt(model: str) -> None:
    print(f"[ModelAttempt] {model}", flush=True)
    MODEL_STATUS["fallback_chain"].append(model)


def mark_model_fail(model: str, error: Exception) -> None:
    code = getattr(error, "code", None) or _classify_error_code(str(error))
    print(f"[ModelFail] {code}", flush=True)
    if model not in MODEL_STATUS["failed_models"]:
        MODEL_STATUS["failed_models"].append(model)


def mark_model_fallback(model: str) -> None:
    print(f"[ModelFallback] {model}", flush=True)


def mark_model_success(model: str) -> None:
    print(f"[ModelSuccess] {model}", flush=True)
    MODEL_STATUS["active_model"] = model


def mark_model_skip(model: str) -> None:
    print(f"[ModelSkip] {model}", flush=True)
    if model not in MODEL_STATUS["skipped_models"]:
        MODEL_STATUS["skipped_models"].append(model)


def estimate_tokens(text: str) -> int:
    return max(1, round(len(str(text)) / 4)) if text else 0


def estimate_message_tokens(messages: list[dict[str, str]]) -> int:
    return sum(estimate_tokens(message.get("content", "")) for message in messages)


def record_model_result(
    *,
    model: str,
    ok: bool,
    latency_ms: int,
    input_tokens: int,
    output_tokens: int,
    error: str = "",
) -> None:
    row = MODEL_METRICS.setdefault(
        model,
        {
            "success_count": 0,
            "failure_count": 0,
            "latency_ms": None,
            "token_usage": {"input": 0, "output": 0, "total": 0},
            "last_error": "",
            "last_status": "Not Run",
            "last_seen_at": None,
        },
    )
    if ok:
        row["success_count"] += 1
        row["last_error"] = ""
        row["last_status"] = "Success"
    else:
        row["failure_count"] += 1
        row["last_error"] = error
        row["last_status"] = "Failure"
    row["latency_ms"] = latency_ms
    row["token_usage"] = {
        "input": row["token_usage"].get("input", 0) + input_tokens,
        "output": row["token_usage"].get("output", 0) + output_tokens,
        "total": row["token_usage"].get("total", 0) + input_tokens + output_tokens,
    }
    row["last_seen_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    MODEL_STATUS["last_execution"] = {
        "model": model,
        "ok": ok,
        "latency_ms": latency_ms,
        "token_usage": {"input": input_tokens, "output": output_tokens, "total": input_tokens + output_tokens},
        "error": error,
        "at": row["last_seen_at"],
    }


def model_orchestrator_metrics() -> list[dict[str, Any]]:
    fallback = active_fallback_chain()
    persisted_health = load_health_state()
    rows = []
    seen = set()
    for item in model_registry_entries():
        provider_model = str(item.get("provider_model") or item.get("seat") or item.get("label") or "")
        if not provider_model:
            continue
        seen.add(provider_model)
        metrics = MODEL_METRICS.get(provider_model, {})
        successes = int(metrics.get("success_count") or 0)
        failures = int(metrics.get("failure_count") or 0)
        total = successes + failures
        rows.append(
            {
                "provider": item.get("connector") or "Not Connected",
                "label": item.get("label") or provider_model,
                "seat": item.get("seat"),
                "model_id": provider_model,
                "health": _model_health_label(item, metrics),
                "configured": connector_configured(item),
                "eligible": model_is_eligible(item, state=persisted_health),
                "latency_ms": metrics.get("latency_ms"),
                "cost_estimate": "Not Connected",
                "token_usage": metrics.get("token_usage") or {"input": 0, "output": 0, "total": 0},
                "success_count": successes,
                "failure_count": failures,
                "success_rate": round(successes / total, 3) if total else None,
                "last_error": metrics.get("last_error") or "",
                "fallback_priority": fallback.index(provider_model) + 1 if provider_model in fallback else None,
                "registry_status": item.get("status") or "unknown",
                "connector": item.get("connector") or "Not Connected",
                "last_seen_at": metrics.get("last_seen_at"),
            }
        )
    for provider_model, metrics in MODEL_METRICS.items():
        if provider_model in seen:
            continue
        successes = int(metrics.get("success_count") or 0)
        failures = int(metrics.get("failure_count") or 0)
        total = successes + failures
        rows.append(
            {
                "provider": "runtime",
                "label": provider_model,
                "seat": provider_model,
                "model_id": provider_model,
                "health": metrics.get("last_status") or "Not Run",
                "latency_ms": metrics.get("latency_ms"),
                "cost_estimate": "Not Connected",
                "token_usage": metrics.get("token_usage") or {"input": 0, "output": 0, "total": 0},
                "success_count": successes,
                "failure_count": failures,
                "success_rate": round(successes / total, 3) if total else None,
                "last_error": metrics.get("last_error") or "",
                "fallback_priority": fallback.index(provider_model) + 1 if provider_model in fallback else None,
                "registry_status": "runtime_only",
                "connector": "runtime",
                "last_seen_at": metrics.get("last_seen_at"),
            }
        )
    return rows


def _model_health_label(item: dict[str, Any], metrics: dict[str, Any]) -> str:
    if metrics.get("last_status") == "Success":
        return "Healthy"
    if metrics.get("last_status") == "Failure":
        return "Error"
    return effective_health(item).replace("_", " ").title()


def resolve_openrouter_model(model: str, *, health_probe: bool = False) -> str:
    resolved = resolve_executable_model(model, health_probe=health_probe)
    if not resolved:
        raise ModelInvocationError(f"Model is not active in registry: {model}", code="inactive_model")
    return resolved


def probe_model_health(
    model: str,
    *,
    connector: ModelConnector | None = None,
    timeout_seconds: int = 30,
    state_path: Path | str | None = None,
) -> dict[str, Any]:
    entry = model_registry_entry(model)
    if not entry:
        return {
            "ok": False,
            "requested_model": model,
            "state": "unsupported",
            "failure_reason": "Model is not present in the execution registry.",
        }
    provider_model = str(entry.get("provider_model") or "")
    current = effective_health(entry)
    if current in {"offline", "unsupported", "unconfigured"}:
        return {
            "ok": False,
            "requested_model": model,
            "selected_model": provider_model or None,
            "actual_model": None,
            "provider": entry.get("connector"),
            "state": current,
            "failure_reason": f"Model health probe skipped because state is {current}.",
        }

    adapter = connector or OpenRouterConnector(health_probe=True)
    started = time.perf_counter()
    try:
        answer = adapter.generate(
            model=provider_model,
            messages=[
                {"role": "system", "content": "This is a health probe. Reply with OK only."},
                {"role": "user", "content": "OK"},
            ],
            timeout=timeout_seconds,
            max_output_tokens=4,
        )
        if not str(answer or "").strip():
            raise ModelInvocationError("Model health probe returned an empty response.", code="empty")
        latency_ms = round((time.perf_counter() - started) * 1000)
        record = record_probe(
            entry,
            requested_model=model,
            selected_model=provider_model,
            actual_model=str(getattr(adapter, "last_actual_model", None) or provider_model),
            ok=True,
            latency_ms=latency_ms,
            path=state_path,
        )
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000)
        record = record_probe(
            entry,
            requested_model=model,
            selected_model=provider_model,
            actual_model=None,
            ok=False,
            latency_ms=latency_ms,
            failure_reason=str(exc),
            path=state_path,
        )
    return {"ok": bool(record["ok"]), **record}


def _classify_error_code(message: str) -> str:
    lowered = message.casefold()
    for code in ("404", "429", "401", "500", "502", "503", "504"):
        if code in lowered:
            return code
    if "timed out" in lowered or "timeout" in lowered:
        return "timeout"
    if "unavailable" in lowered or "no endpoints" in lowered:
        return "unavailable"
    return "error"


class ModelConnector(Protocol):
    def generate(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout: int,
        max_output_tokens: int | None = None,
        prevalidated_model: bool = False,
    ) -> str:
        ...

    def stream_generate(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout: int,
        max_output_tokens: int | None = None,
        prevalidated_model: bool = False,
    ):
        ...


@dataclass
class OpenRouterConnector:
    api_key: str | None = None
    url: str = OPENROUTER_URL
    health_probe: bool = False
    last_actual_model: str | None = None
    api_key_environment: str = "OPENROUTER_API_KEY"
    require_api_key: bool = True
    resolve_registered_model: bool = True
    provider_label: str = "OpenRouter"
    include_openrouter_headers: bool = True

    def _resolved_api_key(self) -> str:
        api_key = (self.api_key or os.environ.get(self.api_key_environment) or "").strip()
        if api_key.casefold().startswith("bearer "):
            api_key = api_key.split(" ", 1)[1].strip()
        if self.require_api_key and not api_key:
            raise RuntimeError(f"{self.api_key_environment} is not configured")
        return api_key

    def _headers(self, api_key: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if self.include_openrouter_headers:
            headers.update(
                {
                    "HTTP-Referer": "http://127.0.0.1:4899",
                    "X-Title": "FusionDesk AI",
                }
            )
        return headers

    def _provider_model(self, model: str, *, prevalidated_model: bool) -> str:
        if prevalidated_model or not self.resolve_registered_model:
            return model
        return resolve_openrouter_model(model, health_probe=self.health_probe)

    def generate(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout: int,
        max_output_tokens: int | None = None,
        prevalidated_model: bool = False,
    ) -> str:
        api_key = self._resolved_api_key()
        provider_model = self._provider_model(model, prevalidated_model=prevalidated_model)
        payload = {
            "model": provider_model,
            "messages": messages,
            "max_tokens": min(model_max_output_tokens(provider_model), max(1, int(max_output_tokens))) if max_output_tokens else model_max_output_tokens(provider_model),
            "stream": False,
        }
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(api_key),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                data = json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ModelInvocationError(f"{self.provider_label} HTTP {exc.code}: {detail}", code=exc.code) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ModelInvocationError(f"{self.provider_label} timed out: {exc}", code="timeout") from exc
        except urllib.error.URLError as exc:
            raise ModelInvocationError(f"{self.provider_label} unavailable: {exc}", code="unavailable") from exc

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"{self.provider_label} returned no choices")
        self.last_actual_model = str(data.get("model") or provider_model)
        message = choices[0].get("message", {})
        text = str(message.get("content") or "").strip()
        if not text:
            if self.health_probe:
                return "provider choice received"
            raise ModelInvocationError(f"{self.provider_label} returned an empty response", code="empty")
        return text

    def stream_generate(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout: int,
        max_output_tokens: int | None = None,
        prevalidated_model: bool = False,
    ):
        api_key = self._resolved_api_key()
        provider_model = self._provider_model(model, prevalidated_model=prevalidated_model)
        payload = {
            "model": provider_model,
            "messages": messages,
            "max_tokens": min(model_max_output_tokens(provider_model), max(1, int(max_output_tokens))) if max_output_tokens else model_max_output_tokens(provider_model),
            "stream": True,
        }
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(api_key),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                for raw_line in res:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if chunk.get("model"):
                        self.last_actual_model = str(chunk["model"])
                    delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                    text = delta.get("content")
                    if text:
                        yield text
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ModelInvocationError(f"{self.provider_label} HTTP {exc.code}: {detail}", code=exc.code) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise ModelInvocationError(f"{self.provider_label} timed out: {exc}", code="timeout") from exc
        except urllib.error.URLError as exc:
            raise ModelInvocationError(f"{self.provider_label} unavailable: {exc}", code="unavailable") from exc


@dataclass
class OpenAICompatibleConnector(OpenRouterConnector):
    """Connector for remote or local OpenAI-compatible chat-completions APIs."""

    url: str = ""
    api_key_environment: str = "FUSIONDESK_OPENAI_API_KEY"
    require_api_key: bool = False
    resolve_registered_model: bool = False
    provider_label: str = "OpenAI-compatible provider"
    include_openrouter_headers: bool = False


@dataclass
class ExecutionEngine:
    connectors: dict[str, ModelConnector]
    timeout_seconds: int = 60
    provider_name: str = "openrouter"

    @classmethod
    def load(cls) -> "ExecutionEngine":
        provider = os.environ.get("FUSIONDESK_MODEL_PROVIDER", "openrouter").strip().casefold()
        if provider == "openrouter":
            return cls(connectors={"openrouter": OpenRouterConnector()}, provider_name=provider)
        if provider in {"openai", "openai_compatible", "local_openai"}:
            base_url = os.environ.get("FUSIONDESK_OPENAI_BASE_URL", "").strip().rstrip("/")
            if not base_url:
                raise RuntimeError(
                    "FUSIONDESK_OPENAI_BASE_URL is required when FUSIONDESK_MODEL_PROVIDER "
                    "selects an OpenAI-compatible endpoint."
                )
            url = (
                base_url
                if base_url.endswith("/chat/completions")
                else f"{base_url}/chat/completions"
                if base_url.endswith("/v1")
                else f"{base_url}/v1/chat/completions"
            )
            connector = OpenAICompatibleConnector(
                api_key=os.environ.get("FUSIONDESK_OPENAI_API_KEY")
                or os.environ.get("OPENAI_API_KEY"),
                url=url,
                require_api_key=provider != "local_openai",
            )
            return cls(connectors={"openrouter": connector}, provider_name=provider)
        raise RuntimeError(f"Unsupported FUSIONDESK_MODEL_PROVIDER: {provider}")

    def execute(self, *, task: str, plan: dict[str, Any], memory_context: dict[str, Any] | None = None) -> dict[str, Any]:
        connectors = plan.get("connectors", [])
        if "openrouter" not in connectors:
            return {
                "ok": False,
                "message": "No executable model connector selected.",
                "answer": "",
                "plan": plan,
                "execution": {"attempts": [], "connector": None, "model": None},
            }

        messages = self._messages(task=task, plan=plan, memory_context=memory_context)
        input_tokens = estimate_message_tokens(messages)
        reset_model_status()
        attempts = []
        last_error = ""
        candidates = self._candidate_models(plan)
        for model in candidates:
            attempt = {"connector": self.provider_name, "model": model}
            started = time.perf_counter()
            try:
                mark_model_attempt(model)
                connector = self.connectors["openrouter"]
                kwargs = {"model": model, "messages": messages, "timeout": self.timeout_seconds}
                if "max_output_tokens" in inspect.signature(connector.generate).parameters:
                    kwargs["max_output_tokens"] = self._maximum_output_tokens(plan)
                if "prevalidated_model" in inspect.signature(connector.generate).parameters:
                    kwargs["prevalidated_model"] = True
                answer = connector.generate(**kwargs)
                provider_actual_model = str(getattr(connector, "last_actual_model", None) or model)
                latency_ms = round((time.perf_counter() - started) * 1000)
                output_tokens = estimate_tokens(answer)
                attempt["ok"] = True
                attempt["actual_model"] = provider_actual_model
                attempt["latency_ms"] = latency_ms
                attempt["token_usage"] = {"input": input_tokens, "output": output_tokens, "total": input_tokens + output_tokens}
                attempts.append(attempt)
                record_model_result(
                    model=model,
                    ok=True,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
                mark_model_success(model)
                truth = self._model_truth(
                    plan,
                    candidates,
                    model,
                    attempts,
                    provider_actual_model=provider_actual_model,
                )
                return {
                    "ok": True,
                    "message": answer,
                    "answer": answer,
                    "plan": plan,
                    "execution": {
                        "connector": self.provider_name,
                        "model": provider_actual_model,
                        "attempts": attempts,
                        **truth,
                    },
                }
            except Exception as exc:
                last_error = str(exc)
                latency_ms = round((time.perf_counter() - started) * 1000)
                attempt["ok"] = False
                attempt["error"] = last_error
                attempt["latency_ms"] = latency_ms
                attempt["token_usage"] = {"input": input_tokens, "output": 0, "total": input_tokens}
                attempts.append(attempt)
                record_model_result(
                    model=model,
                    ok=False,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=0,
                    error=last_error,
                )
                mark_model_fail(model, exc)
                next_model = self._next_model(model, plan)
                if next_model:
                    mark_model_fallback(next_model)

        truth = self._model_truth(plan, candidates, None, attempts)
        return {
            "ok": False,
            "message": f"FusionDesk execution failed: {last_error}",
            "answer": "",
            "plan": plan,
            "execution": {
                "connector": self.provider_name,
                "model": None,
                "attempts": attempts,
                **truth,
            },
        }

    def execute_stream(self, *, task: str, plan: dict[str, Any], memory_context: dict[str, Any] | None = None):
        connectors = plan.get("connectors", [])
        if "openrouter" not in connectors:
            yield {
                "type": "error",
                "message": "No executable model connector selected.",
                "execution": {"attempts": [], "connector": None, "model": None},
            }
            return

        messages = self._messages(task=task, plan=plan, memory_context=memory_context)
        input_tokens = estimate_message_tokens(messages)
        reset_model_status()
        attempts = []
        last_error = ""
        candidates = self._candidate_models(plan)
        for model in candidates:
            attempt = {"connector": self.provider_name, "model": model}
            answer_parts = []
            started = time.perf_counter()
            try:
                mark_model_attempt(model)
                yield {"type": "start", "connector": self.provider_name, "model": model}
                connector = self.connectors["openrouter"]
                kwargs = {"model": model, "messages": messages, "timeout": self.timeout_seconds}
                if "max_output_tokens" in inspect.signature(connector.stream_generate).parameters:
                    kwargs["max_output_tokens"] = self._maximum_output_tokens(plan)
                if "prevalidated_model" in inspect.signature(connector.stream_generate).parameters:
                    kwargs["prevalidated_model"] = True
                for text in connector.stream_generate(**kwargs):
                    answer_parts.append(text)
                    yield {"type": "token", "text": text}
                answer = "".join(answer_parts).strip()
                if not answer:
                    raise RuntimeError(f"{self.provider_name} returned an empty response")
                latency_ms = round((time.perf_counter() - started) * 1000)
                provider_actual_model = str(getattr(connector, "last_actual_model", None) or model)
                output_tokens = estimate_tokens(answer)
                attempt["ok"] = True
                attempt["actual_model"] = provider_actual_model
                attempt["latency_ms"] = latency_ms
                attempt["token_usage"] = {"input": input_tokens, "output": output_tokens, "total": input_tokens + output_tokens}
                attempts.append(attempt)
                record_model_result(
                    model=model,
                    ok=True,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
                mark_model_success(model)
                truth = self._model_truth(
                    plan,
                    candidates,
                    model,
                    attempts,
                    provider_actual_model=provider_actual_model,
                )
                yield {
                    "type": "done",
                    "message": answer,
                    "execution": {
                        "connector": self.provider_name,
                        "model": provider_actual_model,
                        "attempts": attempts,
                        **truth,
                    },
                }
                return
            except Exception as exc:
                last_error = str(exc)
                latency_ms = round((time.perf_counter() - started) * 1000)
                attempt["ok"] = False
                attempt["error"] = last_error
                attempt["latency_ms"] = latency_ms
                attempt["token_usage"] = {"input": input_tokens, "output": 0, "total": input_tokens}
                attempts.append(attempt)
                record_model_result(
                    model=model,
                    ok=False,
                    latency_ms=latency_ms,
                    input_tokens=input_tokens,
                    output_tokens=0,
                    error=last_error,
                )
                mark_model_fail(model, exc)
                next_model = self._next_model(model, plan)
                if next_model:
                    mark_model_fallback(next_model)
                yield {"type": "fallback", "model": model, "error": last_error}

        truth = self._model_truth(plan, candidates, None, attempts)
        yield {
            "type": "error",
            "message": f"FusionDesk execution failed: {last_error}",
            "execution": {
                "connector": self.provider_name,
                "model": None,
                "attempts": attempts,
                **truth,
            },
        }

    def _candidate_models(self, plan: dict[str, Any]) -> list[str]:
        experimental_override = bool(plan.get("experimental_model_override"))
        preferred_models = []
        for model in plan.get("preferred_models", []):
            resolved = resolve_executable_model(str(model), experimental_override=experimental_override)
            if resolved:
                preferred_models.append(resolved)
            else:
                mark_model_skip(str(model))

        planned_models = []
        for assignment in plan.get("seat_assignments", []):
            model = assignment.get("model")
            if not model:
                continue
            resolved = resolve_executable_model(str(model), experimental_override=experimental_override)
            if resolved:
                planned_models.append(resolved)
            else:
                mark_model_skip(str(model))

        global_fallback = [] if plan.get("strict_preferred_models") else active_fallback_chain(
            experimental_override=experimental_override
        )
        candidates = []
        for model in preferred_models + planned_models + global_fallback:
            if model not in candidates:
                candidates.append(model)
        return candidates

    def _next_model(self, current_model: str, plan: dict[str, Any]) -> str | None:
        candidates = self._candidate_models(plan)
        try:
            return candidates[candidates.index(current_model) + 1]
        except (ValueError, IndexError):
            return None

    @staticmethod
    def _requested_model(plan: dict[str, Any]) -> str | None:
        explicit = plan.get("requested_model")
        if explicit:
            return str(explicit)
        preferred = plan.get("preferred_models") or []
        if preferred:
            return str(preferred[0])
        for assignment in plan.get("seat_assignments") or []:
            if assignment.get("model"):
                return str(assignment["model"])
        return None

    def _model_truth(
        self,
        plan: dict[str, Any],
        candidates: list[str],
        executed_model: str | None,
        attempts: list[dict[str, Any]],
        *,
        provider_actual_model: str | None = None,
    ) -> dict[str, Any]:
        requested_model = self._requested_model(plan)
        selected_model = candidates[0] if candidates else None
        actual_model = provider_actual_model or executed_model
        fallback_used = bool(executed_model and selected_model and executed_model != selected_model)
        failed_attempts = [attempt for attempt in attempts if attempt.get("ok") is False]
        fallback_reason = ""
        substitution_type = "none"
        substitution_reason = ""

        if fallback_used:
            substitution_type = "fallback"
            fallback_reason = "; ".join(
                f"{attempt.get('model') or 'unknown'}: {attempt.get('error') or 'attempt failed'}"
                for attempt in failed_attempts
            ) or "The selected model did not complete successfully."
            substitution_reason = fallback_reason
        elif executed_model and actual_model and executed_model != actual_model:
            substitution_type = "provider_normalization"
            substitution_reason = (
                f"Provider normalized selected model {executed_model} to actual model {actual_model}."
            )
        elif requested_model and selected_model and requested_model != selected_model:
            override_type = str(plan.get("selection_override_type") or "").strip()
            override_reason = str(plan.get("selection_override_reason") or "").strip()
            resolved = resolve_executable_model(
                requested_model,
                experimental_override=bool(plan.get("experimental_model_override")),
            )
            if override_type:
                substitution_type = override_type
                substitution_reason = override_reason or (
                    f"Selection policy replaced {requested_model} with {selected_model}."
                )
            elif resolved == selected_model:
                entry = model_registry_entry(requested_model) or {}
                deprecated_aliases = {str(value).casefold() for value in entry.get("deprecated_aliases") or []}
                if requested_model.casefold() in deprecated_aliases:
                    substitution_type = "manual_override"
                    substitution_reason = (
                        f"Deprecated compatibility alias {requested_model} maps explicitly to {selected_model}; "
                        "new plans must use the canonical profile name."
                    )
                elif str(entry.get("seat") or "").casefold() == requested_model.casefold():
                    substitution_type = "provider_normalization"
                    substitution_reason = (
                        f"Internal seat {requested_model} normalized to provider model {selected_model}."
                    )
                else:
                    substitution_type = "alias_resolution"
                    substitution_reason = (
                        f"Registry alias {requested_model} resolved to provider model {selected_model}."
                    )
            elif resolve_executable_model(
                requested_model,
                experimental_override=bool(plan.get("experimental_model_override")),
            ) is None:
                substitution_type = "unavailable_model"
                substitution_reason = (
                    f"Requested model {requested_model} is not executable; selected eligible model {selected_model}."
                )
            else:
                substitution_type = "manual_override"
                substitution_reason = (
                    f"Execution plan selected {selected_model} instead of requested model {requested_model}."
                )

        entry = model_registry_entry(executed_model or selected_model)
        model_provider = None
        if actual_model and "/" in actual_model:
            model_provider = actual_model.split("/", 1)[0]
        return {
            "requested_model": requested_model,
            "selected_model": selected_model,
            "actual_model": actual_model,
            "provider": self.provider_name,
            "model_provider": model_provider,
            "health_state": effective_health(entry or {}) if entry else "unsupported",
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "substitution_type": substitution_type,
            "substitution_reason": substitution_reason,
        }

    @staticmethod
    def _maximum_output_tokens(plan: dict[str, Any]) -> int | None:
        value = plan.get("maximum_output_tokens")
        if value is None:
            return None
        return max(1, min(int(value), 4096))

    def _messages(
        self,
        *,
        task: str,
        plan: dict[str, Any],
        memory_context: dict[str, Any] | None = None,
    ) -> list[dict[str, str]]:
        seats = ", ".join(
            f"{item.get('seat')}={item.get('model')}" for item in plan.get("seat_assignments", [])
        )
        system = (
            "You are FusionDesk AI. Execute the selected skill and answer the user directly. "
            "Do not print the seat assignment JSON unless the user asks for the plan. "
            "Be concise, useful, and explicit about assumptions. "
            "Use the session memory recap when answering identity, birthday, preference, or 'I already gave it' questions. "
            "Never claim live internet, market data, filesystem, browser, GitHub, RunPod, or other tool access unless Tool State says that connector is active. "
            "If a connector is registered but inactive, say it is registered but not available for this response."
        )
        context = (
            f"Selected skill: {plan.get('selected_skill')}\n"
            f"Mode: {plan.get('mode')}\n"
            f"Connectors: {', '.join(plan.get('connectors', []))}\n"
            f"Seats: {seats}\n"
            f"Confidence: {plan.get('confidence')}\n"
            f"Warnings: {', '.join(plan.get('warnings', []))}"
        )
        memory = memory_context or {}
        context_parts = [context]
        if memory.get("recap"):
            context_parts.append(f"Session memory recap:\n{memory['recap']}")
        if memory.get("facts"):
            facts = "\n".join(f"- {key}: {value}" for key, value in memory["facts"].items())
            context_parts.append(f"Known user facts from this session:\n{facts}")
        if memory.get("tool_state"):
            tool_lines = "\n".join(f"- {key}: {value}" for key, value in memory["tool_state"].items())
            context_parts.append(f"Tool State:\n{tool_lines}")
        context_text = "\n\n".join(context_parts)
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": f"{context_text}\n\nUser task:\n{task}"},
        ]
