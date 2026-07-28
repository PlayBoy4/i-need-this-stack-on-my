"""Immutable execution-plan contracts for MissionRuntime."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence


@dataclass(frozen=True)
class ExecutionStage:
    stage_id: str
    name: str
    runtime_step_id: str
    capability_id: str
    runtime: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExecutionPlan:
    mission_type: str
    strategy: str
    stages: tuple[ExecutionStage, ...]
    confidence: float
    reasoning: str
    research_explicit: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["stages"] = [stage.to_dict() for stage in self.stages]
        payload["stage_names"] = list(dict.fromkeys(stage.name for stage in self.stages))
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExecutionPlan":
        return cls(
            mission_type=str(payload.get("mission_type") or "GENERAL"),
            strategy=str(payload.get("strategy") or "General"),
            stages=tuple(
                ExecutionStage(
                    stage_id=str(stage.get("stage_id") or ""),
                    name=str(stage.get("name") or ""),
                    runtime_step_id=str(stage.get("runtime_step_id") or ""),
                    capability_id=str(stage.get("capability_id") or ""),
                    runtime=str(stage.get("runtime") or ""),
                )
                for stage in payload.get("stages") or []
                if isinstance(stage, Mapping)
            ),
            confidence=float(payload.get("confidence") or 0.0),
            reasoning=str(payload.get("reasoning") or ""),
            research_explicit=bool(payload.get("research_explicit")),
        )


@dataclass(frozen=True)
class ExecutionPlanValidation:
    ok: bool
    failures: tuple[Mapping[str, Any], ...]
    completed_stage_ids: tuple[str, ...]
    remaining_stage_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "failures": [dict(item) for item in self.failures],
            "completed_stage_ids": list(self.completed_stage_ids),
            "remaining_stage_ids": list(self.remaining_stage_ids),
        }


def plan_stage(
    plan: ExecutionPlan | Mapping[str, Any],
    step_id: str,
) -> ExecutionStage | None:
    contract = plan if isinstance(plan, ExecutionPlan) else ExecutionPlan.from_dict(plan)
    return next((stage for stage in contract.stages if stage.runtime_step_id == step_id), None)


def planned_step_ids(plan: ExecutionPlan | Mapping[str, Any]) -> tuple[str, ...]:
    contract = plan if isinstance(plan, ExecutionPlan) else ExecutionPlan.from_dict(plan)
    return tuple(stage.runtime_step_id for stage in contract.stages)


__all__ = [
    "ExecutionPlan",
    "ExecutionPlanValidation",
    "ExecutionStage",
    "plan_stage",
    "planned_step_ids",
]
