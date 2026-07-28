"""Presence event engine for FusionDesk.

The Presence Engine is the canonical visual-state source. It does not render,
animate, or own UI. Future renderers should consume PresenceEvent records.
"""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent

import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class PresenceEvent:
    """A renderer-neutral event describing observable Fusion state."""

    event_id: str
    event_type: str
    source: str
    timestamp: str
    state: str
    previous_state: str
    severity: str = "info"
    message: str = ""
    mission_id: str | None = None
    step_id: str | None = None
    runtime: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PresenceState:
    """Current aggregate presence state derived from PresenceEvents."""

    state: str = "idle"
    health_state: str = "unknown"
    mission_state: str = "idle"
    voice_state: str = "idle"
    runtime_state: str = "idle"
    mission_id: str | None = None
    active_step_id: str | None = None
    active_runtime: str | None = None
    current_stage: str | None = None
    severity: str = "info"
    last_event_type: str | None = None
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PresenceEngine:
    """Maps Fusion system facts into canonical presence events."""

    MISSION_STAGE_MAP = {
        ExecutiveEvent.COMMAND_RECEIVED: ("understanding", "mission", "info"),
        ExecutiveEvent.COMMAND_INTERPRETED: ("thinking", "mission", "info"),
        ExecutiveEvent.COMMAND_ROUTED: ("planning", "mission", "info"),
        ExecutiveEvent.COMMAND_COMPLETED: ("complete", "mission", "info"),
        ExecutiveEvent.COMMAND_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.PLANNER_STARTED: ("planning", "mission", "info"),
        ExecutiveEvent.PLANNER_RESEARCHING: ("researching", "mission", "info"),
        ExecutiveEvent.PLANNER_CAPABILITY_ANALYSIS: ("thinking", "mission", "info"),
        ExecutiveEvent.PLANNER_RECOMMENDATION_CREATED: ("context_ready", "mission", "info"),
        ExecutiveEvent.PLANNER_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.MISSION_CREATED: ("mission_active", "mission", "info"),
        ExecutiveEvent.MISSION_REQUIREMENTS_CREATED: ("planning", "mission", "info"),
        ExecutiveEvent.MISSION_REQUIREMENTS_VALIDATED: ("verified", "mission", "info"),
        ExecutiveEvent.MISSION_REQUIREMENTS_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.MISSION_COMPILATION_VALIDATED: ("assigned", "mission", "info"),
        ExecutiveEvent.MISSION_COMPILATION_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.RESEARCH_PROVENANCE_REQUIRED: ("researching", "mission", "info"),
        ExecutiveEvent.RESEARCH_PROVENANCE_MISSING: ("failed", "mission", "error"),
        ExecutiveEvent.CAPABILITY_PROOF_REHYDRATED: ("context_ready", "mission", "info"),
        ExecutiveEvent.CAPABILITY_PROOF_STALE: ("degraded", "mission", "warning"),
        ExecutiveEvent.REALITY_CONTEXT_COLLECTED: ("context_ready", "mission", "info"),
        ExecutiveEvent.WORKFLOW_GENERATED: ("planning", "mission", "info"),
        ExecutiveEvent.CAPABILITY_RESOLVING: ("understanding", "mission", "info"),
        ExecutiveEvent.CAPABILITY_DISCOVERY_STARTED: ("understanding", "mission", "info"),
        ExecutiveEvent.CAPABILITY_MATCH_FOUND: ("thinking", "mission", "info"),
        ExecutiveEvent.CAPABILITY_SELECTED: ("thinking", "mission", "info"),
        ExecutiveEvent.CAPABILITY_FALLBACK_SELECTED: ("thinking", "mission", "warning"),
        ExecutiveEvent.CAPABILITY_UNAVAILABLE: ("degraded", "mission", "warning"),
        ExecutiveEvent.CAPABILITY_EXECUTION_READY: ("assigned", "mission", "info"),
        ExecutiveEvent.RESEARCH_STARTED: ("researching", "mission", "info"),
        ExecutiveEvent.RESEARCH_COMPLETED: ("context_ready", "mission", "info"),
        ExecutiveEvent.MEMORY_RETRIEVED: ("memory_active", "mission", "info"),
        ExecutiveEvent.SEAT_ASSIGNED: ("assigned", "mission", "info"),
        "model.selected": ("model_selected", "mission", "info"),
        ExecutiveEvent.STEP_STARTED: ("executing", "mission", "info"),
        ExecutiveEvent.EXECUTION_STARTED: ("executing", "mission", "info"),
        ExecutiveEvent.EXECUTION_COMPLETED: ("responding", "mission", "info"),
        ExecutiveEvent.EXECUTION_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.APPROVAL_REQUIRED: ("waiting_for_approval", "mission", "warning"),
        ExecutiveEvent.RUNTIME_CALLED: ("runtime_active", "mission", "info"),
        ExecutiveEvent.ARTIFACT_CREATED: ("artifact_ready", "mission", "info"),
        ExecutiveEvent.STEP_COMPLETED: ("executing", "mission", "info"),
        ExecutiveEvent.JUDGE_STARTED: ("judging", "mission", "info"),
        ExecutiveEvent.JUDGE_RUNNING: ("judging", "mission", "info"),
        ExecutiveEvent.JUDGE_COMPLETED: ("judged", "mission", "info"),
        ExecutiveEvent.VERIFICATION_STARTED: ("verifying", "mission", "info"),
        ExecutiveEvent.VERIFICATION_EVIDENCE_COLLECTED: ("verifying", "mission", "info"),
        ExecutiveEvent.VERIFICATION_PASSED: ("verified", "mission", "info"),
        ExecutiveEvent.VERIFICATION_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.VERIFICATION_REQUIRES_REVIEW: ("waiting_for_review", "mission", "warning"),
        ExecutiveEvent.MEMORY_SAVED: ("memory_active", "mission", "info"),
        ExecutiveEvent.MEMORY_RECALLED: ("memory_active", "mission", "info"),
        ExecutiveEvent.MEMORY_INDEXED: ("complete", "mission", "info"),
        ExecutiveEvent.MEMORY_INDEX_FAILED: ("degraded", "mission", "warning"),
        ExecutiveEvent.MEMORY_RECALL_FAILED: ("degraded", "mission", "warning"),
        ExecutiveEvent.MISSION_COMPLETED: ("complete", "mission", "info"),
        ExecutiveEvent.MISSION_FAILED: ("failed", "mission", "error"),
        ExecutiveEvent.RESPONSE_READY: ("responding", "mission", "info"),
        ExecutiveEvent.RESPONSE_REQUIRES_REVIEW: ("waiting_for_review", "mission", "warning"),
        ExecutiveEvent.DESIGN_TOKENS_VALIDATION_STARTED: ("verifying", "mission", "info"),
        ExecutiveEvent.DESIGN_TOKENS_VALIDATION_COMPLETED: ("verified", "mission", "info"),
        ExecutiveEvent.DESIGN_COMPONENT_VALIDATION_COMPLETED: ("verified", "mission", "info"),
        ExecutiveEvent.DESIGN_ACCESSIBILITY_STARTED: ("verifying", "mission", "info"),
        ExecutiveEvent.DESIGN_ACCESSIBILITY_COMPLETED: ("verified", "mission", "info"),
        ExecutiveEvent.DESIGN_BASELINE_CAPTURE_STARTED: ("executing", "mission", "info"),
        ExecutiveEvent.DESIGN_BASELINE_CAPTURE_COMPLETED: ("artifact_ready", "mission", "info"),
        ExecutiveEvent.DESIGN_VISUAL_DIFF_COMPLETED: ("verifying", "mission", "info"),
        ExecutiveEvent.DESIGN_REVIEW_STARTED: ("judging", "mission", "info"),
        ExecutiveEvent.DESIGN_REVIEW_COMPLETED: ("complete", "mission", "info"),
        ExecutiveEvent.DESIGN_REVIEW_FAILED: ("failed", "mission", "error"),
    }
    VOICE_STATE_MAP = {
        "idle": ("voice_idle", "info"),
        "listening": ("voice_listening", "info"),
        "captured": ("voice_captured", "info"),
        "speaking": ("voice_speaking", "info"),
        "interrupted": ("voice_interrupted", "warning"),
        "error": ("voice_error", "error"),
        "unavailable": ("voice_unavailable", "warning"),
    }
    RUNTIME_STATUS_MAP = {
        "pending": ("runtime_pending", "info", ExecutiveEvent.RUNTIME_PENDING),
        "running": ("runtime_active", "info", ExecutiveEvent.RUNTIME_RUNNING),
        "completed": ("runtime_complete", "info", ExecutiveEvent.RUNTIME_COMPLETED),
        "waiting_for_approval": (
            "waiting_for_approval",
            "warning",
            ExecutiveEvent.RUNTIME_WAITING_FOR_APPROVAL,
        ),
        "failed": ("runtime_failed", "error", ExecutiveEvent.RUNTIME_FAILED),
    }

    def __init__(self, *, state: PresenceState | None = None):
        self.state = state or PresenceState(updated_at=utc_now())
        self._events: list[PresenceEvent] = []

    @property
    def events(self) -> list[PresenceEvent]:
        return list(self._events)

    def snapshot(self) -> dict[str, Any]:
        return {"state": self.state.to_dict(), "events": [event.to_dict() for event in self._events]}

    def transition(
        self,
        *,
        event_type: str,
        source: str,
        state: str,
        message: str = "",
        severity: str = "info",
        mission_id: str | None = None,
        step_id: str | None = None,
        runtime: str | None = None,
        metadata: dict[str, Any] | None = None,
        timestamp: str | None = None,
    ) -> PresenceEvent:
        timestamp = timestamp or utc_now()
        previous_state = self.state.state
        event = PresenceEvent(
            event_id=f"presence-{uuid.uuid4().hex[:12]}",
            event_type=event_type,
            source=source,
            timestamp=timestamp,
            state=state,
            previous_state=previous_state,
            severity=severity,
            message=message,
            mission_id=mission_id,
            step_id=step_id,
            runtime=runtime,
            metadata=dict(metadata or {}),
        )
        self._events.append(event)
        self.state = self._next_state(event)
        return event

    def ingest_mission_event(self, event: dict[str, Any], *, mission_id: str | None = None) -> PresenceEvent:
        stage = str(event.get("stage") or event.get("event_type") or ExecutiveEvent.MISSION_EVENT)
        state, source, severity = self.MISSION_STAGE_MAP.get(stage, ("mission_active", "mission", "info"))
        if stage == ExecutiveEvent.MISSION_STATE_CHANGED and event.get("to_state"):
            lifecycle_state = str(event.get("to_state")).casefold()
            if lifecycle_state == "completed":
                state, severity = "complete", "info"
            elif lifecycle_state in {"failed", "cancelled"}:
                state, severity = lifecycle_state, "error" if lifecycle_state == "failed" else "warning"
            elif lifecycle_state in {"waiting_for_approval", "paused", "recovering"}:
                state, severity = lifecycle_state, "warning"
            else:
                state = lifecycle_state
        return self.transition(
            event_type=stage,
            source=source,
            state=state,
            message=str(event.get("message") or ""),
            severity=severity,
            mission_id=str(event.get("mission_id") or mission_id) if event.get("mission_id") or mission_id else None,
            step_id=str(event.get("step_id")) if event.get("step_id") else None,
            runtime=str(event.get("runtime")) if event.get("runtime") else None,
            metadata={key: value for key, value in event.items() if key not in {"stage", "message", "mission_id", "step_id", "runtime"}},
            timestamp=str(event.get("at") or event.get("timestamp")) if event.get("at") or event.get("timestamp") else None,
        )

    def ingest_mission(self, mission: dict[str, Any]) -> list[PresenceEvent]:
        mission_id = str(mission.get("id")) if mission.get("id") else None
        return [self.ingest_mission_event(event, mission_id=mission_id) for event in mission.get("progress_events") or []]

    def ingest_health_state(self, health: dict[str, Any]) -> PresenceEvent:
        ok = health.get("ok")
        status = "healthy" if ok is True else "degraded" if ok is False else "unknown"
        severity = "info" if status == "healthy" else "warning" if status == "degraded" else "info"
        return self.transition(
            event_type=ExecutiveEvent.HEALTH_UPDATED.value,
            source="health",
            state=status,
            severity=severity,
            message=str(health.get("message") or f"Fusion health is {status}."),
            metadata={
                "router_status": health.get("router_status"),
                "execution_engine_status": health.get("execution_engine_status"),
                "seat_assignment_status": health.get("seat_assignment_status"),
                "streaming_status": health.get("streaming_status"),
                "memory_health": health.get("memory_health"),
                "success_rate": health.get("success_rate"),
            },
        )

    def ingest_voice_state(self, voice_state: str, *, message: str = "", metadata: dict[str, Any] | None = None) -> PresenceEvent:
        state, severity = self.VOICE_STATE_MAP.get(str(voice_state or "").casefold(), ("voice_unknown", "warning"))
        return self.transition(
            event_type=ExecutiveEvent.VOICE_UPDATED.value,
            source="voice",
            state=state,
            severity=severity,
            message=message or f"Voice state: {voice_state or 'unknown'}.",
            metadata={"voice_state": voice_state, **dict(metadata or {})},
        )

    def ingest_runtime_step(self, step: dict[str, Any], *, mission_id: str | None = None) -> PresenceEvent:
        status = str(step.get("status") or "pending")
        state, severity, event_type = self.RUNTIME_STATUS_MAP.get(
            status,
            ("runtime_unknown", "warning", f"runtime.{status}"),
        )
        step_type = str(step.get("step_type") or "runtime")
        return self.transition(
            event_type=event_type,
            source="runtime",
            state=state,
            severity=severity,
            message=str(step.get("error") or f"{step_type} {status}."),
            mission_id=mission_id,
            step_id=str(step.get("step_id")) if step.get("step_id") else None,
            runtime=str(step.get("runtime")) if step.get("runtime") else None,
            metadata={
                "step_type": step_type,
                "status": status,
                "approval_required": bool(step.get("approval_required")),
                "proof": step.get("proof") or {},
            },
        )

    def _next_state(self, event: PresenceEvent) -> PresenceState:
        updates: dict[str, Any] = {
            "state": event.state,
            "severity": event.severity,
            "last_event_type": event.event_type,
            "updated_at": event.timestamp,
        }
        if event.source == "mission":
            updates.update(
                {
                    "mission_state": event.state,
                    "mission_id": event.mission_id or self.state.mission_id,
                    "active_step_id": event.step_id or self.state.active_step_id,
                    "current_stage": event.event_type,
                }
            )
        elif event.source == "health":
            updates["health_state"] = event.state
        elif event.source == "voice":
            updates["voice_state"] = event.state
        elif event.source == "runtime":
            updates.update(
                {
                    "runtime_state": event.state,
                    "mission_id": event.mission_id or self.state.mission_id,
                    "active_step_id": event.step_id or self.state.active_step_id,
                    "active_runtime": event.runtime or self.state.active_runtime,
                }
            )
        return replace(self.state, **updates)
