"""Versioned Executive runtime event protocol.

The enum values in this module are public wire values. They must not be renamed
without a protocol-version change and a client migration.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from types import MappingProxyType
from typing import Mapping


PROTOCOL_VERSION = "1.1.0"


@unique
class ExecutiveEvent(StrEnum):
    APPROVAL_REQUIRED = "approval.required"
    ARTIFACT_CREATED = "artifact.created"
    BROWSER_ACTION_COMPLETED = "browser.action.completed"
    BROWSER_ACTION_FAILED = "browser.action.failed"
    BROWSER_ACTION_STARTED = "browser.action.started"
    BROWSER_APPROVAL_REQUIRED = "browser.approval.required"
    BROWSER_INSPECTION_COMPLETED = "browser.inspection.completed"
    BROWSER_NAVIGATION_COMPLETED = "browser.navigation.completed"
    BROWSER_NAVIGATION_READY_STATE_CONFIRMED = "browser.navigation.ready_state_confirmed"
    BROWSER_NAVIGATION_STARTED = "browser.navigation.started"
    BROWSER_SCREENSHOT_CAPTURED = "browser.screenshot.captured"
    BROWSER_SESSION_CLOSED = "browser.session.closed"
    BROWSER_SESSION_CREATED = "browser.session.created"
    BROWSER_TARGET_RESOLVED = "browser.target.resolved"
    CAPABILITY_DISCOVERY_STARTED = "capability.discovery.started"
    CAPABILITY_EXECUTION_READY = "capability.execution.ready"
    CAPABILITY_FALLBACK_SELECTED = "capability.fallback.selected"
    CAPABILITY_MATCH_FOUND = "capability.match.found"
    CAPABILITY_PROOF_REHYDRATED = "capability.proof.rehydrated"
    CAPABILITY_PROOF_STALE = "capability.proof.stale"
    CAPABILITY_RESOLVING = "capability.resolving"
    CAPABILITY_SELECTED = "capability.selected"
    CAPABILITY_UNAVAILABLE = "capability.unavailable"
    CODING_APPROVAL_REQUIRED = "coding.approval.required"
    CODING_CLEANUP_COMPLETED = "coding.cleanup.completed"
    CODING_CLEANUP_STARTED = "coding.cleanup.started"
    CODING_DIFF_VERIFIED = "coding.diff.verified"
    CODING_INSPECTION_COMPLETED = "coding.inspection.completed"
    CODING_PATCH_APPLIED = "coding.patch.applied"
    CODING_PATCH_FAILED = "coding.patch.failed"
    CODING_PATCH_PROPOSED = "coding.patch.proposed"
    CODING_PATCH_STARTED = "coding.patch.started"
    CODING_ROLLBACK_COMPLETED = "coding.rollback.completed"
    CODING_ROLLBACK_FAILED = "coding.rollback.failed"
    CODING_ROLLBACK_STARTED = "coding.rollback.started"
    CODING_WORKSPACE_CLOSED = "coding.workspace.closed"
    CODING_WORKSPACE_CREATED = "coding.workspace.created"
    COMMAND_COMPLETED = "command.completed"
    COMMAND_FAILED = "command.failed"
    COMMAND_INTERPRETED = "command.interpreted"
    COMMAND_RECEIVED = "command.received"
    COMMAND_ROUTED = "command.routed"
    DESIGN_ACCESSIBILITY_COMPLETED = "design.accessibility.completed"
    DESIGN_ACCESSIBILITY_STARTED = "design.accessibility.started"
    DESIGN_BASELINE_CAPTURE_COMPLETED = "design.baseline.capture.completed"
    DESIGN_BASELINE_CAPTURE_STARTED = "design.baseline.capture.started"
    DESIGN_COMPONENT_VALIDATION_COMPLETED = "design.component.validation.completed"
    DESIGN_REVIEW_COMPLETED = "design.review.completed"
    DESIGN_REVIEW_FAILED = "design.review.failed"
    DESIGN_REVIEW_STARTED = "design.review.started"
    DESIGN_TOKENS_VALIDATION_COMPLETED = "design.tokens.validation.completed"
    DESIGN_TOKENS_VALIDATION_STARTED = "design.tokens.validation.started"
    DESIGN_VISUAL_DIFF_COMPLETED = "design.visual_diff.completed"
    EXECUTION_COMPLETED = "execution.completed"
    EXECUTION_FAILED = "execution.failed"
    EXECUTION_PLAN_COMPLETED = "execution.plan.completed"
    EXECUTION_PLAN_CREATED = "execution.plan.created"
    EXECUTION_PLAN_FAILED = "execution.plan.failed"
    EXECUTION_PLAN_STARTED = "execution.plan.started"
    EXECUTION_STAGE_COMPLETED = "execution.stage.completed"
    EXECUTION_STAGE_STARTED = "execution.stage.started"
    EXECUTION_STARTED = "execution.started"
    EXECUTIVE_EVENT = "executive.event"
    EXECUTIVE_HEARTBEAT = "executive.heartbeat"
    EXECUTIVE_SNAPSHOT = "executive.snapshot"
    HEALTH_UPDATED = "health.updated"
    JUDGE_COMPLETED = "judge.completed"
    JUDGE_RUNNING = "judge.running"
    JUDGE_STARTED = "judge.started"
    MEMORY_INDEX_FAILED = "memory.index.failed"
    MEMORY_INDEXED = "memory.indexed"
    MEMORY_RECALL_FAILED = "memory.recall_failed"
    MEMORY_RECALLED = "memory.recalled"
    MEMORY_RETRIEVAL_STARTED = "memory.retrieval.started"
    MEMORY_RETRIEVED = "memory.retrieved"
    MEMORY_SAVED = "memory.saved"
    MISSION_CANCELLED = "mission.cancelled"
    MISSION_COMPILATION_FAILED = "mission.compilation.failed"
    MISSION_COMPILATION_VALIDATED = "mission.compilation.validated"
    MISSION_CLASSIFIED = "mission.classified"
    MISSION_COMPLETED = "mission.completed"
    MISSION_CREATED = "mission.created"
    MISSION_EVENT = "mission.event"
    MISSION_FAILED = "mission.failed"
    MISSION_RECOVERED = "mission.recovered"
    MISSION_REQUIREMENTS_CREATED = "mission.requirements.created"
    MISSION_REQUIREMENTS_FAILED = "mission.requirements.failed"
    MISSION_REQUIREMENTS_VALIDATED = "mission.requirements.validated"
    MISSION_RESUMED = "mission.resumed"
    MISSION_STATE_CHANGED = "mission.state.changed"
    MISSION_WAITING_APPROVAL = "mission.waiting.approval"
    MODEL_PREFLIGHT_FAILED = "model.preflight.failed"
    MODEL_PREFLIGHT_PASSED = "model.preflight.passed"
    PLANNER_CAPABILITY_ANALYSIS = "planner.capability_analysis"
    PLANNER_FAILED = "planner.failed"
    PLANNER_RECOMMENDATION_CREATED = "planner.recommendation_created"
    PLANNER_RESEARCHING = "planner.researching"
    PLANNER_STARTED = "planner.started"
    REALITY_CONTEXT_COLLECTED = "reality_context.collected"
    REPOSITORY_EVIDENCE_CREATED = "repository.evidence.created"
    REPOSITORY_SCAN_COMPLETED = "repository.scan.completed"
    REPOSITORY_SCAN_STARTED = "repository.scan.started"
    REPOSITORY_SOURCE_READ = "repository.source.read"
    RESEARCH_COMPLETED = "research.completed"
    RESEARCH_CONTRADICTION_DETECTED = "research.contradiction.detected"
    RESEARCH_FAILED = "research.failed"
    RESEARCH_FINDING_CREATED = "research.finding.created"
    RESEARCH_MEMORY_INDEXED = "research.memory.indexed"
    RESEARCH_PROVENANCE_MISSING = "research.provenance.missing"
    RESEARCH_PROVENANCE_REQUIRED = "research.provenance.required"
    RESEARCH_PROVIDER_SELECTED = "research.provider.selected"
    RESEARCH_SEARCH_AUTH_FAILED = "research.search.auth_failed"
    RESEARCH_SEARCH_COMPLETED = "research.search.completed"
    RESEARCH_SEARCH_EGRESS_BLOCKED = "research.search.egress_blocked"
    RESEARCH_SEARCH_FAILED = "research.search.failed"
    RESEARCH_SEARCH_PROVIDER_SELECTED = "research.search.provider.selected"
    RESEARCH_SEARCH_RATE_LIMITED = "research.search.rate_limited"
    RESEARCH_SEARCH_RESULTS_RECEIVED = "research.search.results.received"
    RESEARCH_SEARCH_STARTED = "research.search.started"
    RESEARCH_SOURCE_DISCOVERED = "research.source.discovered"
    RESEARCH_SOURCE_REJECTED = "research.source.rejected"
    RESEARCH_SOURCE_RETRIEVED = "research.source.retrieved"
    RESEARCH_STARTED = "research.started"
    RESPONSE_READY = "response.ready"
    RESPONSE_REQUIRES_REVIEW = "response.requires_review"
    RUNTIME_CALLED = "runtime.called"
    RUNTIME_COMPLETED = "runtime.completed"
    RUNTIME_FAILED = "runtime.failed"
    RUNTIME_PENDING = "runtime.pending"
    RUNTIME_RUNNING = "runtime.running"
    RUNTIME_WAITING_FOR_APPROVAL = "runtime.waiting_for_approval"
    SEAT_ASSIGNED = "seat.assigned"
    STEP_COMPLETED = "step.completed"
    STEP_RESUMED_SKIP = "step.resumed.skip"
    STEP_STARTED = "step.started"
    TEST_COMPLETED = "test.completed"
    TEST_FAILED = "test.failed"
    TEST_STARTED = "test.started"
    VERIFICATION_EVIDENCE_COLLECTED = "verification.evidence.collected"
    VERIFICATION_FAILED = "verification.failed"
    VERIFICATION_PASSED = "verification.passed"
    VERIFICATION_REQUIRES_REVIEW = "verification.requires_review"
    VERIFICATION_STARTED = "verification.started"
    VOICE_UPDATED = "voice.updated"
    WORKFLOW_GENERATED = "workflow.generated"

    @property
    def event_name(self) -> str:
        return self.value

    @property
    def component(self) -> str:
        return ExecutiveProtocol.metadata(self).component

    @property
    def description(self) -> str:
        return ExecutiveProtocol.metadata(self).description

    @property
    def category(self) -> str:
        return ExecutiveProtocol.metadata(self).category


@dataclass(frozen=True)
class ExecutiveEventMetadata:
    event_name: str
    component: str
    description: str
    category: str


_PREFIX_METADATA = {
    "approval": ("Executive", "Approval"),
    "artifact": ("RuntimeDispatcher", "Artifact"),
    "browser": ("BrowserRuntime", "Browser"),
    "capability": ("CapabilityResolver", "Capability"),
    "coding": ("CodingRuntime", "Engineering"),
    "command": ("Executive", "Command"),
    "design": ("DesignQuality", "Design"),
    "execution": ("RuntimeDispatcher", "Execution"),
    "executive": ("ExecutiveEventStream", "Transport"),
    "health": ("PresenceEngine", "Presence"),
    "judge": ("Judge", "Judge"),
    "memory": ("MissionMemory", "Memory"),
    "mission": ("Executive", "Mission"),
    "model": ("RuntimeDispatcher", "Model"),
    "planner": ("Planner", "Planning"),
    "reality_context": ("Executive", "Reality Context"),
    "repository": ("RepositoryAnalysis", "Repository"),
    "research": ("ResearchOffice", "Research"),
    "response": ("Executive", "Response"),
    "runtime": ("RuntimeDispatcher", "Execution"),
    "seat": ("SeatAssignment", "Seat Assignment"),
    "step": ("RuntimeDispatcher", "Execution"),
    "test": ("CodingRuntime", "Engineering"),
    "verification": ("Verification", "Verification"),
    "voice": ("PresenceEngine", "Presence"),
    "workflow": ("Planner", "Planning"),
}

_COMPONENT_OVERRIDES = {
    ExecutiveEvent.MEMORY_INDEXED: "Flint",
    ExecutiveEvent.MEMORY_INDEX_FAILED: "Flint",
    ExecutiveEvent.MEMORY_RETRIEVED: "Flint",
}

_DESCRIPTION_OVERRIDES = {
    ExecutiveEvent.COMMAND_RECEIVED: "Executive received a command.",
    ExecutiveEvent.MISSION_CREATED: "Executive accepted and persisted a mission.",
    ExecutiveEvent.MISSION_COMPLETED: "Mission completed with recorded evidence.",
    ExecutiveEvent.MISSION_FAILED: "Mission ended with a recorded failure.",
    ExecutiveEvent.EXECUTIVE_EVENT: "ExecutiveEventStream emitted one persisted runtime event.",
    ExecutiveEvent.EXECUTIVE_HEARTBEAT: "ExecutiveEventStream reported connection liveness.",
    ExecutiveEvent.EXECUTIVE_SNAPSHOT: "ExecutiveEventStream emitted the authoritative Executive snapshot.",
}


def _default_description(event: ExecutiveEvent) -> str:
    return event.value.replace("_", " ").replace(".", " ").capitalize() + "."


def _metadata(event: ExecutiveEvent) -> ExecutiveEventMetadata:
    prefix = event.value.split(".", 1)[0]
    component, category = _PREFIX_METADATA[prefix]
    return ExecutiveEventMetadata(
        event_name=event.value,
        component=_COMPONENT_OVERRIDES.get(event, component),
        description=_DESCRIPTION_OVERRIDES.get(event, _default_description(event)),
        category=category,
    )


_EVENT_METADATA: Mapping[ExecutiveEvent, ExecutiveEventMetadata] = MappingProxyType(
    {event: _metadata(event) for event in ExecutiveEvent}
)


class ExecutiveProtocol:
    """Immutable lookup surface for Executive protocol clients and producers."""

    version = PROTOCOL_VERSION

    @staticmethod
    def event_name(event: ExecutiveEvent | str) -> str:
        return ExecutiveEvent(event).value

    @staticmethod
    def metadata(event: ExecutiveEvent | str) -> ExecutiveEventMetadata:
        return _EVENT_METADATA[ExecutiveEvent(event)]

    @staticmethod
    def events() -> tuple[ExecutiveEvent, ...]:
        return tuple(ExecutiveEvent)

    @staticmethod
    def registry() -> Mapping[ExecutiveEvent, ExecutiveEventMetadata]:
        return _EVENT_METADATA


__all__ = [
    "ExecutiveEvent",
    "ExecutiveEventMetadata",
    "ExecutiveProtocol",
    "PROTOCOL_VERSION",
]
