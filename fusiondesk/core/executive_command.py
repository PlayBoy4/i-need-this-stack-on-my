"""Typed communication contracts for FusionDesk executive commands."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Sequence


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class CommandSource(str, Enum):
    TEXT = "text"
    VOICE = "voice"
    API = "api"
    AUTOMATION = "automation"


class ResponseStyle(str, Enum):
    CONCISE = "concise"
    DETAILED = "detailed"
    VOICE = "voice"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class CommandIntent:
    """The outcome and operating constraints inferred from a user command."""

    intent_type: str
    user_goal: str
    required_capabilities: Sequence[str]
    constraints: Sequence[str]
    success_criteria: Sequence[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_type": self.intent_type,
            "user_goal": self.user_goal,
            "required_capabilities": list(self.required_capabilities),
            "constraints": list(self.constraints),
            "success_criteria": list(self.success_criteria),
        }


@dataclass(frozen=True)
class ExecutiveCommand:
    command_id: str
    raw_input: str
    source: CommandSource
    timestamp: str
    intent: CommandIntent
    confidence: float
    requested_outcome: str
    approval_required: bool
    risk_level: RiskLevel
    expected_response_type: ResponseStyle
    mission_requirements: Mapping[str, Any] = field(default_factory=dict)
    events: Sequence[Mapping[str, Any]] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "command_id": self.command_id,
            "raw_input": self.raw_input,
            "source": self.source.value,
            "timestamp": self.timestamp,
            "intent": self.intent.to_dict(),
            "confidence": self.confidence,
            "requested_outcome": self.requested_outcome,
            "approval_required": self.approval_required,
            "risk_level": self.risk_level.value,
            "expected_response_type": self.expected_response_type.value,
            "mission_requirements": dict(self.mission_requirements),
            "events": [dict(event) for event in self.events],
        }


@dataclass(frozen=True)
class ExecutiveResponse:
    response_id: str
    command_id: str
    status: str
    summary: str
    evidence: Sequence[Mapping[str, Any]]
    recommendation: str
    next_action: str
    verification_state: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"evidence": [dict(item) for item in self.evidence]}
