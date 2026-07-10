"""Model Router stage for FusionDesk execution.

All model execution must pass through this router after Executive Command Center
and Seat Assignment, and before Judge.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .execution import ExecutionEngine


@dataclass
class ModelRouter:
    """Routes an already-assigned seat plan through the execution engine."""

    execution_engine: ExecutionEngine | None = None

    @classmethod
    def load(cls) -> "ModelRouter":
        return cls(execution_engine=ExecutionEngine.load())

    def route(
        self,
        *,
        task: str,
        seat_plan: dict[str, Any],
        memory_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.execution_engine:
            return {
                "ok": False,
                "message": "Model Router has no execution engine configured.",
                "answer": "",
                "execution": {"connector": None, "model": None, "attempts": []},
                "stage": "model_router",
            }
        result = self.execution_engine.execute(task=task, plan=seat_plan, memory_context=memory_context)
        result["stage"] = "model_router"
        return result

    def route_stream(
        self,
        *,
        task: str,
        seat_plan: dict[str, Any],
        memory_context: dict[str, Any] | None = None,
    ):
        if not self.execution_engine:
            yield {
                "type": "error",
                "message": "Model Router has no execution engine configured.",
                "execution": {"connector": None, "model": None, "attempts": []},
                "stage": "model_router",
            }
            return
        for event in self.execution_engine.execute_stream(task=task, plan=seat_plan, memory_context=memory_context):
            event.setdefault("stage", "model_router")
            yield event
