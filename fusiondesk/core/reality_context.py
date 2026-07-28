"""Read-only Reality Context collection for FusionDesk engineering audits."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent

import json
import os
import re
import shlex
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .capability_proofs import CapabilityProofProjection, capability_key
from .validation_state import read_validation_state


ROOT = Path(__file__).resolve().parents[2]
CONNECTOR_REGISTRY_PATH = ROOT / "fusiondesk" / "connectors" / "registry.json"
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


def capability_access_report(
    *,
    root: Path | str = ROOT,
    runtime_dispatcher: Any | None = None,
    environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Classify registered capabilities from adapter, config, and verification evidence."""

    root_path = Path(root).resolve()
    env = environment if environment is not None else os.environ
    try:
        registry = json.loads((root_path / "fusiondesk" / "connectors" / "registry.json").read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "generated_at": utc_now(),
            "registry_path": str(root_path / "fusiondesk" / "connectors" / "registry.json"),
            "capabilities": [],
            "summary": {"UNKNOWN": 1},
            "error": str(exc),
        }

    wiring = dict(getattr(runtime_dispatcher, "CAPABILITY_RUNTIMES", {}) or {})
    internet_runtime = getattr(runtime_dispatcher, "internet_intelligence", None)
    internet_status = internet_runtime.provider_status() if internet_runtime else {"search_state": "NOT_CONNECTED", "explicit_url_retrieval": "NOT_CONNECTED"}
    browser_runtime = getattr(runtime_dispatcher, "browser_runtime", None)
    browser_status = browser_runtime.status() if browser_runtime else {"state": "MISSING_RUNTIME", "verified_actions": []}
    coding_runtime = getattr(runtime_dispatcher, "coding_runtime", None)
    coding_status = coding_runtime.status() if coding_runtime else {"state": "MISSING_RUNTIME", "verified_operations": []}
    model_runtime = _model_runtime_evidence()
    proof_projection = CapabilityProofProjection(root=root_path).load()
    durable_proofs = proof_projection.get("proofs") or {}
    now = utc_now()
    rows: list[dict[str, Any]] = []
    for connector in registry.get("connectors", []):
        connector_id = str(connector.get("id") or "")
        required = [str(item) for item in connector.get("required_config") or []]
        missing = [name for name in required if not env.get(name)]
        configured = not missing
        for capability_id in connector.get("capabilities") or []:
            capability_id = str(capability_id)
            provider_state: str | None = None
            runtime = wiring.get(capability_id)
            wired = bool(runtime)
            if capability_id == "research.search":
                reachable, verified_at, failure = _internal_capability_reachability(
                    capability_id,
                    root_path,
                    model_runtime,
                    internet_status,
                    now,
                )
                provider_state = str(internet_status.get("search_state") or "MISSING_CONFIGURATION")
                if missing:
                    state = "MISSING_CONFIGURATION"
                elif provider_state == "LIVE":
                    state = "LIVE_AND_REACHABLE"
                elif provider_state in {"MISSING_CREDENTIAL", "MISSING_CONFIGURATION"} and not (internet_status.get("providers") or []):
                    state = "MISSING_CONFIGURATION"
                elif provider_state in {
                    "RATE_LIMITED",
                    "AUTH_FAILED",
                    "PROVIDER_ERROR",
                    "EGRESS_BLOCKED",
                    "DISABLED",
                }:
                    state = "DEGRADED"
                else:
                    state = "IMPLEMENTED_AWAITING_PROOF"
            else:
                reachable, verified_at, failure = _capability_reachability(
                    connector_id=connector_id,
                    capability_id=capability_id,
                    wired=wired,
                    configured=configured,
                    root=root_path,
                    model_runtime=model_runtime,
                    browser_status=browser_status,
                    coding_status=coding_status,
                    now=now,
                )
                state = _capability_state(
                    connector_id=connector_id,
                    wired=wired,
                    configured=configured,
                    reachable=reachable,
                    failure=failure,
                )
            key = capability_key(connector_id, capability_id)
            durable_proof = durable_proofs.get(key)
            state, reachable, verified_at, failure = _apply_durable_proof(
                state=state,
                reachable=reachable,
                verified_at=verified_at,
                failure=failure,
                durable_proof=durable_proof,
                runtime_present=bool(runtime),
                local_runtime_healthy=_local_runtime_healthy(connector_id, browser_status, coding_status),
            )
            next_action = _capability_next_action(
                connector_id=connector_id,
                capability_id=capability_id,
                state=state,
                missing=missing,
                runtime=runtime,
            )
            rows.append(
                {
                    "capability_id": capability_id,
                    "capability_key": key,
                    "connector_id": connector_id,
                    "registered": True,
                    "wired": wired,
                    "configured": configured,
                    "reachable": reachable,
                    "approval_required": _capability_requires_approval(capability_id),
                    "runtime": runtime,
                    "state": state,
                    "last_verified_at": verified_at,
                    "failure_reason": failure,
                    "provider_state": provider_state,
                    "durable_proof": durable_proof,
                    "missing_environment_variables": missing,
                    "setup_location": str(root_path / ".env") if required else None,
                    "next_setup_action": next_action,
                    "restart_required": bool(missing) and wired,
                }
            )

    registered_ids = {row["capability_id"] for row in rows}
    for capability_id in (
        "memory.save",
        "memory.recall",
        "memory.retrieve",
        "research.search",
        "research.fetch_url",
        "research.extract",
        "research.synthesize",
        "repository.inspect",
        "local_api.get",
        "judge.verify",
    ):
        if capability_id in registered_ids:
            continue
        runtime = wiring.get(capability_id)
        reachable, verified_at, failure = _internal_capability_reachability(
            capability_id,
            root_path,
            model_runtime,
            internet_status,
            now,
        )
        provider_state = str(internet_status.get("search_state") or "MISSING_CONFIGURATION")
        missing = (
            ["OPENROUTER_API_KEY"]
            if capability_id in {"judge.verify", "research.search"} and not env.get("OPENROUTER_API_KEY")
            else []
        )
        configured = not missing and not (
            capability_id == "research.search" and provider_state == "DISABLED"
        )
        if missing:
            state = "MISSING_CONFIGURATION"
        elif capability_id == "research.search" and provider_state in {
            "RATE_LIMITED",
            "AUTH_FAILED",
            "PROVIDER_ERROR",
            "EGRESS_BLOCKED",
            "DISABLED",
        }:
            state = "DEGRADED"
        elif capability_id == "local_api.get" and not reachable:
            state = "IMPLEMENTED_AWAITING_PROOF"
        else:
            state = "LIVE_AND_REACHABLE" if runtime and reachable else "IMPLEMENTED_AWAITING_PROOF" if runtime else "REGISTERED_BUT_NOT_WIRED"
        key = capability_key("fusiondesk_runtime", capability_id)
        durable_proof = durable_proofs.get(key)
        state, reachable, verified_at, failure = _apply_durable_proof(
            state=state,
            reachable=reachable,
            verified_at=verified_at,
            failure=failure,
            durable_proof=durable_proof,
            runtime_present=bool(runtime),
            local_runtime_healthy=True,
        )
        rows.append(
            {
                "capability_id": capability_id,
                "capability_key": key,
                "connector_id": "fusiondesk_runtime",
                "registered": True,
                "wired": bool(runtime),
                "configured": configured,
                "reachable": reachable,
                "approval_required": _capability_requires_approval(capability_id),
                "runtime": runtime,
                "state": state,
                "last_verified_at": verified_at,
                "failure_reason": failure,
                "provider_state": provider_state if capability_id == "research.search" else None,
                "durable_proof": durable_proof,
                "missing_environment_variables": missing,
                "setup_location": str(root_path / ".env") if missing else None,
                "next_setup_action": (
                    "Provide an approved loopback URL in the mission command."
                    if capability_id == "local_api.get"
                    else "Add OPENROUTER_API_KEY to .env, restart the dashboard, and run a live search proof."
                    if capability_id == "research.search" and not reachable
                    else "Add OPENROUTER_API_KEY to .env, then restart the dashboard."
                    if missing
                    else None
                ),
                "restart_required": bool(missing),
            }
        )

    summary: dict[str, int] = {}
    for row in rows:
        summary[row["state"]] = summary.get(row["state"], 0) + 1
    return {
        "generated_at": now,
        "registry_path": str(root_path / "fusiondesk" / "connectors" / "registry.json"),
        "capabilities": rows,
        "summary": summary,
        "proof_events": proof_projection.get("events") or [],
        "durable_proof_count": len(durable_proofs),
    }


def _local_runtime_healthy(connector_id: str, browser_status: dict[str, Any], coding_status: dict[str, Any]) -> bool:
    if connector_id == "browser_automation":
        return browser_status.get("state") == "LIVE"
    if connector_id == "coding_runtime":
        return coding_status.get("state") != "MISSING_RUNTIME"
    return True


def _apply_durable_proof(
    *,
    state: str,
    reachable: bool,
    verified_at: str | None,
    failure: str | None,
    durable_proof: dict[str, Any] | None,
    runtime_present: bool,
    local_runtime_healthy: bool,
) -> tuple[str, bool, str | None, str | None]:
    terminal = {"LIVE_AND_REACHABLE", "PLACEHOLDER", "REGISTERED_BUT_NOT_WIRED", "MISSING_CONFIGURATION", "DEGRADED"}
    if reachable or state in terminal:
        return state, reachable, verified_at, failure
    if durable_proof:
        if durable_proof.get("provider_process_dependency"):
            return "STALE_PROOF", False, durable_proof.get("verified_at"), "Durable provider proof requires current-process health."
        if runtime_present and local_runtime_healthy and durable_proof.get("current_reachability_classification") == "LIVE_AND_REACHABLE":
            return "LIVE_AND_REACHABLE", True, durable_proof.get("verified_at"), None
        return "STALE_PROOF", False, durable_proof.get("verified_at"), "Durable proof is stale or the local runtime health check failed."
    if state in {"RATE_LIMITED", "AUTH_FAILED", "PROVIDER_ERROR", "EGRESS_BLOCKED", "DISABLED", "DEGRADED"}:
        return "DEGRADED", False, verified_at, failure
    if runtime_present:
        return "IMPLEMENTED_AWAITING_PROOF", False, verified_at, failure
    return state, reachable, verified_at, failure


def _model_runtime_evidence() -> dict[str, Any]:
    try:
        from .execution import model_status

        return model_status()
    except Exception as exc:
        return {"last_execution": None, "error": str(exc)}


def _capability_reachability(
    *,
    connector_id: str,
    capability_id: str,
    wired: bool,
    configured: bool,
    root: Path,
    model_runtime: dict[str, Any],
    browser_status: dict[str, Any],
    coding_status: dict[str, Any],
    now: str,
) -> tuple[bool, str | None, str | None]:
    if not wired:
        return False, None, "No RuntimeDispatcher adapter is wired for this registered capability."
    if not configured:
        return False, None, "Required environment configuration is missing."
    if connector_id == "local_filesystem":
        if not root.exists():
            return False, None, "FusionDesk workspace does not exist."
        if capability_id in {"file.write", "file.patch"} and not os.access(root, os.W_OK):
            return False, now, "FusionDesk workspace is not writable."
        return True, now, None
    if connector_id == "browser_automation":
        if capability_id == "browser.open":
            available = bool(shutil.which("open"))
            return available, now, None if available else "macOS open command is unavailable."
        action_for_capability = {
            "browser.session.create": "SESSION_CREATE",
            "browser.navigate": "NAVIGATE",
            "browser.inspect": "INSPECT",
            "browser.extract_text": "EXTRACT_TEXT",
            "browser.click": "CLICK",
            "browser.type": "TYPE",
            "browser.scroll": "SCROLL",
            "browser.screenshot": "SCREENSHOT",
            "browser.session.close": "SESSION_CLOSE",
        }.get(capability_id)
        if browser_status.get("state") != "LIVE":
            return False, None, "Chrome/Chromium CDP runtime is unavailable."
        if action_for_capability in set(browser_status.get("verified_actions") or []):
            return True, browser_status.get("last_verified_at") or now, None
        return False, None, "Browser runtime is installed but this action has no successful live proof in the current process."
    if connector_id == "coding_runtime":
        if coding_status.get("state") == "MISSING_RUNTIME":
            return False, None, "Bounded coding runtime is unavailable."
        if capability_id in set(coding_status.get("verified_operations") or []):
            return True, coding_status.get("last_verified_at") or now, None
        return False, None, "Bounded coding operation is wired but has no successful live proof in the current process."
    if connector_id == "openrouter":
        last = model_runtime.get("last_execution") or {}
        if last.get("ok") is True:
            return True, last.get("at"), None
        if last:
            return False, last.get("at"), str(last.get("error") or "Last model invocation failed.")
        return False, None, "Configured, but no successful live model invocation is recorded in this server process."
    return False, None, "Runtime adapter exists but has not been verified for this connector."


def _internal_capability_reachability(
    capability_id: str,
    root: Path,
    model_runtime: dict[str, Any],
    internet_status: dict[str, Any],
    now: str,
) -> tuple[bool, str | None, str | None]:
    if capability_id in {"memory.save", "memory.recall", "memory.retrieve"}:
        return root.exists() and os.access(root, os.W_OK), now, None
    if capability_id == "repository.inspect":
        available = bool(shutil.which("git")) and (root / ".git").exists()
        return available, now, None if available else "Git or the repository metadata is unavailable."
    if capability_id == "local_api.get":
        return False, None, "Reachability depends on the loopback URL supplied by the mission."
    if capability_id == "research.search":
        provider_state = str(internet_status.get("search_state") or "MISSING_CONFIGURATION")
        provider_rows = internet_status.get("providers") or []
        verified_at = next(
            (row.get("last_verified_at") for row in provider_rows if row.get("last_verified_at")),
            None,
        )
        if provider_state == "LIVE":
            return True, verified_at or now, None
        failure = {
            "MISSING_CREDENTIAL": "OPENROUTER_API_KEY is not configured.",
            "MISSING_CONFIGURATION": "OpenRouter web search is configured but has no successful live proof.",
            "RATE_LIMITED": "OpenRouter web search is rate limited.",
            "AUTH_FAILED": "OpenRouter rejected the configured credential.",
            "PROVIDER_ERROR": "OpenRouter web search returned a provider error.",
            "EGRESS_BLOCKED": "Runtime egress to OpenRouter web search is blocked.",
            "DISABLED": "Public web search is disabled.",
        }.get(provider_state, f"Public-search provider state is {provider_state}.")
        return False, verified_at, failure
    if capability_id == "research.fetch_url":
        live = internet_status.get("explicit_url_retrieval") == "LIVE"
        return live, now if live else None, None if live else "Explicit public HTTPS retrieval is unavailable."
    if capability_id in {"research.extract", "research.synthesize"}:
        return True, now, None
    if capability_id == "judge.verify":
        last = model_runtime.get("last_execution") or {}
        return bool(last.get("ok")), last.get("at"), None if last.get("ok") else "No successful live Judge/model call is recorded."
    return False, None, "No verification rule is defined."


def _capability_state(*, connector_id: str, wired: bool, configured: bool, reachable: bool, failure: str | None) -> str:
    if connector_id.startswith("social_"):
        return "PLACEHOLDER"
    if not wired:
        return "REGISTERED_BUT_NOT_WIRED"
    if not configured:
        return "MISSING_CONFIGURATION"
    if reachable:
        return "LIVE_AND_REACHABLE"
    if failure and "configuration" in failure.casefold():
        return "MISSING_CONFIGURATION"
    return "IMPLEMENTED_AWAITING_PROOF"


def _capability_next_action(
    *, connector_id: str,
    capability_id: str,
    state: str,
    missing: list[str],
    runtime: str | None,
) -> str | None:
    if missing and runtime:
        return f"Add {', '.join(missing)} to .env, then restart the dashboard."
    if state == "PLACEHOLDER":
        return "Implement and verify a platform API adapter before enabling this capability."
    if not runtime:
        return f"Implement a connector adapter for {connector_id}:{capability_id}; credentials alone will not enable it."
    if state in {"IMPLEMENTED_AWAITING_PROOF", "STALE_PROOF"} and connector_id == "openrouter":
        return "Run a live model mission to verify OpenRouter reachability."
    if state in {"IMPLEMENTED_AWAITING_PROOF", "STALE_PROOF"} and connector_id == "openrouter_web_search":
        return "Run a live research.search mission to verify provider citations and safe source retrieval."
    if state in {"IMPLEMENTED_AWAITING_PROOF", "STALE_PROOF"} and connector_id == "coding_runtime":
        return "Run the isolated local coding proof through Command Center before marking this operation live."
    return None


def _capability_requires_approval(capability_id: str) -> bool:
    return capability_id in {
        "file.write",
        "file.patch",
        "process.run",
        "gpu.job_start",
        "gpu.job_stop",
        "artifact.download",
        "social.publish",
        "social.schedule",
        "video.metadata_update",
        "memory.save",
    }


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
            "capability_access": {},
            "collector_failures": [],
        }
        self._safe_collect(context, "repository", lambda: self._collect_repository())
        self._safe_collect(context, "runtime_components", lambda: self._collect_runtime_components(mission_runtime, command_center))
        self._safe_collect(context, "server_state", lambda: self._collect_server_state(system_health))
        self._safe_collect(context, "validation_state", self._collect_validation_state)
        self._safe_collect(context, "execution_graph", self._collect_execution_graph)
        self._safe_collect(
            context,
            "capability_access",
            lambda: self.collect_capability_access(mission_runtime=mission_runtime, command_center=command_center),
        )
        context["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return redact_secrets(context)

    def collect_capability_access(self, *, mission_runtime: Any | None = None, command_center: Any | None = None) -> dict[str, Any]:
        runtime = mission_runtime or getattr(command_center, "mission_runtime", None)
        return capability_access_report(
            root=self.root,
            runtime_dispatcher=getattr(runtime, "runtime_dispatcher", None),
        )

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
        status_short = self._git_value(["status", "--short"])
        status_entries = _parse_git_status_short(status_short if isinstance(status_short, str) else "")
        exclusion_classification = self._classify_repository_changes(status_entries)
        return {
            "repo_root": self._git_value(["rev-parse", "--show-toplevel"]),
            "origin": self._git_value(["remote", "get-url", "origin"]),
            "remotes": self._git_value(["remote", "-v"]),
            "branch": self._git_value(["branch", "--show-current"]),
            "head": self._git_value(["rev-parse", "HEAD"]),
            "status_short": status_short,
            "status_entries": status_entries,
            **exclusion_classification,
        }

    def _classify_repository_changes(self, status_entries: list[dict[str, Any]]) -> dict[str, Any]:
        config = self._load_approved_exclusions()
        approved: list[dict[str, Any]] = []
        exclusion_errors: list[dict[str, Any]] = list(config["errors"])
        valid_exclusions = config["valid_exclusions"]
        approved_paths = set()

        for entry in status_entries:
            matched = None
            for exclusion in valid_exclusions:
                if _path_matches_exclusion(entry["path"], exclusion["path"]):
                    matched = exclusion
                    break
            if matched is None:
                continue
            approved_paths.add(entry["path"])
            approved.append(
                {
                    **entry,
                    "classification": "approved_exclusion",
                    "exclusion_reason": matched["reason"],
                    "exclusion_source": matched["source"],
                    "evidence": {
                        "path_exists": True,
                        "repository_relative_path": True,
                        "git_status_matches_path": True,
                    },
                }
            )

        unapproved = [{**entry, "classification": "unapproved_change"} for entry in status_entries if entry["path"] not in approved_paths]
        return {
            "approved_exclusions": approved,
            "relevant_changes": unapproved,
            "unapproved_changes": unapproved,
            "exclusion_errors": exclusion_errors,
            "exclusion_source": str(self.root / "fusiondesk" / "registry" / "approved_exclusions.json"),
            "exclusion_reason": "Approved exclusions are visible in diagnostics but do not count as FusionDesk blockers.",
        }

    def _load_approved_exclusions(self) -> dict[str, Any]:
        source = self.root / "fusiondesk" / "registry" / "approved_exclusions.json"
        if not source.exists():
            return {"valid_exclusions": [], "errors": [{"source": str(source), "error_type": "missing", "error": "No approved exclusions file found."}]}
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            return {"valid_exclusions": [], "errors": [{"source": str(source), "error_type": "malformed", "error": str(exc)}]}
        if not isinstance(data, dict) or not isinstance(data.get("approved_exclusions"), list):
            return {
                "valid_exclusions": [],
                "errors": [{"source": str(source), "error_type": "malformed", "error": "approved_exclusions must be a list."}],
            }
        valid = []
        errors = []
        for index, item in enumerate(data["approved_exclusions"]):
            if not isinstance(item, dict):
                errors.append({"source": str(source), "index": index, "error_type": "malformed", "error": "Exclusion entry must be an object."})
                continue
            raw_path = str(item.get("path") or "")
            reason = str(item.get("reason") or "")
            validation = _validate_repo_relative_path(self.root, raw_path)
            if not validation["ok"]:
                errors.append({"source": str(source), "index": index, "path": raw_path, **validation})
                continue
            if not reason:
                errors.append({"source": str(source), "index": index, "path": raw_path, "error_type": "malformed", "error": "Exclusion reason is required."})
                continue
            valid.append({"path": raw_path, "reason": reason, "source": str(source)})
        return {"valid_exclusions": valid, "errors": errors}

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
        return read_validation_state(root=self.root)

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
            ],
            "validation_state_source": "dashboard/runtime/validation_state.json when present; stale records are labeled by commit SHA",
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
            if ExecutiveEvent.MISSION_FAILED in lowered or "error" in lowered or "traceback" in lowered:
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


def _parse_git_status_short(status_short: str) -> list[dict[str, Any]]:
    entries = []
    for line in str(status_short or "").splitlines():
        if not line.strip():
            continue
        if len(line) >= 3 and line[2] == " ":
            status = line[:2]
            path = line[3:]
        elif len(line) >= 2 and line[1] == " ":
            status = line[:1].ljust(2)
            path = line[2:]
        else:
            status = line[:2] if len(line) >= 2 else line.strip()
            path = line[3:] if len(line) > 3 else ""
        if " -> " in path:
            path = path.rsplit(" -> ", 1)[-1]
        entries.append({"raw": line, "status": status, "path": path.strip()})
    return entries


def _path_matches_exclusion(path: str, exclusion_path: str) -> bool:
    return path == exclusion_path or path.startswith(exclusion_path.rstrip("/") + "/")


def _validate_repo_relative_path(root: Path, raw_path: str) -> dict[str, Any]:
    if not raw_path:
        return {"ok": False, "error_type": "malformed", "error": "Exclusion path is required."}
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return {"ok": False, "error_type": "path_escape", "error": "Exclusion path must be repository-relative."}
    if any(part == ".." for part in candidate.parts):
        return {"ok": False, "error_type": "path_escape", "error": "Exclusion path must not escape the repository."}
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return {"ok": False, "error_type": "path_escape", "error": "Resolved exclusion path escapes the repository."}
    if not resolved.exists():
        return {"ok": False, "error_type": "missing_path", "error": "Exclusion path does not exist."}
    return {"ok": True}


def _redact_remote_credentials(value: str) -> str:
    return re.sub(r"(https?://)([^/@\s]+)@", r"\1[REDACTED]@", value)
