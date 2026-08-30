"""Durable capability proof projection reconstructed from mission evidence."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping


LOCAL_PROOF_PREFIXES = ("browser.", "coding.")
PROVIDER_CAPABILITIES = {"research.search", "model.generate", "model.route", "model.compare", "judge.verify"}
DEFAULT_PROOF_TTL_DAYS = 30
_PROJECTION_CACHE: dict[str, tuple[tuple[int, int, int], dict[str, Any]]] = {}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def capability_key(connector_id: str | None, capability_id: str) -> str:
    return f"{connector_id or 'unregistered'}:{capability_id}"


class CapabilityProofProjection:
    """Read-only projection of verified runtime steps from durable Flint missions."""

    def __init__(self, *, root: Path | str):
        self.root = Path(root).resolve()
        self.mission_dir = self.root / "flint" / "memory" / "missions"

    def load(self, *, now: datetime | None = None) -> dict[str, Any]:
        checked_at = now or datetime.now(timezone.utc)
        records: dict[str, dict[str, Any]] = {}
        events: list[dict[str, Any]] = []
        if not self.mission_dir.exists():
            return {"generated_at": utc_now(), "proofs": records, "events": events}
        paths = sorted(self.mission_dir.glob("*.json"))
        stats = [path.stat() for path in paths]
        fingerprint = (
            len(paths),
            max((stat.st_mtime_ns for stat in stats), default=0),
            sum(stat.st_size for stat in stats),
        )
        cache_key = str(self.mission_dir)
        cached = _PROJECTION_CACHE.get(cache_key)
        if cached and cached[0] == fingerprint and now is None:
            return cached[1]
        for path in paths:
            try:
                mission = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            mission_id = str(mission.get("id") or mission.get("mission_id") or path.stem)
            steps = ((mission.get("execution") or {}).get("runtime_steps") or mission.get("runtime_steps") or [])
            for step in steps:
                if not self._qualifies(step):
                    continue
                capability_id = str(step.get("capability_id") or step.get("requested_capability_id") or "")
                if not capability_id:
                    continue
                contract = step.get("capability_contract") or {}
                connector_id = str(contract.get("connector_id") or self._connector_for(capability_id))
                key = capability_key(connector_id, capability_id)
                verification = step.get("verification") or {}
                verified_at = str(verification.get("verified_at") or mission.get("updated_at") or mission.get("created_at") or "")
                verified_time = self._parse_time(verified_at)
                # Legacy/local proof records may omit timestamps. Treat a freshly
                # rehydrated local proof as usable for the normal TTL; provider
                # proofs remain stale until a live health check explicitly refreshes them.
                expires_time = verified_time + timedelta(days=DEFAULT_PROOF_TTL_DAYS) if verified_time else checked_at + timedelta(days=DEFAULT_PROOF_TTL_DAYS)
                provider_dependency = capability_id in PROVIDER_CAPABILITIES or connector_id in {
                    "openrouter",
                    "openrouter_web_search",
                }
                # Local capabilities are verified by the durable runtime itself;
                # their proof remains rehydratable across restarts. External
                # providers are intentionally stale until current health confirms them.
                stale = provider_dependency
                state = "STALE_PROOF" if stale else "LIVE_AND_REACHABLE"
                record = {
                    "capability_id": capability_id,
                    "capability_key": key,
                    "connector_id": connector_id,
                    "runtime": contract.get("runtime") or step.get("runtime"),
                    "verification_state": verification.get("state"),
                    "verified_at": verified_at or None,
                    "expires_at": expires_time.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                    "freshness_policy": "current-process-health-required" if provider_dependency else f"{DEFAULT_PROOF_TTL_DAYS}_days",
                    "evidence_references": [{"mission_path": str(path), "step_id": step.get("step_id")}],
                    "proof_mission_id": mission_id,
                    "provider_process_dependency": provider_dependency,
                    "last_failure": None,
                    "current_reachability_classification": state,
                }
                existing = records.get(key)
                if existing and str(existing.get("verified_at") or "") > verified_at:
                    continue
                records[key] = record
        for record in records.values():
            stale = record["current_reachability_classification"] == "STALE_PROOF"
            events.append(
                {
                    "at": utc_now(),
                    "stage": "capability.proof.stale" if stale else "capability.proof.rehydrated",
                    "type": "capability.proof.stale" if stale else "capability.proof.rehydrated",
                    "message": "Durable provider proof requires current health."
                    if stale
                    else "Durable local capability proof rehydrated.",
                    "capability_id": record["capability_id"],
                    "capability_key": record["capability_key"],
                    "proof_mission_id": record["proof_mission_id"],
                }
            )
        result = {"generated_at": utc_now(), "proofs": records, "events": events}
        if now is None:
            _PROJECTION_CACHE[cache_key] = (fingerprint, result)
        return result

    @staticmethod
    def _qualifies(step: Mapping[str, Any]) -> bool:
        return (
            str(step.get("status")) in {"complete", "completed"}
            and str((step.get("verification") or {}).get("state")) == "VERIFIED"
        )

    def _connector_for(self, capability_id: str) -> str:
        try:
            registry = json.loads((self.root / "fusiondesk" / "connectors" / "registry.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return "fusiondesk_runtime"
        matches = [
            str(connector.get("id") or "fusiondesk_runtime")
            for connector in registry.get("connectors") or []
            if capability_id in (connector.get("capabilities") or [])
        ]
        return matches[0] if matches else "fusiondesk_runtime"

    @staticmethod
    def _parse_time(value: str) -> datetime | None:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None


__all__ = ["CapabilityProofProjection", "capability_key"]
