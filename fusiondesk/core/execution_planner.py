"""Plan MissionRuntime stages without executing them."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .execution_plan import ExecutionPlan, ExecutionPlanValidation, ExecutionStage


STRATEGIES = {
    "DEVELOPMENT": "Development",
    "RESEARCH": "Research",
    "DOCUMENT": "Document",
    "AUTOMATION": "Automation",
    "GENERAL": "General",
    "LOCAL_WORKFLOW": "Local Workflow",
}


class ExecutionPlanner:
    """Classify a compiled workflow and bind every step to an explicit stage."""

    def plan(
        self,
        mission: Mapping[str, Any],
        runtime_steps: Sequence[Mapping[str, Any]],
    ) -> ExecutionPlan:
        mission_type = self._mission_type(mission, runtime_steps)
        stages = tuple(
            ExecutionStage(
                stage_id=f"execution-stage-{index:02d}",
                name=self._stage_name(step, mission_type, runtime_steps[: index - 1]),
                runtime_step_id=str(step.get("step_id") or f"step-{index:02d}"),
                capability_id=str(step.get("capability_id") or step.get("step_type") or "unknown"),
                runtime=str(step.get("runtime") or "unknown"),
            )
            for index, step in enumerate(runtime_steps, start=1)
        )
        stage_names = list(dict.fromkeys(stage.name for stage in stages))
        strategy = STRATEGIES[mission_type]
        required_capabilities = {
            str(item)
            for item in (mission.get("mission_requirements") or {}).get(
                "required_capabilities", ()
            )
        }
        return ExecutionPlan(
            mission_type=mission_type,
            strategy=strategy,
            stages=stages,
            confidence=1.0 if stages else 0.0,
            reasoning=(
                f"{strategy} strategy was selected from persisted mission classification and "
                f"{len(stages)} compiled runtime step(s): {', '.join(stage_names) or 'none'}."
            ),
            research_explicit=bool(
                required_capabilities & {"research.search", "research.fetch_url"}
            ),
        )

    def validate(
        self,
        plan: ExecutionPlan | Mapping[str, Any],
        executed_steps: Sequence[Mapping[str, Any]],
        *,
        require_complete: bool = False,
    ) -> ExecutionPlanValidation:
        contract = plan if isinstance(plan, ExecutionPlan) else ExecutionPlan.from_dict(plan)
        planned = list(contract.stages)
        failures: list[dict[str, Any]] = []
        completed = [
            step
            for step in executed_steps
            if str(step.get("status") or "") in {"complete", "completed"}
        ]
        executed_ids = [
            str(step.get("execution_stage_id") or step.get("step_id") or "")
            for step in completed
        ]
        planned_ids = [stage.stage_id for stage in planned]

        if executed_ids != planned_ids[: len(executed_ids)]:
            failures.append(
                self._failure(
                    "EXECUTION_STAGE_ORDER_VIOLATION",
                    "Executed runtime-step order does not match the persisted ExecutionPlan.",
                    planned_step_ids=planned_ids,
                    executed_step_ids=executed_ids,
                )
            )

        stage_by_step = {stage.stage_id: stage for stage in planned}
        for step in completed:
            step_id = str(step.get("step_id") or "")
            execution_stage_id = str(step.get("execution_stage_id") or step_id)
            stage = stage_by_step.get(execution_stage_id)
            if stage is None:
                failures.append(
                    self._failure(
                        "UNPLANNED_EXECUTION_STAGE",
                        f"Runtime step {step_id or 'unknown'} executed outside the ExecutionPlan.",
                        step_id=step_id,
                    )
                )
                continue
            capability_id = str(step.get("capability_id") or step.get("step_type") or "")
            if capability_id != stage.capability_id:
                failures.append(
                    self._failure(
                        "EXECUTION_STAGE_CAPABILITY_MISMATCH",
                        f"Runtime step {step_id} executed {capability_id} instead of {stage.capability_id}.",
                        step_id=step_id,
                    )
                )

        failures.extend(self._strategy_failures(contract))
        if require_complete and len(completed) != len(planned):
            failures.append(
                self._failure(
                    "EXECUTION_PLAN_INCOMPLETE",
                    "Not every stage in the ExecutionPlan completed.",
                    completed_step_ids=executed_ids,
                    remaining_step_ids=planned_ids[len(completed) :],
                )
            )

        completed_ids = tuple(planned_ids[: len(completed)]) if not failures else tuple(executed_ids)
        return ExecutionPlanValidation(
            ok=not failures,
            failures=tuple(failures),
            completed_stage_ids=tuple(
                stage.stage_id for stage in planned if stage.stage_id in completed_ids
            ),
            remaining_stage_ids=tuple(
                stage.stage_id for stage in planned if stage.stage_id not in completed_ids
            ),
        )

    def validate_next(
        self,
        plan: ExecutionPlan | Mapping[str, Any],
        completed_steps: Sequence[Mapping[str, Any]],
        next_step: Mapping[str, Any],
    ) -> ExecutionPlanValidation:
        contract = plan if isinstance(plan, ExecutionPlan) else ExecutionPlan.from_dict(plan)
        completed = [
            step
            for step in completed_steps
            if str(step.get("status") or "") in {"complete", "completed"}
        ]
        validation = self.validate(contract, completed)
        failures = list(validation.failures)
        next_index = len(completed)
        next_step_id = str(next_step.get("step_id") or "")
        next_stage_id = str(next_step.get("execution_stage_id") or next_step_id)
        if next_index >= len(contract.stages):
            failures.append(
                self._failure(
                    "UNPLANNED_EXECUTION_STAGE",
                    f"Runtime step {next_step_id or 'unknown'} has no remaining planned stage.",
                    step_id=next_step_id,
                )
            )
        else:
            planned_stage = contract.stages[next_index]
            capability_id = str(next_step.get("capability_id") or next_step.get("step_type") or "")
            if (
                next_stage_id != planned_stage.stage_id
                or capability_id != planned_stage.capability_id
            ):
                failures.append(
                    self._failure(
                        "EXECUTION_STAGE_ORDER_VIOLATION",
                        f"Runtime step {next_step_id or 'unknown'} does not match the next planned stage.",
                        expected_step_id=planned_stage.runtime_step_id,
                        expected_capability_id=planned_stage.capability_id,
                        actual_capability_id=capability_id,
                    )
                )
        return ExecutionPlanValidation(
            ok=not failures,
            failures=tuple(failures),
            completed_stage_ids=validation.completed_stage_ids,
            remaining_stage_ids=validation.remaining_stage_ids,
        )

    @staticmethod
    def _mission_type(
        mission: Mapping[str, Any],
        runtime_steps: Sequence[Mapping[str, Any]],
    ) -> str:
        raw_type = str(mission.get("mission_type") or "general").upper()
        goal = str(mission.get("user_goal") or "").casefold()
        capabilities = {
            str(step.get("capability_id") or "") for step in runtime_steps
        }
        if any(term in goal for term in ("document", "resume", "cover letter", "application tracker")):
            return "DOCUMENT"
        if raw_type in {"DOCUMENT", "AUTOMATION", "LOCAL_WORKFLOW"}:
            return raw_type
        if raw_type == "DEVELOPMENT":
            return "DEVELOPMENT"
        if raw_type in {"RESEARCH", "BUSINESS_DEVELOPMENT", "MARKETING_MEDIA", "TRADING"}:
            return "RESEARCH" if any(item.startswith("research.") for item in capabilities) else "GENERAL"
        remote = any(
            str(step.get("runtime") or "") in {"openrouter", "internet_intelligence", "browser"}
            for step in runtime_steps
        )
        return "GENERAL" if remote else "LOCAL_WORKFLOW"

    @staticmethod
    def _stage_name(
        step: Mapping[str, Any],
        mission_type: str,
        previous_steps: Sequence[Mapping[str, Any]],
    ) -> str:
        capability = str(step.get("capability_id") or "")
        step_type = str(step.get("step_type") or "")
        if capability.startswith("repository.") or (
            step_type == "shell_command"
            and str((step.get("inputs") or {}).get("command") or "").startswith("git ")
        ):
            return "repository.discovery"
        if capability.startswith("research.") or step_type.startswith("research_"):
            return "research.search"
        if capability == "test.run":
            return "testing"
        if capability.startswith("coding."):
            return "coding"
        if capability == "judge.verify" or step_type == "judge":
            return "judge"
        if step_type == "model_call":
            researched = any(
                str(previous.get("capability_id") or "").startswith("research.")
                for previous in previous_steps
            )
            return "analysis" if researched or mission_type == "DOCUMENT" else "planner"
        if mission_type == "DOCUMENT" and step_type == "file_read":
            return "document.import"
        if mission_type == "DOCUMENT" and step_type in {"file_create", "file_update"}:
            return "document.output"
        if step_type.startswith("memory_"):
            return "mission.memory"
        if mission_type == "AUTOMATION" and (
            "approval" in step_type or bool(step.get("approval_required"))
        ):
            return "authority"
        if mission_type == "AUTOMATION":
            return "scheduler" if str(step.get("seat") or "") == "Automation Lab" else "runtime"
        if step_type in {"file_read", "directory_list"}:
            return "workspace.discovery"
        return "runtime"

    @staticmethod
    def _strategy_failures(plan: ExecutionPlan) -> list[dict[str, Any]]:
        names = [stage.name for stage in plan.stages]
        failures: list[dict[str, Any]] = []
        if plan.mission_type == "DEVELOPMENT" and "research.search" in names:
            research_index = names.index("research.search")
            repository_index = names.index("repository.discovery") if "repository.discovery" in names else None
            if repository_index is None or research_index < repository_index:
                failures.append(
                    ExecutionPlanner._failure(
                        "DEVELOPMENT_RESEARCH_BEFORE_REPOSITORY",
                        "Development execution cannot begin public research before repository discovery.",
                    )
                )
        if plan.mission_type == "RESEARCH" and "repository.discovery" in names:
            failures.append(
                ExecutionPlanner._failure(
                    "RESEARCH_REPOSITORY_DISCOVERY_FORBIDDEN",
                    "Research strategy cannot execute repository discovery.",
                )
            )
        if (
            plan.mission_type == "DOCUMENT"
            and "research.search" in names
            and not plan.research_explicit
        ):
            failures.append(
                ExecutionPlanner._failure(
                    "DOCUMENT_RESEARCH_NOT_REQUESTED",
                    "Document strategy cannot execute public research unless mission requirements request it.",
                )
            )
        if plan.mission_type == "AUTOMATION" and "research.search" in names:
            failures.append(
                ExecutionPlanner._failure(
                    "AUTOMATION_RESEARCH_FORBIDDEN",
                    "Automation strategy cannot execute public research.",
                )
            )
        return failures

    @staticmethod
    def _failure(code: str, message: str, **details: Any) -> dict[str, Any]:
        return {"code": code, "message": message, **details}


__all__ = ["ExecutionPlanner", "STRATEGIES"]
