"""BugReady Agent v1 diagnostics for FusionDesk."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .repair_policy import repair_level_for_action


ACTIVE_STATUSES = {"open", "diagnosing", "recovering", "needs_approval"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class BugReadyAgent:
    """Diagnoses platform-level failures and stores actionable incidents."""

    def __init__(self, incident_store: str | Path | None = None):
        self.incident_store = Path(incident_store) if incident_store else None

    def diagnose(self, snapshot: dict[str, Any] | None) -> list[dict[str, Any]]:
        snapshot = snapshot or {}
        detected = []
        detected.extend(self._diagnose_health(snapshot))
        detected.extend(self._diagnose_dependencies(snapshot))
        detected.extend(self._diagnose_openrouter(snapshot))
        detected.extend(self._diagnose_port(snapshot))
        detected.extend(self._diagnose_model_execution(snapshot))
        detected.extend(self._diagnose_pytest(snapshot))
        return self._sync_incidents(detected)

    def recover(self, incident: dict[str, Any], action: str | dict[str, Any]) -> dict[str, Any]:
        action_name = action.get("action") if isinstance(action, dict) else action
        repair_level = repair_level_for_action(str(action_name or ""))
        updated = dict(incident)
        updated["repair_level"] = repair_level
        updated["recommended_action"] = str(action_name or updated.get("recommended_action") or "")

        if repair_level != "safe_auto":
            updated["status"] = "needs_approval" if repair_level == "approval_required" else "open"
            updated["validation"] = {
                "passed": False,
                "action": action_name,
                "message": "Recovery action is not safe for automatic execution.",
            }
            return self._replace_incident(updated)

        updated["status"] = "recovering"
        updated["validation"] = self.validate(updated)
        if isinstance(action, dict) and isinstance(action.get("validation"), dict):
            updated["validation"].update(action["validation"])

        if updated["validation"].get("passed"):
            updated["status"] = "resolved"
            updated["resolved_at"] = utc_now()
        else:
            updated["status"] = "diagnosing"
        return self._replace_incident(updated)

    def validate(self, incident: dict[str, Any]) -> dict[str, Any]:
        validation = incident.get("validation")
        if isinstance(validation, dict) and "passed" in validation:
            return dict(validation)
        return {
            "passed": False,
            "checked_at": utc_now(),
            "message": "No validation evidence supplied yet.",
        }

    def list_incidents(self, *, include_resolved: bool = False) -> list[dict[str, Any]]:
        incidents = self._read_store().get("incidents", [])
        if include_resolved:
            return incidents
        return [incident for incident in incidents if incident.get("status") in ACTIVE_STATUSES]

    def active_alert(self) -> dict[str, Any] | None:
        active = self.list_incidents()
        if not active:
            return None
        incident = sorted(active, key=lambda row: _severity_rank(row.get("severity")), reverse=True)[0]
        return {
            "incident_id": incident.get("incident_id"),
            "severity": incident.get("severity"),
            "problem": incident.get("symptom"),
            "affected_capability": incident.get("component"),
            "likely_cause": incident.get("likely_cause"),
            "current_state": incident.get("recommended_action"),
            "repair_level": incident.get("repair_level"),
        }

    def _diagnose_health(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        health = snapshot.get("health_endpoint") or snapshot.get("system_health_endpoint") or {}
        system_health = snapshot.get("system_health") or {}
        failed = health.get("ok") is False or health.get("status") == "failure" or system_health.get("ok") is False
        if not failed:
            return []
        return [
            self._incident(
                severity="critical",
                component="FusionDesk health endpoint",
                symptom="FusionDesk health endpoint is failing.",
                evidence=[health or system_health],
                likely_cause=health.get("error") or system_health.get("message") or "Health endpoint returned an unhealthy response.",
                recommended_action="rerun_health_check",
                repair_level="safe_auto",
                validation={"passed": False},
            )
        ]

    def _diagnose_dependencies(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        missing = list(snapshot.get("missing_python_dependencies") or [])
        for row in snapshot.get("python_dependencies") or []:
            if isinstance(row, dict) and row.get("ok") is False:
                missing.append(row.get("name") or row.get("module") or "unknown")
        if not missing:
            return []
        return [
            self._incident(
                severity="high",
                component="Python runtime",
                symptom=f"Missing required Python dependency: {', '.join(sorted(set(map(str, missing))))}.",
                evidence=[{"missing_python_dependencies": sorted(set(map(str, missing)))}],
                likely_cause="A required Python package is not importable in the dashboard runtime.",
                recommended_action="install_package",
                repair_level="approval_required",
            )
        ]

    def _diagnose_openrouter(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        key_present = snapshot.get("openrouter_api_key_present")
        system_health = snapshot.get("system_health") or {}
        if key_present is None:
            key_present = system_health.get("execution_engine_status") not in {"Not Connected", "Missing API Key"}
        if key_present:
            return []
        return [
            self._incident(
                severity="high",
                component="OpenRouter execution",
                symptom="OPENROUTER_API_KEY is missing.",
                evidence=[{"execution_engine_status": system_health.get("execution_engine_status")}],
                likely_cause="FusionDesk cannot call OpenRouter without a configured API key.",
                recommended_action="modify_secrets",
                repair_level="forbidden",
            )
        ]

    def _diagnose_port(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        port = snapshot.get("dashboard_port") or {}
        conflict = snapshot.get("port_conflict") or port.get("conflict")
        if not conflict:
            return []
        dashboard_port = port.get("port") or snapshot.get("port") or 4899
        return [
            self._incident(
                severity="critical",
                component="Dashboard server",
                symptom=f"Dashboard port {dashboard_port} is already occupied.",
                evidence=[port or {"port_conflict": conflict}],
                likely_cause="Another process is bound to the configured FusionDesk dashboard port.",
                recommended_action="restart_registered_process",
                repair_level="safe_auto",
            )
        ]

    def _diagnose_model_execution(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        incidents = []
        model_health = snapshot.get("model_health") or (snapshot.get("system_health") or {}).get("model_health") or {}
        last_execution = model_health.get("last_execution") or snapshot.get("last_model_execution") or {}
        if last_execution.get("ok") is False:
            incidents.append(
                self._incident(
                    severity="high",
                    component="Model execution",
                    symptom=f"Model execution failed for {last_execution.get('model') or 'unknown model'}.",
                    evidence=[last_execution],
                    likely_cause=last_execution.get("error") or "Last model execution returned failure.",
                    recommended_action="switch_model_fallback",
                    repair_level="safe_auto",
                )
            )

        fallback_chain = list(model_health.get("fallback_chain") or snapshot.get("fallback_chain") or [])
        failed_models = list(model_health.get("failed_models") or snapshot.get("failed_models") or [])
        repeated = snapshot.get("repeated_model_fallback") or (len(fallback_chain) >= 3 and bool(failed_models))
        if repeated:
            incidents.append(
                self._incident(
                    severity="medium",
                    component="Model fallback",
                    symptom="Repeated model fallback detected.",
                    evidence=[{"fallback_chain": fallback_chain, "failed_models": failed_models}],
                    likely_cause="One or more primary models failed before FusionDesk found a usable fallback.",
                    recommended_action="switch_model_fallback",
                    repair_level="safe_auto",
                )
            )
        return incidents

    def _diagnose_pytest(self, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
        pytest_result = snapshot.get("pytest") or snapshot.get("tests") or {}
        failed = pytest_result.get("ok") is False or int(pytest_result.get("returncode") or 0) != 0
        if not failed:
            return []
        return [
            self._incident(
                severity="high",
                component="Test suite",
                symptom="Targeted pytest run failed.",
                evidence=[pytest_result],
                likely_cause=_first_nonempty(pytest_result.get("summary"), pytest_result.get("stderr"), pytest_result.get("stdout"), "Pytest reported a failure."),
                recommended_action="rerun_targeted_tests",
                repair_level="safe_auto",
            )
        ]

    def _incident(
        self,
        *,
        severity: str,
        component: str,
        symptom: str,
        evidence: list[Any],
        likely_cause: str,
        recommended_action: str,
        repair_level: str,
        validation: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "incident_id": f"bugready-{uuid.uuid4().hex[:12]}",
            "created_at": utc_now(),
            "status": "open",
            "severity": severity,
            "component": component,
            "symptom": symptom,
            "evidence": evidence,
            "likely_cause": likely_cause,
            "recommended_action": recommended_action,
            "repair_level": repair_level,
            "validation": validation or {},
            "resolved_at": None,
        }

    def _sync_incidents(self, detected: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self.incident_store is None:
            return detected
        data = self._read_store()
        existing = data.setdefault("incidents", [])
        active_keys = {_incident_key(incident) for incident in detected}
        by_key = {_incident_key(incident): incident for incident in existing if incident.get("status") in ACTIVE_STATUSES}
        merged = []
        for incident in detected:
            key = _incident_key(incident)
            current = by_key.get(key)
            if current:
                current.update({
                    "severity": incident["severity"],
                    "evidence": incident["evidence"],
                    "likely_cause": incident["likely_cause"],
                    "recommended_action": incident["recommended_action"],
                    "repair_level": incident["repair_level"],
                })
                merged.append(current)
            else:
                existing.append(incident)
                merged.append(incident)
        for incident in existing:
            if incident.get("status") in ACTIVE_STATUSES and _incident_key(incident) not in active_keys:
                incident["status"] = "resolved"
                incident["resolved_at"] = utc_now()
                incident["validation"] = {"passed": True, "message": "Issue no longer appears in latest diagnostic snapshot."}
        self._write_store(data)
        return self.list_incidents()

    def _replace_incident(self, updated: dict[str, Any]) -> dict[str, Any]:
        if self.incident_store is None:
            return updated
        data = self._read_store()
        incidents = data.setdefault("incidents", [])
        for index, incident in enumerate(incidents):
            if incident.get("incident_id") == updated.get("incident_id"):
                incidents[index] = updated
                self._write_store(data)
                return updated
        incidents.append(updated)
        self._write_store(data)
        return updated

    def _read_store(self) -> dict[str, Any]:
        if self.incident_store is None or not self.incident_store.exists():
            return {"incidents": []}
        try:
            data = json.loads(self.incident_store.read_text())
            if isinstance(data, dict):
                data.setdefault("incidents", [])
                return data
        except Exception:
            pass
        return {"incidents": []}

    def _write_store(self, data: dict[str, Any]) -> None:
        if self.incident_store is None:
            return
        self.incident_store.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.incident_store.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True))
        tmp.replace(self.incident_store)


def _incident_key(incident: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(incident.get("component") or ""),
        str(incident.get("symptom") or ""),
        str(incident.get("likely_cause") or ""),
    )


def _severity_rank(severity: Any) -> int:
    return {"low": 1, "medium": 2, "high": 3, "critical": 4}.get(str(severity or "").casefold(), 0)


def _first_nonempty(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text[:1000]
    return ""
