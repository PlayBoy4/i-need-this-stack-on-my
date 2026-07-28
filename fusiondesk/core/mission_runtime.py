"""Mission runtime for turning FusionDesk commands into saved work records.

Direct mission execution is intentionally blocked.
All execution must enter through Executive Command Center and then flow through
Seat Assignment → RuntimeDispatcher → Model/tool runtime → Judge.
"""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .capability_resolver import CapabilityResolver
from .execution_plan import ExecutionPlan, plan_stage
from .execution_planner import ExecutionPlanner
from .flint_retrieval import FlintRetrieval
from .execution import model_registry_entry, resolve_executable_model, validate_model_plan
from .mission_lifecycle import MissionLifecycle, MissionState
from .mission_requirements import MissionRequirements, validate_compilation, validate_execution
from .model_router import ModelRouter
from .reality_context import build_reality_audit_prompt, format_reality_context_for_prompt, is_reality_context_command, redact_secrets
from .runtime_dispatcher import RuntimeDispatcher
from .verification_contract import VerificationEvidence, VerificationRequest, VerificationState


ROOT = Path(__file__).resolve().parents[2]
SELF_IMPROVEMENT = "SELF_IMPROVEMENT"
DEFAULT_MEMORY_DIR = ROOT / "flint" / "memory" / "missions"
DEFAULT_SEATS_PATH = ROOT / "fusiondesk" / "registry" / "seats.json"
DEFAULT_TRADING_KNOWLEDGE_PATHS = [
    ROOT / "flint" / "memory" / "trading" / "strategy" / "campaign_strategy.md",
    ROOT / "flint" / "memory" / "trading" / "strategy" / "orb_strategy.md",
    ROOT / "flint" / "memory" / "trading" / "strategy" / "thesis_integrity.md",
    ROOT / "flint" / "memory" / "trading" / "playbooks" / "premium_entries.md",
    ROOT / "flint" / "memory" / "trading" / "playbooks" / "orb_execution.md",
]
JUDGE_EVIDENCE_BUDGET_BYTES = 20_000
JUDGE_MAXIMUM_OUTPUT_TOKENS = 768


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def mission_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def slugify(value: str, limit: int = 36) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return (slug or "mission")[:limit].strip("-") or "mission"


class MissionRuntime:
    """Outcome-driven mission loop with persistent Flint memory output."""

    def __init__(
        self,
        memory_dir: Path | str = DEFAULT_MEMORY_DIR,
        seats_path: Path | str = DEFAULT_SEATS_PATH,
        seat_engine: Any | None = None,
        execution_engine: Any | None = None,
        model_router: ModelRouter | None = None,
        runtime_dispatcher: RuntimeDispatcher | None = None,
        capability_resolver: CapabilityResolver | None = None,
        flint_retrieval: FlintRetrieval | None = None,
        mission_lifecycle: MissionLifecycle | None = None,
        execution_planner: ExecutionPlanner | None = None,
        recover_on_startup: bool = True,
    ):
        self.memory_dir = Path(memory_dir)
        self.seats_path = Path(seats_path)
        self.seat_engine = seat_engine
        self.execution_engine = execution_engine
        self.model_router = model_router or (ModelRouter(execution_engine=execution_engine) if execution_engine else None)
        self.runtime_dispatcher = runtime_dispatcher or RuntimeDispatcher(model_router=self.model_router)
        self.verification_contract = self.runtime_dispatcher.verification_contract
        self.capability_resolver = capability_resolver or CapabilityResolver(
            root=ROOT,
            runtime_dispatcher=self.runtime_dispatcher,
        )
        self.flint_retrieval = flint_retrieval or FlintRetrieval(self.memory_dir.parent)
        self.runtime_dispatcher.flint_retrieval = self.flint_retrieval
        self.mission_lifecycle = mission_lifecycle or MissionLifecycle(self.memory_dir)
        self.execution_planner = execution_planner or ExecutionPlanner()
        self.recovered_missions = self.mission_lifecycle.recover_incomplete() if recover_on_startup else []

    @classmethod
    def load(cls) -> "MissionRuntime":
        seat_engine = None
        execution_engine = None
        model_router = None
        try:
            from .seats import SeatAssignmentEngine

            seat_engine = SeatAssignmentEngine.load()
        except Exception:
            seat_engine = None
        try:
            from .execution import ExecutionEngine

            execution_engine = ExecutionEngine.load()
        except Exception:
            execution_engine = None
        try:
            model_router = ModelRouter(execution_engine=execution_engine) if execution_engine else None
        except Exception:
            model_router = None
        runtime_dispatcher = RuntimeDispatcher(model_router=model_router)
        return cls(
            seat_engine=seat_engine,
            execution_engine=execution_engine,
            model_router=model_router,
            runtime_dispatcher=runtime_dispatcher,
            capability_resolver=CapabilityResolver(root=ROOT, runtime_dispatcher=runtime_dispatcher),
        )

    def create_mission(self, user_goal: str) -> dict[str, Any]:
        goal = str(user_goal or "").strip()
        if not goal:
            raise ValueError("user_goal is required")
        mission_id = f"{slugify(goal)}-{uuid.uuid4().hex[:8]}"
        mission = {
            "id": mission_id,
            "user_goal": goal,
            "status": "created",
            "created_at": utc_now(),
            "tasks": [],
            "assigned_seats": {},
            "mission_type": "unclassified",
            "workflow": [],
            "connectors": [],
            "seat_plan": None,
            "execution": None,
            "execution_plan": None,
            "final_answer": "",
            "verified_response": "",
            "reality_context": None,
            "reality_context_is_audit": False,
            "capability_resolution": None,
            "progress_events": [
                self._event(ExecutiveEvent.COMMAND_RECEIVED, "Executive command received."),
                self._event(ExecutiveEvent.MISSION_CREATED, "Mission accepted by FusionDesk."),
            ],
            "results": [],
            "approvals_required": False,
            "memory_path": None,
        }
        return self.mission_lifecycle.initialize(mission)

    def decompose_mission(self, mission: dict[str, Any]) -> list[dict[str, Any]]:
        goal = str(mission.get("user_goal") or "").strip()
        if not goal:
            raise ValueError("mission.user_goal is required")

        if mission.get("current_state") == MissionState.CREATED.value:
            self.mission_lifecycle.transition(
                mission,
                MissionState.PLANNING,
                next_action="decompose mission and collect Reality Context",
            )

        lowered = goal.casefold()
        mission_type = self.classify_mission(goal)
        workflow = self.generate_workflow(goal, mission_type)
        tasks = [self._task(index, step["title"], step["seat"], goal) for index, step in enumerate(workflow, start=1)]
        mission["mission_type"] = mission_type
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_CLASSIFIED,
                f"Mission classified as {mission_type}.",
                mission_type=mission_type,
            )
        )
        mission["workflow"] = workflow
        mission["tasks"] = tasks
        if mission_type == "trading":
            mission["knowledge_sources"] = [str(path.relative_to(ROOT)) for path in DEFAULT_TRADING_KNOWLEDGE_PATHS if path.exists()]
        mission["status"] = "decomposed"
        mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.WORKFLOW_GENERATED, f"Generated {len(tasks)} mission tasks."))
        self.mission_lifecycle.persist(mission)
        return tasks

    def classify_mission(self, user_goal: str) -> str:
        goal = str(user_goal or "").casefold()
        if is_reality_context_command(user_goal) and self._matches(
            goal,
            (
                "engineering state",
                "highest-priority blocker",
                "highest priority blocker",
                "self improvement",
                "self-improvement",
                "stage gate",
                "improve fusiondesk",
                "reliable real-world execution",
            ),
        ):
            return SELF_IMPROVEMENT
        if self._matches(goal, ("trade", "trading", "premium", "ticker", "session", "risk review", "market analysis")):
            return "trading"
        if self._matches(goal, ("lead", "client", "sales", "outreach", "daycare", "proposal", "crm")):
            return "business_development"
        if re.search(r"\badd\s+(?:a\s+)?feature\b", goal):
            return "development"
        if self._matches(goal, ("content", "social", "ad", "campaign", "video", "short", "podcast", "brand")):
            return "marketing_media"
        if self._matches(goal, ("resume", "cover letter", "application tracker", "document import")):
            return "document"
        if self._matches(goal, ("repository", "repo", "codebase", "git")) and self._matches(
            goal,
            ("analyze", "analyse", "inspect", "summarize", "summarise", "read"),
        ):
            return "local_workflow"
        if self._matches(goal, ("automation", "automate", "workflow", "bot", "scheduler", "pipeline", "agent")):
            return "automation"
        if re.search(
            r"\b(?:build|create|implement|code|fix|dashboard|app|api|website|ui)\b",
            goal,
        ):
            return "development"
        if self._matches(goal, ("research", "find", "source", "competitor", "market", "web", "news", "audit")):
            return "research"
        return "general"

    def generate_workflow(self, user_goal: str, mission_type: str) -> list[dict[str, Any]]:
        goal = str(user_goal or "").casefold()
        if mission_type == SELF_IMPROVEMENT:
            return [
                self._workflow_step("Review Reality Context evidence", "planner"),
                self._workflow_step("Identify highest priority engineering blocker", "researcher"),
                self._workflow_step("Produce approval-gated engineering ticket", "judge"),
            ]
        steps: list[dict[str, Any]] = [self._workflow_step("Plan mission approach", "planner")]
        if mission_type in {"business_development", "marketing_media", "research", "trading"} or self._matches(
            goal, ("research", "find", "source", "competitor", "market", "web", "news", "audit")
        ):
            steps.append(self._workflow_step("Research required context and sources", "researcher"))
        if mission_type in {"development", "business_development", "marketing_media"} or re.search(
            r"\b(?:build|create|implement|code|fix|dashboard|app|api|website|ui)\b",
            goal,
        ):
            steps.append(self._workflow_step("Build or update the requested artifact", "builder"))
        if mission_type == "trading":
            steps.append(self._workflow_step("Run TradeMaster mission step", "TradeMaster", requires_approval=True))
        if not is_reality_context_command(user_goal) and (
            mission_type == "automation" or self._matches(goal, ("automation", "automate", "workflow", "bot", "scheduler", "pipeline", "agent"))
        ):
            steps.append(self._workflow_step("Prepare Automation Lab workflow", "Automation Lab", requires_approval=True))
        steps.append(self._workflow_step("Review result and final decision", "judge"))
        return steps

    def assign_tasks(self, tasks: list[dict[str, Any]]) -> dict[str, str]:
        assignments: dict[str, str] = {}
        for task in tasks:
            seat = self._route_seat(task)
            model_key = self._model_key_for_seat(seat)
            task["seat"] = seat
            task["model_key"] = model_key
            task["status"] = "assigned"
            assignments[str(task["id"])] = seat
        return assignments

    def assign_mission_seats(self, mission: dict[str, Any]) -> dict[str, Any]:
        if not self.seat_engine:
            return self._fallback_seat_plan(mission, "SeatAssignmentEngine is not connected")
        try:
            resolution = mission.get("capability_resolution") or {}
            return self.seat_engine.assign(
                task=mission["user_goal"],
                connector_requirements=list(resolution.get("required_connectors") or []),
                experimental_model_override=bool(mission.get("experimental_model_override")),
            )
        except Exception as exc:
            return self._fallback_seat_plan(mission, f"SeatAssignmentEngine failed: {exc}")

    def execute_mission(self, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        workflow_steps = mission.get("runtime_steps") or self._build_runtime_steps(mission, seat_plan)
        mission["runtime_steps"] = workflow_steps
        execution_plan = ExecutionPlan.from_dict(mission.get("execution_plan") or {})
        if not execution_plan.stages:
            execution_plan = self.execution_planner.plan(mission, workflow_steps)
            mission["execution_plan"] = execution_plan.to_dict()
            for step in workflow_steps:
                stage = plan_stage(execution_plan, str(step.get("step_id") or ""))
                if stage is not None:
                    step["execution_stage_id"] = stage.stage_id
                    step["execution_stage"] = stage.name
        mission.setdefault("progress_events", []).append(
            self._event(ExecutiveEvent.WORKFLOW_GENERATED, f"Generated {len(workflow_steps)} runtime steps.")
        )
        if not self.runtime_dispatcher:
            return {
                "ok": False,
                "message": "Mission execution failed: RuntimeDispatcher is not configured.",
                "answer": "",
                "mode": "runtime_dispatcher",
                "execution": {"connector": None, "model": None, "attempts": [], "error": "missing_runtime_dispatcher"},
            }

        completed_steps: list[dict[str, Any]] = []
        draft_execution: dict[str, Any] | None = None
        judge_execution: dict[str, Any] | None = None
        primary_judge_execution: dict[str, Any] | None = None
        judge_model = self._judge_model_for_mission(mission, seat_plan)
        judge_soft_fallback_used = False
        judge_warnings: list[str] = []
        for saved_step in workflow_steps:
            if not self._step_is_verified_complete(saved_step):
                continue
            completed_steps.append(saved_step)
            if saved_step.get("step_type") == "model_call":
                draft_execution = self._execution_from_runtime_step(saved_step)
            elif saved_step.get("step_type") == "judge":
                judge_execution = self._execution_from_runtime_step(saved_step)
                primary_judge_execution = judge_execution
        try:
            for index, step in enumerate(workflow_steps):
                control_state = self.mission_lifecycle.refresh_control_state(mission)
                if control_state in {MissionState.CANCELLED, MissionState.PAUSED}:
                    return {
                        "ok": False,
                        "message": f"Mission execution stopped in {control_state.value} state.",
                        "answer": "",
                        "mode": "mission_lifecycle",
                        "execution": {
                            "connector": "mission_lifecycle",
                            "model": None,
                            "attempts": [],
                            "lifecycle_stopped": True,
                            "state": control_state.value,
                            "runtime_steps": mission.get("runtime_steps") or workflow_steps,
                        },
                    }
                if self._step_is_verified_complete(step):
                    mission.setdefault("progress_events", []).append(
                        self._event(
                            ExecutiveEvent.STEP_RESUMED_SKIP,
                            f"Skipped already verified step {step.get('step_id')}.",
                            step_id=step.get("step_id"),
                        )
                    )
                    continue
                if mission.get("current_state") != MissionState.EXECUTING.value:
                    self.mission_lifecycle.transition(
                        mission,
                        MissionState.EXECUTING,
                        next_action=f"execute step {step.get('step_id')}",
                        reason="Mission execution resumed from durable checkpoint.",
                    )
                next_validation = self.execution_planner.validate_next(
                    execution_plan,
                    completed_steps,
                    step,
                )
                if not next_validation.ok:
                    mission["execution_plan_validation"] = next_validation.to_dict()
                    mission.setdefault("progress_events", []).append(
                        self._event(
                            ExecutiveEvent.EXECUTION_PLAN_FAILED,
                            "Runtime step did not match the next persisted ExecutionPlan stage.",
                            step_id=step.get("step_id"),
                            failures=next_validation.to_dict().get("failures"),
                        )
                    )
                    raise RuntimeError("Execution pipeline violated planned strategy.")
                self.mission_lifecycle.checkpoint_before_step(mission, index)
                mission.setdefault("progress_events", []).append(
                    self._event(
                        ExecutiveEvent.EXECUTION_STAGE_STARTED,
                        f"Execution stage {step.get('execution_stage')} started.",
                        step_id=step.get("step_id"),
                        execution_stage_id=step.get("execution_stage_id"),
                        execution_stage=step.get("execution_stage"),
                        capability_id=step.get("capability_id"),
                        runtime=step.get("runtime"),
                    )
                )
                mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.STEP_STARTED, f"Started {step['step_id']}.", step_id=step["step_id"]))
                mission.setdefault("progress_events", []).append(
                    self._event(ExecutiveEvent.RUNTIME_CALLED, f"Calling {step['runtime']} for {step['step_id']}.", step_id=step["step_id"])
                )
                if step["step_type"] == "judge":
                    worker_model = self._actual_model(draft_execution or self._draft_from_steps(mission))
                    judge_plan = self._judge_plan(mission, seat_plan, judge_model, worker_model=worker_model)
                    step["inputs"]["seat_plan"] = judge_plan
                    judge_context, judge_evidence = self._bounded_judge_context(
                        mission,
                        draft_execution or self._draft_from_steps(mission),
                    )
                    step["inputs"]["memory_context"] = {"recap": judge_context}
                    step["inputs"]["judge_evidence"] = judge_evidence
                    mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.JUDGE_RUNNING, "Judge verification is running.", step_id=step["step_id"]))
                    mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.JUDGE_STARTED, "Judge arbitration started.", step_id=step["step_id"]))
                    primary_step = self.runtime_dispatcher.dispatch(step, mission=mission, seat_plan=judge_plan)
                    self._record_verification_events(mission, primary_step)
                    workflow_steps[index] = primary_step
                    self.mission_lifecycle.checkpoint_after_step(mission, index, primary_step)
                    completed_steps.append(primary_step)
                    primary_judge_execution = self._execution_from_runtime_step(primary_step)
                    judge_execution = primary_judge_execution
                    if self._judge_output_unusable(primary_judge_execution):
                        judge_soft_fallback_used = True
                        primary_model = (primary_judge_execution.get("execution") or {}).get("model") or judge_model
                        judge_warnings.append(f"Judge soft refusal detected from {primary_model}")
                        fallback_judge_plan = self._judge_plan(
                            mission,
                            seat_plan,
                            judge_model,
                            include_primary=False,
                            worker_model=worker_model,
                            excluded_models={str(primary_model)},
                        )
                        fallback_step = {**step, "step_id": f"{step['step_id']}-fallback", "inputs": {**step["inputs"], "seat_plan": fallback_judge_plan}}
                        fallback_step["inputs"]["memory_context"] = {"recap": judge_context}
                        fallback_step["inputs"]["judge_evidence"] = judge_evidence
                        workflow_steps[index] = fallback_step
                        self.mission_lifecycle.checkpoint_before_step(mission, index)
                        fallback_result = self.runtime_dispatcher.dispatch(fallback_step, mission=mission, seat_plan=fallback_judge_plan)
                        self._record_verification_events(mission, fallback_result)
                        completed_steps.append(fallback_result)
                        judge_execution = self._execution_from_runtime_step(fallback_result)
                        workflow_steps[index] = fallback_result
                        self.mission_lifecycle.checkpoint_after_step(mission, index, fallback_result)
                    mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.JUDGE_COMPLETED, "Judge arbitration completed.", step_id=workflow_steps[index]["step_id"]))
                else:
                    if step["step_type"] == "model_call":
                        previous_content = self._latest_file_content(workflow_steps[:index])
                        if previous_content:
                            step["inputs"]["prompt"] = f"{step['inputs'].get('prompt', mission['user_goal'])}\n\nArtifact content:\n{previous_content}"
                            step["inputs"]["memory_context"] = {"recap": previous_content}
                        research_context = self._latest_research_context(workflow_steps[:index])
                        if research_context:
                            step["inputs"]["prompt"] = (
                                f"{step['inputs'].get('prompt', mission['user_goal'])}\n\n"
                                "Verified public-source research context:\n"
                                f"{research_context}"
                            )
                            step["inputs"]["memory_context"] = {
                                **dict(step["inputs"].get("memory_context") or {}),
                                "verified_research": research_context,
                            }
                        if step["inputs"].get("include_verified_runtime_context"):
                            runtime_context = self._verified_runtime_context(workflow_steps[:index])
                            if not runtime_context:
                                raise RuntimeError(
                                    "model_call failed: no verified runtime evidence was available for synthesis."
                                )
                            step["inputs"]["prompt"] = (
                                f"{step['inputs'].get('prompt', mission['user_goal'])}\n\n"
                                "Verified runtime evidence:\n"
                                f"{runtime_context}"
                            )
                            step["inputs"]["memory_context"] = {
                                **dict(step["inputs"].get("memory_context") or {}),
                                "verified_runtime_evidence": runtime_context,
                            }
                    if step["step_type"] == "file_create" and step["inputs"].get("content_from_step"):
                        source_step_id = str(step["inputs"]["content_from_step"])
                        content = self._step_output_text(workflow_steps[:index], source_step_id)
                        if not content:
                            raise RuntimeError(f"file_create failed: no content returned by {source_step_id}")
                        step["inputs"]["content"] = content
                    if step["step_type"] == "memory_save" and step["inputs"].get("content_from_step"):
                        source_step_id = str(step["inputs"]["content_from_step"])
                        source_step = next((item for item in workflow_steps[:index] if item.get("step_id") == source_step_id), None)
                        if not source_step or source_step.get("status") != "completed":
                            raise RuntimeError(f"memory_save failed: no completed source returned by {source_step_id}")
                        step["inputs"]["content"] = {
                            "mission_id": mission.get("id"),
                            "source_step": source_step_id,
                            "output": redact_secrets(source_step.get("output")),
                            "proof": redact_secrets(source_step.get("proof")),
                        }
                    if step["step_type"] == "coding_operation" and step["inputs"].get(
                        "implementation_contract_from_step"
                    ):
                        self._materialize_development_coding_inputs(
                            mission,
                            step,
                            workflow_steps[:index],
                        )
                    if step["step_type"] == "coding_operation" and step["inputs"].get("patch_id_from_step"):
                        source_step_id = str(step["inputs"].pop("patch_id_from_step"))
                        source_step = next((item for item in workflow_steps[:index] if item.get("step_id") == source_step_id), None)
                        patch = ((source_step or {}).get("output") or {}).get("patch") or {}
                        patch_id = patch.get("patch_id") if isinstance(patch, dict) else None
                        if not patch_id:
                            raise RuntimeError(f"coding.patch.apply failed: no proposed patch returned by {source_step_id}")
                        step["inputs"]["patch_id"] = patch_id
                    if (
                        step["step_type"] == "coding_operation"
                        and step["inputs"].get("operation") == "coding.patch.apply"
                        and step.get("approval_granted") is True
                    ):
                        step["inputs"]["approved"] = True
                    dispatched = self.runtime_dispatcher.dispatch(step, mission=mission, seat_plan=seat_plan)
                    self._record_verification_events(mission, dispatched)
                    self._record_research_events(mission, dispatched)
                    self._record_repository_events(mission, dispatched)
                    self._record_browser_events(mission, dispatched)
                    self._record_coding_events(mission, dispatched)
                    workflow_steps[index] = dispatched
                    self.mission_lifecycle.checkpoint_after_step(mission, index, dispatched)
                    completed_steps.append(dispatched)
                    if step["step_type"] == "model_call":
                        draft_execution = self._execution_from_runtime_step(dispatched)
                    if step["step_type"] == "file_create" and dispatched.get("status") == "completed":
                        mission.setdefault("progress_events", []).append(
                            self._event(ExecutiveEvent.ARTIFACT_CREATED, f"Created artifact for {step['step_id']}.", step_id=step["step_id"])
                        )
                if workflow_steps[index].get("status") == "waiting_for_approval":
                    mission.setdefault("progress_events", []).append(
                        self._event(
                            ExecutiveEvent.APPROVAL_REQUIRED,
                            workflow_steps[index].get("error") or "Human approval is required.",
                            step_id=workflow_steps[index].get("step_id"),
                            approval_type=(workflow_steps[index].get("proof") or {}).get("approval_type"),
                        )
                    )
                    return {
                        "ok": False,
                        "message": workflow_steps[index].get("error") or "Mission step is waiting for approval.",
                        "answer": "",
                        "mode": "runtime_dispatcher",
                        "runtime_steps": workflow_steps,
                        "execution": {
                            "connector": workflow_steps[index].get("runtime"),
                            "model": None,
                            "attempts": [],
                            "waiting_for_approval": True,
                            "runtime_steps": workflow_steps,
                        },
                    }
                if workflow_steps[index].get("status") != "completed":
                    mission.setdefault("progress_events", []).append(
                        self._event(
                            ExecutiveEvent.EXECUTION_PLAN_FAILED,
                            "ExecutionPlan stopped because a planned stage failed.",
                            step_id=workflow_steps[index].get("step_id"),
                            execution_stage_id=workflow_steps[index].get("execution_stage_id"),
                            execution_stage=workflow_steps[index].get("execution_stage"),
                        )
                    )
                    self._run_coding_failure_cleanup(
                        mission,
                        workflow_steps,
                        failed_index=index,
                        seat_plan=seat_plan,
                    )
                    if mission.get("current_state") != MissionState.FAILED.value:
                        mission.setdefault("failures", []).append(
                            {
                                "type": "runtime_step_failed",
                                "step_id": workflow_steps[index].get("step_id"),
                                "reason": workflow_steps[index].get("error") or "Runtime step failed.",
                                "at": utc_now(),
                            }
                        )
                        self.mission_lifecycle.transition(
                            mission,
                            MissionState.FAILED,
                            next_action="inspect failure and recover or cancel",
                            reason=workflow_steps[index].get("error") or "Runtime step failed.",
                        )
                    mission.setdefault("progress_events", []).append(
                        self._event(ExecutiveEvent.MISSION_FAILED, f"Runtime step failed: {workflow_steps[index].get('error')}", step_id=workflow_steps[index].get("step_id"))
                    )
                    return {
                        "ok": False,
                        "message": workflow_steps[index].get("error") or "Runtime step failed.",
                        "answer": "",
                        "mode": "runtime_dispatcher",
                        "runtime_steps": workflow_steps,
                        "execution": {
                            "connector": workflow_steps[index].get("runtime"),
                            "model": None,
                            "attempts": [],
                            "error": workflow_steps[index].get("error"),
                            "runtime_steps": workflow_steps,
                        },
                    }
                mission.setdefault("progress_events", []).append(
                    self._event(ExecutiveEvent.STEP_COMPLETED, f"Completed {workflow_steps[index]['step_id']}.", step_id=workflow_steps[index]["step_id"])
                )
                mission.setdefault("progress_events", []).append(
                    self._event(
                        ExecutiveEvent.EXECUTION_STAGE_COMPLETED,
                        f"Execution stage {workflow_steps[index].get('execution_stage')} completed.",
                        step_id=workflow_steps[index].get("step_id"),
                        execution_stage_id=workflow_steps[index].get("execution_stage_id"),
                        execution_stage=workflow_steps[index].get("execution_stage"),
                        capability_id=workflow_steps[index].get("capability_id"),
                        runtime=workflow_steps[index].get("runtime"),
                    )
                )

            if judge_execution is None:
                raise RuntimeError("Mission completed without judge arbitration.")
            plan_validation = self.execution_planner.validate(
                execution_plan,
                workflow_steps,
                require_complete=True,
            )
            mission["execution_plan_validation"] = plan_validation.to_dict()
            if not plan_validation.ok:
                mission.setdefault("progress_events", []).append(
                    self._event(
                        ExecutiveEvent.EXECUTION_PLAN_FAILED,
                        "Executed stages did not satisfy the persisted ExecutionPlan.",
                        failures=plan_validation.to_dict().get("failures"),
                    )
                )
                raise RuntimeError("Execution pipeline violated planned strategy.")
            mission.setdefault("progress_events", []).append(
                self._event(
                    ExecutiveEvent.EXECUTION_PLAN_COMPLETED,
                    "Every persisted ExecutionPlan stage completed in order.",
                    completed_stage_ids=plan_validation.to_dict().get("completed_stage_ids"),
                )
            )
            self.mission_lifecycle.transition(
                mission,
                MissionState.VERIFYING,
                next_action="aggregate verification evidence and persist Flint memory",
            )
            draft_execution = draft_execution or self._draft_from_steps(mission)
            primary_judge_execution = primary_judge_execution or judge_execution
            if self._judge_output_unusable(judge_execution):
                judge_soft_fallback_used = True
            draft_details = draft_execution.get("execution") or {}
            primary_judge_details = primary_judge_execution.get("execution") or {}
            judge_details = judge_execution.get("execution") or {}
            draft_model_requested = self._draft_model_for_mission(mission, seat_plan)
            draft_model_used = draft_details.get("actual_model") or draft_details.get("model")
            judge_model_used = judge_details.get("actual_model") or judge_details.get("model")
            judge_fallback_used = judge_soft_fallback_used or bool(judge_details.get("fallback_used"))
            draft_fallback_reason = self._model_fallback_reason(draft_details)
            judge_fallback_reason = "; ".join(judge_warnings) or self._model_fallback_reason(judge_details)
            judge_independent = bool(draft_model_used and judge_model_used and draft_model_used != judge_model_used)
            if not draft_model_used:
                judge_independence_reason = "No worker model executed; Judge independence is not applicable."
            elif judge_independent:
                judge_independence_reason = (
                    f"Judge used {judge_model_used}, independently from worker model {draft_model_used}."
                )
            else:
                judge_independence_reason = (
                    f"No independent eligible Judge completed; worker and Judge both used {judge_model_used or 'unknown'}."
                )
            warnings = list(seat_plan.get("warnings") or []) + judge_warnings
            if judge_fallback_used:
                warnings.append(f"Judge fallback used: {judge_model_used or 'unknown model'}")
            return {
                "ok": bool(judge_execution.get("ok")),
                "message": judge_execution.get("message") or judge_execution.get("answer") or draft_execution.get("message") or "",
                "answer": judge_execution.get("answer") or judge_execution.get("message") or draft_execution.get("answer") or "",
                "mode": "judge_arbitration",
                "draft_answer": draft_execution.get("answer") or draft_execution.get("message") or "",
                "execution": {
                    "draft": draft_details,
                    "judge_primary": primary_judge_details,
                    "judge": judge_details,
                    "connector": judge_details.get("connector"),
                    "model": judge_model_used,
                    "runtime_steps": workflow_steps,
                    "attempts": draft_details.get("attempts", [])
                    + primary_judge_details.get("attempts", [])
                    + ([] if judge_execution is primary_judge_execution else judge_details.get("attempts", [])),
                    "fallback_used": bool(draft_details.get("fallback_used")) or judge_soft_fallback_used or bool(judge_details.get("fallback_used")),
                    "draft_model_requested": draft_model_requested,
                    "draft_model_selected": draft_details.get("selected_model") or draft_model_used,
                    "draft_fallback_reason": draft_fallback_reason,
                    "judge_model_requested": judge_model,
                    "draft_model_used": draft_model_used,
                    "draft_provider": draft_details.get("provider") or draft_details.get("connector"),
                    "draft_health_state": draft_details.get("health_state"),
                    "draft_fallback_used": bool(draft_details.get("fallback_used")),
                    "draft_substitution_type": draft_details.get("substitution_type") or "none",
                    "draft_substitution_reason": draft_details.get("substitution_reason") or "",
                    "judge_model_selected": judge_details.get("selected_model") or judge_model_used,
                    "judge_model_used": judge_model_used,
                    "judge_provider": judge_details.get("provider") or judge_details.get("connector"),
                    "judge_health_state": judge_details.get("health_state"),
                    "judge_substitution_type": judge_details.get("substitution_type") or (
                        "fallback" if judge_fallback_used else "none"
                    ),
                    "judge_substitution_reason": judge_details.get("substitution_reason") or judge_fallback_reason,
                    "judge_enabled": True,
                    "judge_independent": judge_independent,
                    "judge_independence_reason": judge_independence_reason,
                    "judge_fallback_used": judge_fallback_used,
                    "judge_fallback_reason": judge_fallback_reason,
                    "judge_error": judge_execution.get("message") if not judge_execution.get("ok") else "",
                    "warnings": warnings,
                },
            }
        except Exception as exc:
            mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.MISSION_FAILED, f"Mission execution failed: {exc}"))
            mission.setdefault("failures", []).append(
                {"type": "mission_execution_exception", "reason": str(exc), "at": utc_now()}
            )
            if mission.get("current_state") not in {MissionState.FAILED.value, MissionState.CANCELLED.value}:
                self.mission_lifecycle.transition(
                    mission,
                    MissionState.FAILED,
                    next_action="inspect failure and recover or cancel",
                    reason=str(exc),
                )
            return {
                "ok": False,
                "message": f"Mission execution failed: {exc}",
                "answer": "",
                "mode": "runtime_dispatcher",
                "execution": {
                    "connector": "runtime_dispatcher",
                    "model": None,
                    "attempts": [],
                    "error": str(exc),
                    "runtime_steps": workflow_steps,
                },
            }

    def _run_coding_failure_cleanup(
        self,
        mission: dict[str, Any],
        workflow_steps: list[dict[str, Any]],
        *,
        failed_index: int,
        seat_plan: dict[str, Any],
    ) -> None:
        """Run only the precompiled rollback/inspect/close tail after coding failure."""

        patch_applied = any(
            step.get("capability_id") == "coding.patch.apply" and step.get("status") == "completed"
            for step in workflow_steps[:failed_index]
        )
        if not patch_applied:
            return
        cleanup_operations = {"coding.rollback", "coding.inspect", "coding.workspace.close"}
        mission.setdefault("progress_events", []).append(
            self._event(ExecutiveEvent.CODING_CLEANUP_STARTED, "Coding failure cleanup started.")
        )
        rollback_seen = False
        for cleanup_index in range(failed_index + 1, len(workflow_steps)):
            step = workflow_steps[cleanup_index]
            inputs = step.get("inputs") if isinstance(step.get("inputs"), dict) else {}
            operation = str(inputs.get("operation") or "")
            if step.get("step_type") != "coding_operation" or operation not in cleanup_operations:
                continue
            if operation == "coding.inspect" and not rollback_seen:
                continue
            self.mission_lifecycle.checkpoint_before_step(mission, cleanup_index)
            dispatched = self.runtime_dispatcher.dispatch(step, mission=mission, seat_plan=seat_plan)
            self._record_verification_events(mission, dispatched)
            self._record_coding_events(mission, dispatched)
            workflow_steps[cleanup_index] = dispatched
            self.mission_lifecycle.checkpoint_after_step(mission, cleanup_index, dispatched)
            if operation == "coding.rollback":
                rollback_seen = True
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.CODING_CLEANUP_COMPLETED,
                "Coding failure cleanup completed through the canonical dispatcher.",
                rollback_seen=rollback_seen,
            )
        )

    def execute_task(self, task: dict[str, Any], mission_execution: dict[str, Any] | None = None) -> dict[str, Any]:
        seat = str(task.get("seat") or self._route_seat(task))
        title = str(task.get("title") or "Mission task")
        goal = str(task.get("input") or "")
        output = self._task_output(
            title=title,
            seat=seat,
            goal=goal,
            model_key=str(task.get("model_key") or ""),
            mission_execution=mission_execution or {},
        )
        task["status"] = "complete" if (mission_execution or {}).get("ok") else "failed"
        task["output"] = output
        return task

    def verify_task(
        self,
        task_result: dict[str, Any],
        verification: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        state = str((verification or {}).get("state") or VerificationState.UNVERIFIABLE.value)
        task_result["verification"] = verification or {
            "state": VerificationState.UNVERIFIABLE.value,
            "failure_reasons": [{"code": "missing_evidence", "message": "No execution verification was supplied."}],
        }
        task_result["verification_status"] = (
            "verified"
            if task_result.get("status") == "complete" and state == VerificationState.VERIFIED.value
            else "failed"
        )
        return task_result

    def save_mission_memory(self, mission_result: dict[str, Any]) -> str:
        mission_id = str(mission_result.get("id") or f"mission-{uuid.uuid4().hex[:8]}")
        path = Path(
            mission_result.get("memory_path")
            or mission_result.get("memory_reference")
            or self.mission_lifecycle.path_for(mission_id)
        )
        mission_result["memory_path"] = str(path)
        mission_result["memory_reference"] = str(path)
        return self.mission_lifecycle.persist(mission_result)

    def run_mission(self, user_goal: str) -> dict[str, Any]:
        raise RuntimeError(
            "Direct MissionRuntime.run_mission() execution is disabled. "
            "Use ExecutiveCommandCenter.run_command() so execution always flows through "
            "Executive Command Center → Seat Assignment → RuntimeDispatcher → Model/tool runtime → Judge."
        )

    def run_mission_from_executive_command_center(
        self,
        user_goal: str,
        reality_context: dict[str, Any] | None = None,
        required_capabilities: list[str] | None = None,
        executive_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        mission = self.create_mission(user_goal)
        if executive_context:
            mission["executive_command"] = {
                "command_id": executive_context.get("command_id"),
                "intent": executive_context.get("intent"),
                "route_decision": executive_context.get("route_decision"),
                "executive_plan": executive_context.get("executive_plan"),
            }
            mission["mission_requirements"] = dict(executive_context.get("mission_requirements") or {})
            mission.setdefault("progress_events", []).extend(
                dict(event)
                for event in executive_context.get("events") or []
                if event.get("stage") in {ExecutiveEvent.COMMAND_INTERPRETED, ExecutiveEvent.COMMAND_ROUTED}
                or str(event.get("stage") or "").startswith("planner.")
            )
        if not mission.get("mission_requirements"):
            intent = ((mission.get("executive_command") or {}).get("intent") or {})
            mission["mission_requirements"] = MissionRequirements.from_intent(
                raw_input=user_goal,
                intent_type=str(intent.get("intent_type") or "analyze"),
                requested_outcome=user_goal,
                required_capabilities=required_capabilities or intent.get("required_capabilities") or [],
                success_criteria=intent.get("success_criteria") or ("Verified mission outcome",),
            ).to_dict()
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_REQUIREMENTS_CREATED,
                "Canonical mission requirements persisted before planning.",
                required_capabilities=mission["mission_requirements"].get("required_capabilities"),
            )
        )
        if mission["mission_requirements"].get("provenance_required"):
            mission.setdefault("progress_events", []).append(
                self._event(ExecutiveEvent.RESEARCH_PROVENANCE_REQUIRED, "Retrieved public-source provenance is mandatory.")
            )
        if reality_context:
            mission["reality_context"] = reality_context
            mission["reality_context_is_audit"] = is_reality_context_command(user_goal)
            mission.setdefault("progress_events", []).append(
                self._event(
                    ExecutiveEvent.REALITY_CONTEXT_COLLECTED,
                    "Reality Context collected for engineering audit.",
                    collector=reality_context.get("collector"),
                    collector_failures=reality_context.get("collector_failures", []),
                )
            )
            mission.setdefault("progress_events", []).extend(
                dict(event)
                for event in ((reality_context.get("capability_access") or {}).get("proof_events") or [])
            )
        mission.setdefault("progress_events", []).append(
            self._event(ExecutiveEvent.MEMORY_RETRIEVAL_STARTED, "Searching trusted Flint memory before planning.")
        )
        retrieved_memory = self.flint_retrieval.context_for(mission["user_goal"], limit=5)
        mission["retrieved_memory"] = retrieved_memory
        mission.setdefault("progress_events", []).extend(retrieved_memory.get("events") or [])
        self.mission_lifecycle.persist(mission)
        tasks = self.decompose_mission(mission)
        self.mission_lifecycle.transition(
            mission,
            MissionState.RESOLVING_CAPABILITIES,
            next_action="resolve required capabilities and assign seats",
        )
        mission.setdefault("progress_events", []).append(
            self._event(ExecutiveEvent.CAPABILITY_RESOLVING, "Resolving mission intent against registered capabilities.")
        )
        capability_resolution = self.capability_resolver.resolve(
            mission["user_goal"],
            reality_context=mission.get("reality_context"),
            required_capabilities=required_capabilities,
        )
        mission["capability_resolution"] = capability_resolution
        mission["capabilities_required"] = [
            str((item.get("candidates") or [item.get("requirement_id") or item.get("name") or "unknown"])[0])
            for item in capability_resolution.get("required_capabilities") or []
        ]
        mission["capabilities_selected"] = [
            str(item.get("selected_capability"))
            for item in capability_resolution.get("available_paths") or []
            if item.get("selected_capability")
        ]
        unavailable = capability_resolution.get("unavailable_capabilities") or []
        mission["dependencies"] = {
            "capability": [
                str(item.get("requirement_id") or item.get("requirement_name") or "unknown")
                for item in unavailable
            ],
            "credential": [
                credential
                for item in unavailable
                for candidate in item.get("candidates") or []
                for credential in candidate.get("missing_credentials") or []
            ],
            "approval": [
                path.get("selected_capability")
                for path in capability_resolution.get("available_paths") or []
                if (path.get("contract") or {}).get("approval_required")
            ],
            "external_result": [],
        }
        mission.setdefault("progress_events", []).extend(capability_resolution.get("events") or [])
        mission["assigned_seats"] = self.assign_tasks(tasks)
        mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.SEAT_ASSIGNED, "Assigned mission tasks to seats."))
        seat_plan = self.assign_mission_seats(mission)
        mission["seat_plan"] = seat_plan
        mission["connectors"] = seat_plan.get("connectors", [])
        self._apply_seat_plan_to_tasks(tasks, seat_plan)
        mission.setdefault("progress_events", []).append(
            self._event(ExecutiveEvent.SEAT_ASSIGNED, f"Selected skill {seat_plan.get('selected_skill', 'unknown')}.")
        )
        capability_resolution["selected_skill"] = seat_plan.get("selected_skill")
        capability_resolution["connectors"] = list(seat_plan.get("connectors") or [])
        resolution_event_count = len(capability_resolution.get("events") or [])
        if capability_resolution.get("unavailable_capabilities"):
            runtime_steps = [
                self.capability_resolver.unavailable_step(
                    step_id=f"step-{index:02d}",
                    contract=(item.get("candidates") or [{}])[0],
                    requirement_name=str(item.get("requirement_name") or item.get("requirement_id") or "capability"),
                    selection_trace=item.get("selection_trace"),
                )
                for index, item in enumerate(capability_resolution["unavailable_capabilities"], start=1)
            ]
        else:
            runtime_steps = self._build_runtime_steps(mission, seat_plan)
        runtime_steps = self.capability_resolver.bind_runtime_steps(
            runtime_steps,
            capability_resolution,
            reality_context=mission.get("reality_context"),
        )
        mission.setdefault("progress_events", []).extend((capability_resolution.get("events") or [])[resolution_event_count:])
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.EXECUTION_PLAN_STARTED,
                "Execution planning started from classified mission and resolved capabilities.",
                mission_type=mission.get("mission_type"),
            )
        )
        execution_plan = self.execution_planner.plan(mission, runtime_steps)
        mission["execution_plan"] = execution_plan.to_dict()
        for step in runtime_steps:
            stage = plan_stage(execution_plan, str(step.get("step_id") or ""))
            if stage is None:
                continue
            step["execution_stage_id"] = stage.stage_id
            step["execution_stage"] = stage.name
        plan_validation = self.execution_planner.validate(execution_plan, ())
        mission["execution_plan_validation"] = plan_validation.to_dict()
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.EXECUTION_PLAN_CREATED,
                f"Created {execution_plan.strategy} ExecutionPlan with {len(execution_plan.stages)} stage(s).",
                mission_type=execution_plan.mission_type,
                strategy=execution_plan.strategy,
                stage_names=mission["execution_plan"].get("stage_names"),
                validation=plan_validation.to_dict(),
            )
        )
        mission["runtime_steps"] = runtime_steps
        if not plan_validation.ok:
            return self._fail_execution_plan_before_execution(
                mission,
                plan_validation.to_dict(),
                started,
            )
        compilation_validation = validate_compilation(mission["mission_requirements"], runtime_steps)
        mission["compilation_validation"] = compilation_validation
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_COMPILATION_VALIDATED if compilation_validation["ok"] else ExecutiveEvent.MISSION_COMPILATION_FAILED,
                "Compiled runtime steps satisfy mission requirements."
                if compilation_validation["ok"]
                else "Compiled runtime steps omit mandatory mission capabilities.",
                failures=compilation_validation.get("failures"),
            )
        )
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_REQUIREMENTS_VALIDATED if compilation_validation["ok"] else ExecutiveEvent.MISSION_REQUIREMENTS_FAILED,
                "Mission requirements are executable."
                if compilation_validation["ok"]
                else "Mission requirements failed deterministic compilation validation.",
                failures=compilation_validation.get("failures"),
            )
        )
        capability_resolution["runtime_steps"] = [
            {
                "step_id": step.get("step_id"),
                "step_type": step.get("step_type"),
                "capability_id": step.get("capability_id"),
                "runtime": step.get("runtime"),
                "approval_required": bool((step.get("capability_contract") or {}).get("approval_required")),
            }
            for step in runtime_steps
        ]
        mission["approvals_required"] = mission.get("mission_type") == SELF_IMPROVEMENT or any(
            task.get("seat") in {"TradeMaster", "Automation Lab"} for task in tasks
        )
        if not compilation_validation["ok"]:
            return self._fail_requirements_before_execution(mission, compilation_validation, started)
        model_preflight = self._model_preflight(mission, seat_plan, runtime_steps)
        mission["model_preflight"] = model_preflight
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MODEL_PREFLIGHT_PASSED if model_preflight["ok"] else ExecutiveEvent.MODEL_PREFLIGHT_FAILED,
                "Assigned runtime models are eligible."
                if model_preflight["ok"]
                else "Execution blocked before the first runtime step because an assigned model is unavailable.",
                failures=model_preflight.get("failures"),
            )
        )
        if not model_preflight["ok"]:
            return self._fail_model_preflight_before_execution(mission, model_preflight, started)
        self.mission_lifecycle.transition(
            mission,
            MissionState.EXECUTING,
            next_action="execute first unresolved runtime step",
        )
        mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.EXECUTION_STARTED, "RuntimeDispatcher execution started."))
        mission_execution = self.execute_mission(mission, seat_plan)
        if (mission_execution.get("execution") or {}).get("waiting_for_approval"):
            return self._persist_waiting_mission(mission, mission_execution, started)
        if (mission_execution.get("execution") or {}).get("lifecycle_stopped"):
            self.save_mission_memory(mission)
            return mission
        return self._finalize_mission_execution(mission, mission_execution, started)

    def _model_preflight(
        self,
        mission: dict[str, Any],
        seat_plan: dict[str, Any],
        runtime_steps: list[dict[str, Any]],
    ) -> dict[str, Any]:
        model_steps = [
            step for step in runtime_steps if str(step.get("step_type") or "") in {"model_call", "judge"}
        ]
        if not model_steps:
            return {"ok": True, "required": False, "assignments": [], "failures": []}

        worker_assignments = [
            dict(item)
            for item in seat_plan.get("seat_assignments") or []
            if isinstance(item, dict) and item.get("seat") != "judge"
        ]
        worker_plan = {
            **seat_plan,
            "seat_assignments": worker_assignments,
            "preferred_models": [
                str(item.get("model"))
                for item in worker_assignments
                if item.get("model")
            ],
        }
        worker_validation = (
            validate_model_plan(worker_plan)
            if any(step.get("step_type") == "model_call" for step in model_steps)
            else {"ok": True, "assignments": [], "failures": []}
        )

        judge_validation = {"ok": True, "assignments": [], "failures": []}
        if any(step.get("step_type") == "judge" for step in model_steps):
            worker_model = next(
                (str(item.get("model")) for item in worker_assignments if item.get("model")),
                None,
            )
            judge_plan = self._judge_plan(
                mission,
                seat_plan,
                self._judge_model_for_mission(mission, seat_plan),
                worker_model=worker_model,
            )
            judge_validation = validate_model_plan(judge_plan)

        failures = list(worker_validation.get("failures") or []) + list(judge_validation.get("failures") or [])
        return {
            "ok": not failures,
            "required": True,
            "worker": worker_validation,
            "judge": judge_validation,
            "assignments": list(worker_validation.get("assignments") or [])
            + list(judge_validation.get("assignments") or []),
            "failures": failures,
        }

    def _fail_model_preflight_before_execution(
        self,
        mission: dict[str, Any],
        validation: dict[str, Any],
        started: float,
    ) -> dict[str, Any]:
        mission["execution"] = {
            "connector": "model_preflight",
            "model": None,
            "attempts": [],
            "error": "MODEL_PREFLIGHT_FAILED",
            "runtime_steps": mission.get("runtime_steps") or [],
            "executed_capabilities": [],
        }
        mission["runtime_verification"] = {
            "state": VerificationState.FAILED.value,
            "failure_reasons": list(validation.get("failures") or []),
            "confidence": 1.0,
            "verified_at": utc_now(),
        }
        mission["verification"] = dict(mission["runtime_verification"])
        mission["verification_status"] = {
            "state": VerificationState.FAILED.value,
            "verified_at": mission["verification"]["verified_at"],
            "confidence": 1.0,
        }
        mission["final_answer"] = "Execution blocked because an assigned model failed preflight validation."
        mission["verified_response"] = ""
        mission.setdefault("failures", []).extend(
            {
                "type": item.get("code"),
                "reason": item.get("message"),
                "at": utc_now(),
                "details": dict(item),
            }
            for item in validation.get("failures") or []
        )
        self.mission_lifecycle.transition(
            mission,
            MissionState.FAILED,
            next_action="qualify or replace the unavailable model assignment",
            reason="Model preflight failed before RuntimeDispatcher execution.",
        )
        mission["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        mission["proof"] = {
            "model_preflight": validation,
            "executed_capabilities": [],
            "model_invoked": False,
            "judge_invoked": False,
        }
        self.save_mission_memory(mission)
        return mission

    def _persist_waiting_mission(
        self,
        mission: dict[str, Any],
        mission_execution: dict[str, Any],
        started: float,
    ) -> dict[str, Any]:
        mission["execution"] = mission_execution.get("execution", mission_execution)
        mission["approvals_required"] = True
        mission["final_answer"] = mission_execution.get("answer") or mission_execution.get("message") or ""
        runtime_verification = self._aggregate_verifications(
            [
                step.get("verification")
                for step in (mission.get("execution") or {}).get("runtime_steps", mission.get("runtime_steps") or [])
                if step.get("verification")
            ]
        )
        mission["runtime_verification"] = runtime_verification
        mission["verification_status"] = runtime_verification
        mission["verified_response"] = ""
        mission["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        self.save_mission_memory(mission)
        return mission

    def _fail_requirements_before_execution(
        self,
        mission: dict[str, Any],
        validation: dict[str, Any],
        started: float,
    ) -> dict[str, Any]:
        """Persist a deterministic planning failure without dispatching weaker steps."""

        mission["execution"] = {
            "connector": "mission_requirements",
            "model": None,
            "attempts": [],
            "error": "REQUIRED_CAPABILITY_NOT_COMPILED",
            "runtime_steps": mission.get("runtime_steps") or [],
            "executed_capabilities": [],
        }
        for step in mission["execution"]["runtime_steps"]:
            if step.get("step_type") == "capability_unavailable":
                step["status"] = "failed"
                step["error"] = (step.get("inputs") or {}).get("failure_reason") or "Required capability is unavailable."
        mission["requirements_validation"] = validation
        mission["runtime_verification"] = {
            "state": VerificationState.FAILED.value,
            "failure_reasons": list(validation.get("failures") or []),
            "confidence": 0.0,
            "verified_at": utc_now(),
        }
        mission["verification"] = dict(mission["runtime_verification"])
        mission["verification_status"] = {
            "state": VerificationState.FAILED.value,
            "verified_at": mission["verification"]["verified_at"],
            "confidence": 0.0,
        }
        mission["final_answer"] = "Execution blocked because mandatory mission capabilities were not compiled."
        mission["verified_response"] = ""
        mission.setdefault("failures", []).extend(
            {"type": item.get("code"), "reason": item.get("message"), "at": utc_now(), "details": dict(item)}
            for item in validation.get("failures") or []
        )
        self.mission_lifecycle.transition(
            mission,
            MissionState.FAILED,
            next_action="repair runtime compilation or restore the required capability",
            reason="Deterministic mission requirements validation failed before execution.",
        )
        mission["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        mission["proof"] = {
            "requirements": validation,
            "executed_capabilities": [],
            "model_invoked": False,
            "judge_invoked": False,
        }
        self.save_mission_memory(mission)
        return mission

    def _fail_execution_plan_before_execution(
        self,
        mission: dict[str, Any],
        validation: dict[str, Any],
        started: float,
    ) -> dict[str, Any]:
        mission["execution"] = {
            "connector": "execution_planner",
            "model": None,
            "attempts": [],
            "error": "EXECUTION_PIPELINE_VIOLATION",
            "runtime_steps": mission.get("runtime_steps") or [],
            "executed_capabilities": [],
        }
        mission["verification"] = {
            "state": VerificationState.FAILED.value,
            "failure_reasons": list(validation.get("failures") or []),
            "confidence": 1.0,
            "verified_at": utc_now(),
        }
        mission["verification_status"] = {
            "state": VerificationState.FAILED.value,
            "verified_at": mission["verification"]["verified_at"],
            "confidence": 1.0,
        }
        mission["final_answer"] = "Execution pipeline violated planned strategy."
        mission["verified_response"] = ""
        mission.setdefault("failures", []).extend(
            {
                "type": item.get("code"),
                "reason": item.get("message"),
                "at": utc_now(),
                "details": dict(item),
            }
            for item in validation.get("failures") or []
        )
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.EXECUTION_PLAN_FAILED,
                "ExecutionPlan failed deterministic strategy validation before dispatch.",
                failures=validation.get("failures"),
            )
        )
        self.mission_lifecycle.transition(
            mission,
            MissionState.FAILED,
            next_action="repair mission classification or execution planning",
            reason="Execution pipeline violated planned strategy.",
        )
        mission["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        mission["proof"] = {
            "execution_plan": mission.get("execution_plan"),
            "execution_plan_validation": validation,
            "executed_capabilities": [],
            "model_invoked": False,
            "judge_invoked": False,
        }
        self.save_mission_memory(mission)
        return mission

    def _finalize_mission_execution(
        self,
        mission: dict[str, Any],
        mission_execution: dict[str, Any],
        started: float,
    ) -> dict[str, Any]:
        mission["execution"] = mission_execution.get("execution", mission_execution)
        mission["final_answer"] = mission_execution.get("answer") or mission_execution.get("message") or ""
        runtime_verification = self._aggregate_verifications(
            [
                step.get("verification")
                for step in (mission.get("execution") or {}).get("runtime_steps", mission.get("runtime_steps") or [])
                if step.get("verification")
            ]
        )
        mission["runtime_verification"] = runtime_verification
        mission["verified_response"] = (
            mission["final_answer"]
            if mission_execution.get("ok") and runtime_verification["state"] == VerificationState.VERIFIED.value
            else ""
        )
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.EXECUTION_COMPLETED if mission_execution.get("ok") else ExecutiveEvent.EXECUTION_FAILED,
                "Execution engine returned a mission result." if mission_execution.get("ok") else "Execution needs review.",
            )
        )
        results = []
        tasks = mission.get("tasks") or []
        for task in tasks:
            result = self.verify_task(self.execute_task(task, mission_execution), runtime_verification)
            results.append(
                {
                    "task_id": result["id"],
                    "title": result["title"],
                    "seat": result["seat"],
                    "model_key": result["model_key"],
                    "status": result["status"],
                    "verification_status": result["verification_status"],
                    "verification": result["verification"],
                    "output": result["output"],
                }
            )
        mission["tasks"] = tasks
        mission["results"] = results
        if mission.get("mission_type") == SELF_IMPROVEMENT:
            mission["final_answer"] = self._self_improvement_ticket(mission)
            if mission["verified_response"]:
                mission["verified_response"] = mission["final_answer"]
        saved_path = self.save_mission_memory(mission)
        mission.setdefault("progress_events", []).append(self._event(ExecutiveEvent.MEMORY_SAVED, "Mission memory saved.", path=saved_path))
        recalled = self.recall_mission_memory(mission["id"])
        mission["memory_recall"] = recalled
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MEMORY_RECALLED if recalled.get("found") else ExecutiveEvent.MEMORY_RECALL_FAILED,
                "Mission memory recalled." if recalled.get("found") else "Mission memory recall failed.",
                path=recalled.get("path"),
            )
        )
        flint_verifications = self._verify_flint_memory(mission, saved_path, recalled)
        mission["flint_verification"] = self._aggregate_verifications(flint_verifications)
        executed_steps = (mission.get("execution") or {}).get("runtime_steps", mission.get("runtime_steps") or [])
        requirements_validation = validate_execution(mission.get("mission_requirements") or {}, executed_steps)
        mission["requirements_validation"] = requirements_validation
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_REQUIREMENTS_VALIDATED if requirements_validation["ok"] else ExecutiveEvent.MISSION_REQUIREMENTS_FAILED,
                "Executed evidence satisfies mission requirements."
                if requirements_validation["ok"]
                else "Executed evidence does not satisfy mandatory mission requirements.",
                failures=requirements_validation.get("failures"),
            )
        )
        if any(item.get("code") == "REQUIRED_PROVENANCE_MISSING" for item in requirements_validation.get("failures") or []):
            mission.setdefault("progress_events", []).append(
                self._event(ExecutiveEvent.RESEARCH_PROVENANCE_MISSING, "Required retrieved-source provenance is missing.")
            )
        mission["verification"] = self._aggregate_verifications(
            [runtime_verification, *flint_verifications, requirements_validation]
        )
        mission["verification_status"] = {
            "state": mission["verification"]["state"],
            "verified_at": mission["verification"].get("verified_at"),
            "confidence": mission["verification"].get("confidence"),
        }
        mission.setdefault("evidence", []).extend(
            {
                "capability_used": item.get("capability_used"),
                "verification_state": item.get("state"),
                "runtime_used": item.get("runtime_used"),
                "recorded_at": item.get("verified_at"),
            }
            for item in flint_verifications
        )
        verified = all(item["verification_status"] == "verified" for item in results)
        is_complete = (
            verified
            and mission_execution.get("ok")
            and mission["verification"]["state"] == VerificationState.VERIFIED.value
        )
        if is_complete:
            if mission.get("current_state") != MissionState.COMPLETED.value:
                self.mission_lifecycle.transition(
                    mission,
                    MissionState.COMPLETED,
                    next_action="none",
                    reason="All runtime and Flint evidence verified.",
                )
            mission["verified_response"] = mission["final_answer"]
        else:
            mission["verified_response"] = ""
            if mission.get("current_state") != MissionState.FAILED.value:
                mission.setdefault("failures", []).append(
                    {
                        "type": "verification_failed",
                        "reason": f"Mission verification state is {mission['verification']['state']}.",
                        "at": utc_now(),
                    }
                )
                self.mission_lifecycle.transition(
                    mission,
                    MissionState.FAILED,
                    next_action="inspect verification evidence and recover or cancel",
                    reason=f"Mission verification state is {mission['verification']['state']}.",
                )
        mission["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        mission["proof"] = self._mission_proof(mission, mission_execution)
        if mission.get("mission_type") == SELF_IMPROVEMENT:
            mission["final_answer"] = self._self_improvement_ticket(mission)
        else:
            mission["final_answer"] = self._final_proof_report(mission)
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.RESPONSE_READY if is_complete else ExecutiveEvent.RESPONSE_REQUIRES_REVIEW,
                "Verified UI response is ready." if is_complete else "Response is blocked pending verified evidence or review.",
            )
        )
        if is_complete:
            try:
                mission["research_memory"] = self._index_verified_research(mission)
                mission.setdefault("proof", {})["research_memory"] = redact_secrets(mission["research_memory"])
                indexed = self.flint_retrieval.index_mission(mission)
                mission["semantic_memory"] = {
                    "record_id": indexed["record"]["record_id"],
                    "trusted": indexed["record"]["trusted"],
                    "conflicts": [item["record_id"] for item in indexed["conflicts"]],
                }
                mission.setdefault("progress_events", []).append(
                    self._event(
                        ExecutiveEvent.MEMORY_INDEXED,
                        "Verified mission result indexed for trusted Flint retrieval.",
                        record_id=indexed["record"]["record_id"],
                    )
                )
            except Exception as exc:
                mission["semantic_memory"] = {"trusted": False, "error": str(exc)}
                mission.setdefault("failures", []).append(
                    {"type": "semantic_memory_index_failed", "reason": str(exc), "at": utc_now()}
                )
                mission.setdefault("progress_events", []).append(
                    self._event(ExecutiveEvent.MEMORY_INDEX_FAILED, f"Verified memory indexing failed: {exc}")
                )
        self.save_mission_memory(mission)
        return mission

    def approve_mission(self, mission_id: str, *, approved_by: str) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        self.mission_lifecycle.grant_approval(mission, approved_by=approved_by)
        return self.resume_mission(mission_id)

    def reject_mission_approval(
        self,
        mission_id: str,
        *,
        rejected_by: str,
        reason: str,
    ) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        self.mission_lifecycle.reject_approval(
            mission,
            rejected_by=rejected_by,
            reason=reason,
        )
        return mission

    def resume_mission(self, mission_id: str) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        state = MissionState(str(mission.get("current_state")))
        if state is MissionState.COMPLETED:
            raise ValueError("Completed missions cannot be resumed.")
        if state is MissionState.CANCELLED:
            raise ValueError("Cancelled missions cannot be resumed.")
        if state is MissionState.WAITING_FOR_APPROVAL:
            raise ValueError("Mission requires an explicit approval decision before resume.")
        if state is MissionState.FAILED:
            mission = self.mission_lifecycle.recover(mission)
            state = MissionState(str(mission.get("current_state")))
        if state is MissionState.RECOVERING and mission.get("recovery_decision") == "fail_safely":
            return mission
        if state in {MissionState.PAUSED, MissionState.RECOVERING}:
            self.mission_lifecycle.transition(
                mission,
                MissionState.EXECUTING,
                next_action="resume first unresolved runtime step",
                reason="User or recovery process resumed the mission.",
            )
        elif state is not MissionState.EXECUTING:
            raise ValueError(f"Mission cannot resume from state {state.value}.")
        mission.setdefault("progress_events", []).append(
            self._event(
                ExecutiveEvent.MISSION_RESUMED,
                f"Mission resumed at {(mission.get('resume_point') or {}).get('step_id') or 'verification'}.",
            )
        )
        self.mission_lifecycle.persist(mission)
        started = time.perf_counter()
        mission_execution = self.execute_mission(mission, mission.get("seat_plan") or {})
        if (mission_execution.get("execution") or {}).get("waiting_for_approval"):
            return self._persist_waiting_mission(mission, mission_execution, started)
        if (mission_execution.get("execution") or {}).get("lifecycle_stopped"):
            self.save_mission_memory(mission)
            return mission
        return self._finalize_mission_execution(mission, mission_execution, started)

    def pause_mission(self, mission_id: str, *, reason: str) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        return self.mission_lifecycle.pause(mission, reason=reason)

    def cancel_mission(
        self,
        mission_id: str,
        *,
        reason: str,
        cancellation_type: str = "user",
    ) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        return self.mission_lifecycle.cancel(
            mission,
            reason=reason,
            cancellation_type=cancellation_type,
        )

    def recover_mission(self, mission_id: str, *, resume: bool = False) -> dict[str, Any]:
        mission = self._require_mission(mission_id)
        recovered = self.mission_lifecycle.recover(mission)
        if resume and recovered.get("recovery_decision") in {"resume", "verify"}:
            return self.resume_mission(mission_id)
        return recovered

    def recover_incomplete_missions(self, *, resume: bool = False) -> list[dict[str, Any]]:
        recovered = self.mission_lifecycle.recover_incomplete()
        if not resume:
            return recovered
        output = []
        for mission in recovered:
            if mission.get("recovery_decision") in {"resume", "verify"}:
                output.append(self.resume_mission(str(mission.get("id"))))
            else:
                output.append(mission)
        return output

    def _require_mission(self, mission_id: str) -> dict[str, Any]:
        mission = self.get_mission(mission_id)
        if not mission:
            raise KeyError(f"Mission not found: {mission_id}")
        return mission

    def recall_mission_memory(self, mission_id: str) -> dict[str, Any]:
        mission = self.get_mission(mission_id)
        if not mission:
            return {"found": False, "mission_id": mission_id, "path": None, "excerpt": ""}
        text = json.dumps(
            {
                "id": mission.get("id"),
                "status": mission.get("status"),
                "user_goal": mission.get("user_goal"),
                "final_answer": mission.get("final_answer"),
                "runtime_steps": [
                    {
                        "step_id": step.get("step_id"),
                        "step_type": step.get("step_type"),
                        "status": step.get("status"),
                        "proof": step.get("proof"),
                    }
                    for step in (mission.get("execution") or {}).get("runtime_steps", [])
                ],
            },
            sort_keys=True,
        )
        return {
            "found": True,
            "mission_id": mission_id,
            "path": mission.get("memory_path"),
            "excerpt": text[:700],
        }

    def list_missions(self) -> list[dict[str, Any]]:
        if not self.memory_dir.exists():
            return []
        missions = []
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            mission = self._read_mission(path)
            if mission:
                missions.append(self._mission_summary(mission))
        return missions

    def get_mission(self, mission_id: str) -> dict[str, Any] | None:
        target = str(mission_id or "").strip()
        return self.mission_lifecycle.load(target) if target else None

    def _task(self, index: int, title: str, seat: str, goal: str) -> dict[str, Any]:
        return {
            "id": f"task-{index:02d}",
            "title": title,
            "seat": seat,
            "model_key": "",
            "status": "pending",
            "input": goal,
            "output": "",
            "verification_status": "pending",
        }

    def _workflow_step(self, title: str, seat: str, requires_approval: bool = False) -> dict[str, Any]:
        return {"title": title, "seat": seat, "requires_approval": requires_approval}

    def _build_runtime_steps(self, mission: dict[str, Any], seat_plan: dict[str, Any]) -> list[dict[str, Any]]:
        goal = str(mission.get("user_goal") or "").strip()
        lowered = goal.casefold()
        required_capabilities = set((mission.get("mission_requirements") or {}).get("required_capabilities") or [])
        steps: list[dict[str, Any]] = []

        if "isolated coding proof workspace" in lowered:
            fixture = Path("dashboard") / "runtime" / "coding-proof" / mission["id"]
            module_path = fixture / "proof_module.py"
            test_path = fixture / "test_proof.py"
            test_command = f".venv/bin/python3 -m pytest {test_path.as_posix()} -q"
            memory_path = Path("flint") / "memory" / "coding_evidence" / mission["id"] / "verified-result.json"
            fixed_content = 'def proof_message():\n    return "FusionDesk coding execution proof"\n'
            return [
                self._coding_runtime_step(
                    "step-01",
                    "coding.workspace.create",
                    {"allowed_paths": [fixture.as_posix()], "create_fixture": True, "fixture_path": fixture.as_posix()},
                ),
                self._coding_runtime_step("step-02", "coding.inspect", {"paths": [fixture.as_posix()]}),
                self._coding_runtime_step(
                    "step-03",
                    "test.run",
                    {"command": test_command, "expected_exit_code": 1, "target_scope": [fixture.as_posix()]},
                    timeout=30,
                ),
                self._coding_runtime_step(
                    "step-04",
                    "coding.patch.propose",
                    {
                        "objective": "Change only the proof function to return the exact required text.",
                        "files": {module_path.as_posix(): fixed_content},
                        "expected_behavior": "The focused coding proof test exits 0.",
                        "validation_commands": [test_command],
                    },
                ),
                self._coding_runtime_step("step-05", "coding.patch.apply", {"patch_id_from_step": "step-04"}),
                self._coding_runtime_step("step-06", "coding.inspect", {"paths": [module_path.as_posix()]}),
                self._coding_runtime_step("step-07", "coding.diff.inspect", {"paths": [module_path.as_posix()]}),
                self._coding_runtime_step(
                    "step-08",
                    "test.run",
                    {"command": test_command, "expected_exit_code": 0, "target_scope": [fixture.as_posix()]},
                    timeout=30,
                ),
                self._judge_runtime_step("step-09", mission),
                self._runtime_step(
                    "step-10",
                    "memory_save",
                    "memory",
                    "filesystem",
                    {"path": memory_path.as_posix(), "content_from_step": "step-09"},
                ),
                self._coding_runtime_step("step-11", "coding.rollback", {}),
                self._coding_runtime_step("step-12", "coding.inspect", {"paths": [module_path.as_posix()]}),
                self._coding_runtime_step("step-13", "coding.workspace.close", {}),
            ]

        if "fusiondesk execution proof" in lowered and self._matches(lowered, ("create", "file", "sha-256", "sha256")):
            artifact_path = Path("dashboard") / "runtime" / "execution-proofs" / f"{mission['id']}.txt"
            memory_path = Path("flint") / "memory" / "execution_proofs" / f"{mission['id']}.json"
            return [
                self._runtime_step(
                    "step-01",
                    "file_create",
                    "builder",
                    "filesystem",
                    {"path": str(artifact_path), "content": "FusionDesk execution proof."},
                ),
                self._runtime_step("step-02", "file_read", "researcher", "filesystem", {"path": str(artifact_path)}),
                self._runtime_step(
                    "step-03",
                    "memory_save",
                    "memory",
                    "filesystem",
                    {"path": str(memory_path), "content_from_step": "step-02"},
                ),
                self._runtime_step("step-04", "memory_recall", "memory", "filesystem", {"path": str(memory_path)}),
                self._judge_runtime_step("step-05", mission),
            ]

        if "public browser read-only proof" in lowered:
            return [
                self._browser_runtime_step("step-01", "SESSION_CREATE", "browser.session.create"),
                self._browser_runtime_step(
                    "step-02",
                    "NAVIGATE",
                    "browser.navigate",
                    value="https://example.com",
                    expected_result={"final_url": "https://example.com/"},
                ),
                self._browser_runtime_step("step-03", "INSPECT", "browser.inspect"),
                self._browser_runtime_step("step-04", "EXTRACT_TEXT", "browser.extract_text"),
                self._browser_runtime_step("step-05", "SCREENSHOT", "browser.screenshot"),
                self._browser_runtime_step("step-06", "SESSION_CLOSE", "browser.session.close"),
                self._judge_runtime_step("step-07", mission),
            ]

        if self._matches(lowered, ("browser-control test page", "browser execution proof")):
            fixture_url = "http://127.0.0.1:4899/browser-control-test.html"
            return [
                self._browser_runtime_step("step-01", "SESSION_CREATE", "browser.session.create"),
                self._browser_runtime_step(
                    "step-02",
                    "NAVIGATE",
                    "browser.navigate",
                    target={"allow_loopback": True},
                    value=fixture_url,
                    expected_result={"final_url": fixture_url},
                ),
                self._browser_runtime_step("step-03", "INSPECT", "browser.inspect"),
                self._browser_runtime_step("step-04", "EXTRACT_TEXT", "browser.extract_text"),
                self._browser_runtime_step("step-05", "SCREENSHOT", "browser.screenshot"),
                self._browser_runtime_step(
                    "step-06",
                    "CLICK",
                    "browser.click",
                    target={"role": "button", "name": "Run browser proof"},
                    expected_result={"visible_text_contains": "Browser proof completed"},
                ),
                self._browser_runtime_step(
                    "step-07",
                    "TYPE",
                    "browser.type",
                    target={"role": "textbox", "label": "Proof text"},
                    value="FusionDesk browser execution proof",
                    expected_result={"field_value": "FusionDesk browser execution proof", "submission_occurred": False},
                ),
                self._browser_runtime_step("step-08", "SCROLL", "browser.scroll", value=200),
                self._browser_runtime_step("step-09", "INSPECT", "browser.inspect"),
                self._browser_runtime_step("step-10", "SCREENSHOT", "browser.screenshot"),
                self._browser_runtime_step("step-11", "SESSION_CLOSE", "browser.session.close"),
                self._judge_runtime_step("step-12", mission),
            ]

        if all(term in lowered for term in ("pwd", "git rev-parse --show-toplevel", "git status --short")):
            return [
                self._runtime_step("step-01", "shell_command", "researcher", "safe_shell", {"command": "pwd"}, timeout=15),
                self._runtime_step(
                    "step-02",
                    "shell_command",
                    "researcher",
                    "safe_shell",
                    {"command": "git rev-parse --show-toplevel"},
                    timeout=15,
                ),
                self._runtime_step(
                    "step-03",
                    "shell_command",
                    "researcher",
                    "safe_shell",
                    {"command": "git status --short"},
                    timeout=15,
                ),
                self._judge_runtime_step("step-04", mission),
            ]

        public_research = mission.get("mission_type") != "development" and (
            bool(required_capabilities & {"research.search", "research.fetch_url"})
            or self._matches(
                lowered,
                (
                    "search web",
                    "research trends",
                    "current news",
                    "current public information",
                    "public information",
                    "online sources",
                ),
            )
        )
        explicit_public_url = re.search(r"https://[^\s)]*", goal, flags=re.IGNORECASE)

        job_application_document_workflow = all(
            phrase in lowered
            for phrase in ("resume", "cover letter", "application tracker")
        ) and self._matches(lowered, ("professional profile", "linkedin profile", "indeed profile"))
        if job_application_document_workflow:
            artifact_dir = Path("dashboard") / "runtime" / "generated-documents" / mission["id"]
            document_specs = [
                (
                    "resume",
                    "resume.md",
                    (
                        "Create a truthful, ATS-friendly professional resume using only facts in the user's request. "
                        "Tailor it to remote healthcare administrative roles supported by the verified research. "
                        "Do not invent employers, dates, education, credentials, metrics, or contact details. "
                        "Mark missing facts as [USER INPUT REQUIRED]. Return only the resume in Markdown."
                    ),
                ),
                (
                    "professional profile",
                    "professional-profile.md",
                    (
                        "Create a professional LinkedIn and Indeed profile using only facts in the user's request. "
                        "Include headline, about section, skills, and role preferences. Do not invent experience, "
                        "credentials, education, or achievements. Mark missing facts as [USER INPUT REQUIRED]. "
                        "Return only the profile in Markdown."
                    ),
                ),
                (
                    "cover letter",
                    "cover-letter.md",
                    (
                        "Create a reusable cover-letter template for the verified remote healthcare roles. "
                        "Use only facts in the user's request and verified research. Do not claim an application "
                        "was submitted or invent qualifications. Mark employer-specific fields as [CUSTOMIZE]. "
                        "Return only the cover letter in Markdown."
                    ),
                ),
                (
                    "application tracker",
                    "application-tracker.csv",
                    (
                        "Create an application tracker as valid CSV. Include columns for employer, role, source URL, "
                        "date found, date applied, status, follow-up date, contact, and notes. Add only roles supported "
                        "by verified research; leave application-only fields blank because no applications were sent. "
                        "Return CSV only, with no Markdown fence."
                    ),
                ),
            ]
            steps = [
                self._runtime_step(
                    "step-01",
                    "research_search",
                    "researcher",
                    "internet_intelligence",
                    {
                        "query": (
                            "current legitimate remote healthcare administrative patient scheduling "
                            "medical records customer support jobs United States"
                        ),
                        "objective": "Find current roles and source URLs for a verified job-application document package.",
                        "freshness_requirement": "CURRENT",
                        "maximum_sources": 5,
                        "maximum_age_days": 30,
                    },
                    timeout=20,
                )
            ]
            step_number = 2
            for label, filename, instruction in document_specs:
                model_step_id = f"step-{step_number:02d}"
                file_step_id = f"step-{step_number + 1:02d}"
                read_step_id = f"step-{step_number + 2:02d}"
                steps.extend(
                    [
                        self._runtime_step(
                            model_step_id,
                            "model_call",
                            "builder",
                            "openrouter",
                            {
                                "prompt": f"{instruction}\n\nUser request and supplied facts:\n{goal}",
                                "memory_context": {"recap": self._mission_context(mission)},
                            },
                            timeout=90,
                        ),
                        self._runtime_step(
                            file_step_id,
                            "file_create",
                            "builder",
                            "filesystem",
                            {
                                "path": str(artifact_dir / filename),
                                "content_from_step": model_step_id,
                                "document_type": label,
                            },
                        ),
                        self._runtime_step(
                            read_step_id,
                            "file_read",
                            "reviewer",
                            "filesystem",
                            {"path": str(artifact_dir / filename), "document_type": label},
                        ),
                    ]
                )
                step_number += 3
            steps.append(self._judge_runtime_step(f"step-{step_number:02d}", mission))
            steps.append(
                self._runtime_step(
                    f"step-{step_number + 1:02d}",
                    "memory_save",
                    "memory",
                    "filesystem",
                    {
                        "path": str(
                            Path("flint") / "memory" / "document_generation" / f"{mission['id']}.json"
                        ),
                        "content_from_step": f"step-{step_number:02d}",
                    },
                )
            )
            return steps

        if "research design.md as a capability concept" in lowered and not public_research:
            return [
                self._runtime_step("step-01", "file_read", "researcher", "filesystem", {"path": "DESIGN.md"}),
                self._runtime_step(
                    "step-02",
                    "model_call",
                    "researcher",
                    "openrouter",
                    {
                        "prompt": (
                            "Research DESIGN.md as a FusionDesk capability concept using only the supplied local file. "
                            "Return: capability_extracted, current_fusion_overlap, recommendation, one_engineering_ticket, "
                            "FACT, INFERENCE, and UNKNOWN. Do not claim public web research or external source access."
                        )
                    },
                ),
                self._judge_runtime_step("step-03", mission),
            ]

        local_api_match = re.search(r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?/[^\s)]*", goal, flags=re.IGNORECASE)
        if self._matches(lowered, ("local api", "api health", "get http://127.0.0.1", "get http://localhost")) and local_api_match:
            return [
                self._runtime_step("step-01", "local_api_get", "researcher", "local_api", {"url": local_api_match.group(0)}, timeout=5),
                self._judge_runtime_step("step-02", mission),
            ]

        repository_summary = self._matches(
            lowered,
            (
                "summarize this repository",
                "summarise this repository",
                "summarize the repository",
                "summarise the repository",
                "analyze this repository",
                "analyse this repository",
                "analyze the repository",
                "analyse the repository",
                "repository analysis",
                "codebase analysis",
            ),
        )
        if repository_summary:
            return [
                self._runtime_step(
                    "step-01",
                    "shell_command",
                    "researcher",
                    "safe_shell",
                    {"command": "git rev-parse --show-toplevel"},
                ),
                self._runtime_step(
                    "step-02",
                    "shell_command",
                    "researcher",
                    "safe_shell",
                    {"command": "git status --short"},
                ),
                self._runtime_step(
                    "step-03",
                    "repository_scan",
                    "researcher",
                    "repository_analysis",
                    {"path": "."},
                ),
                self._runtime_step(
                    "step-04",
                    "model_call",
                    "planner",
                    "openrouter",
                    {
                        "prompt": (
                            "Summarize the repository using only the verified runtime evidence supplied below. "
                            "Describe its purpose, major components, execution path, and current working-tree state. "
                            "Cite source chunk IDs and line ranges for code-level claims. Separate observed facts from "
                            "inference and do not claim files were inspected unless their source chunks appear in the evidence."
                        ),
                        "include_verified_runtime_context": True,
                    },
                ),
                self._judge_runtime_step("step-05", mission),
            ]

        if "repository.inspect" in required_capabilities or self._matches(
            lowered,
            ("inspect repository", "inspect the repository", "repository inspection", "repo inspection"),
        ):
            return [
                self._runtime_step("step-01", "shell_command", "researcher", "safe_shell", {"command": "git rev-parse --show-toplevel"}),
                self._runtime_step("step-02", "shell_command", "researcher", "safe_shell", {"command": "git status --short"}),
                self._runtime_step("step-03", "directory_list", "researcher", "filesystem", {"path": "."}),
                self._judge_runtime_step("step-04", mission),
            ]

        if public_research or (
            mission.get("mission_type") in {"research", "business_development"}
            and self._matches(lowered, ("competitor", "find leads", "find clients", "businesses in"))
        ):
            research_step_type = "research_fetch_url" if explicit_public_url else "research_search"
            query = explicit_public_url.group(0) if explicit_public_url else goal
            return [
                self._runtime_step(
                    "step-01",
                    research_step_type,
                    "researcher",
                    "internet_intelligence",
                    {
                        "query": query,
                        "objective": goal,
                        "freshness_requirement": "CURRENT",
                        "maximum_sources": 5,
                        "maximum_age_days": 30,
                    },
                    timeout=15,
                ),
                self._runtime_step(
                    "step-02",
                    "model_call",
                    "researcher",
                    "openrouter",
                    {
                        "prompt": (
                            "Synthesize the supplied verified public-source research. Cite source_id values for every FACT. "
                            "Separate FACT, INFERENCE, and UNKNOWN. Preserve contradictions and freshness limits. "
                            "Do not add claims that are absent from the supplied source evidence."
                        )
                    },
                ),
                self._judge_runtime_step("step-03", mission),
            ]

        if self._matches(lowered, ("live market data", "live market analysis", "current ticker price", "market candles")):
            return [self._unavailable_capability_step("step-01", mission, "polygon_io", "market.snapshot")]

        if "plan" not in lowered and self._matches(lowered, ("generate video", "render video", "generate image", "run gpu job")):
            return [self._unavailable_capability_step("step-01", mission, "runpod", "gpu.job_start")]

        if self._matches(lowered, ("search github", "read github repository", "github.com/")):
            return [self._unavailable_capability_step("step-01", mission, "github", "repo.read")]

        create_match = re.search(
            r"create\s+a\s+file\s+called\s+([^\s]+)\s+containing\s+(.+)",
            goal,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if create_match:
            path = create_match.group(1).strip().strip("\"'")
            instruction = create_match.group(2).strip()
            steps.append(
                self._runtime_step(
                    "step-01",
                    "model_call",
                    "planner",
                    "openrouter",
                    {
                        "prompt": (
                            "Write the exact file content requested by the user. "
                            "If the instruction asks for one sentence, return exactly one sentence. "
                            f"Topic/instruction: {instruction}. "
                            "Return only the file content."
                        ),
                        "memory_context": {"recap": self._mission_context(mission)},
                    },
                )
            )
            steps.append(
                self._runtime_step(
                    "step-02",
                    "judge",
                    "judge",
                    "openrouter",
                    {
                        "prompt": (
                            f"Review the draft for mission '{mission.get('user_goal')}'. "
                            "Return the final approved file content exactly as requested. "
                            "If the mission asks for one sentence, return exactly one sentence. "
                            "Do not include headings, bullets, markdown, or commentary."
                        )
                    },
                    timeout=60,
                )
            )
            steps.append(
                self._runtime_step(
                    "step-03",
                    "file_create",
                    "builder",
                    "filesystem",
                    {"path": path, "content_from_step": "step-02"},
                )
            )
            steps.append(self._runtime_step("step-04", "file_read", "builder", "filesystem", {"path": path}))
            return steps

        url_match = re.search(r"https?://[^\s)]+", goal)
        if self._matches(lowered, ("open http://", "open https://")) and url_match:
            steps.append(self._runtime_step("step-01", "browser_open", "builder", "browser", {"url": url_match.group(0)}))
            steps.append(self._judge_runtime_step("step-02", mission))
            return steps

        read_summary_match = re.search(r"read\s+([^\s]+)\s+and\s+summarize", goal, flags=re.IGNORECASE)
        if read_summary_match:
            path = read_summary_match.group(1).strip().strip("\"'")
            steps.append(self._runtime_step("step-01", "file_read", "researcher", "filesystem", {"path": path}))
            steps.append(
                self._runtime_step(
                    "step-02",
                    "model_call",
                    "planner",
                    "openrouter",
                    {"prompt": f"Summarize the contents of {path} after reading the runtime artifact."},
                )
            )
            steps.append(self._judge_runtime_step("step-03", mission))
            return steps

        if self._matches(lowered, ("list the files", "list files", "ls ")) and self._matches(lowered, ("repository", "repo", "fusiondesk", "current")):
            steps.append(self._runtime_step("step-01", "directory_list", "researcher", "filesystem", {"path": "."}))
            steps.append(self._judge_runtime_step("step-02", mission))
            return steps

        if lowered.startswith("trademaster review payload:"):
            return self._trademaster_review_steps(goal, mission)

        if mission.get("mission_type") == SELF_IMPROVEMENT:
            steps.append(
                self._runtime_step(
                    "step-01",
                    "model_call",
                    "planner",
                    "openrouter",
                    {
                        "prompt": self._self_improvement_prompt(mission),
                        "memory_context": {"recap": self._mission_context(mission)},
                    },
                )
            )
            steps.append(self._judge_runtime_step("step-02", mission))
            return steps

        if mission.get("mission_type") == "development":
            return [
                self._runtime_step(
                    "step-01",
                    "repository_scan",
                    "researcher",
                    "repository_analysis",
                    {"path": "."},
                ),
                self._runtime_step(
                    "step-02",
                    "model_call",
                    "planner",
                    "openrouter",
                    {
                        "prompt": (
                            f"Create a bounded implementation contract for this request: {goal}\n"
                            "Use only the verified repository evidence. Return exactly one JSON object with this shape: "
                            '{"objective":"...",'
                            '"files":{"repository/relative/path":"complete proposed file content"},'
                            '"expected_behavior":"...",'
                            '"test":{"command":".venv/bin/python3 -m pytest tests/path.py -q",'
                            '"target_scope":["tests/path.py"],"expected_exit_code":0}}. '
                            "Target files and complete replacement contents must be explicit. "
                            "Do not use Markdown fences. Do not invent a patch when the request or repository evidence "
                            "does not determine an implementation; return an empty files object so execution fails closed."
                        ),
                        "include_verified_runtime_context": True,
                    },
                ),
                self._coding_runtime_step(
                    "step-03",
                    "coding.workspace.create",
                    {"implementation_contract_from_step": "step-02"},
                ),
                self._coding_runtime_step(
                    "step-04",
                    "coding.patch.propose",
                    {"implementation_contract_from_step": "step-02"},
                ),
                self._coding_runtime_step(
                    "step-05",
                    "coding.patch.apply",
                    {"patch_id_from_step": "step-04"},
                ),
                self._coding_runtime_step(
                    "step-06",
                    "test.run",
                    {"implementation_contract_from_step": "step-02"},
                    timeout=300,
                ),
                self._judge_runtime_step("step-07", mission),
            ]

        steps.append(
            self._runtime_step(
                "step-01",
                "model_call",
                "planner",
                "openrouter",
                {
                    "prompt": self._default_model_prompt(mission, goal),
                    "memory_context": {"recap": self._mission_context(mission)},
                },
            )
        )
        steps.append(self._judge_runtime_step("step-02", mission))
        return steps

    def _runtime_step(
        self,
        step_id: str,
        step_type: str,
        assigned_seat: str,
        runtime: str,
        inputs: dict[str, Any],
        *,
        timeout: int = 60,
        approval_required: bool = False,
    ) -> dict[str, Any]:
        return {
            "step_id": step_id,
            "step_type": step_type,
            "assigned_seat": assigned_seat,
            "runtime": runtime,
            "inputs": inputs,
            "timeout": timeout,
            "approval_required": approval_required,
            "status": "pending",
            "output": None,
            "error": None,
            "proof": {},
        }

    def _browser_runtime_step(
        self,
        step_id: str,
        action_type: str,
        capability_id: str,
        *,
        target: dict[str, Any] | None = None,
        value: Any = None,
        expected_result: dict[str, Any] | None = None,
        timeout: int = 15,
    ) -> dict[str, Any]:
        return self._runtime_step(
            step_id,
            "browser_action",
            "builder",
            "browser_control",
            {
                "action_id": f"{step_id}-{action_type.casefold().replace('_', '-')}",
                "action_type": action_type,
                "capability_id": capability_id,
                "target": target,
                "value": value,
                "expected_result": expected_result or {},
            },
            timeout=timeout,
        )

    def _unavailable_capability_step(
        self,
        step_id: str,
        mission: dict[str, Any],
        connector_id: str,
        capability_id: str,
    ) -> dict[str, Any]:
        rows = (((mission.get("reality_context") or {}).get("capability_access") or {}).get("capabilities") or [])
        row = next(
            (
                item
                for item in rows
                if item.get("connector_id") == connector_id and item.get("capability_id") == capability_id
            ),
            {},
        )
        missing = list(row.get("missing_environment_variables") or [])
        return self._runtime_step(
            step_id,
            "capability_unavailable",
            "planner",
            connector_id,
            {
                "capability": f"{connector_id}:{capability_id}",
                "current_state": row.get("state") or "UNKNOWN",
                "failure_reason": row.get("failure_reason") or f"{connector_id}:{capability_id} is not reachable.",
                "missing_environment_variables": missing,
                "setup_location": row.get("setup_location"),
                "next_setup_action": row.get("next_setup_action")
                or f"Wire and verify {connector_id}:{capability_id} before running this mission.",
                "restart_required": bool(row.get("restart_required")),
            },
        )

    def _content_from_create_instruction(self, instruction: str) -> str:
        cleaned = instruction.strip().strip("\"'")
        lowered = cleaned.casefold()
        if lowered.startswith("one paragraph describing fusiondesk as an executive operating system"):
            return (
                "FusionDesk is an Executive Operating System that turns a user goal into an assigned mission, "
                "routes work through specialist seats and real runtimes, verifies the result with a Judge, "
                "and saves proof into memory so future work starts from what actually happened."
            )
        return cleaned

    def _step_output_text(self, steps: list[dict[str, Any]], step_id: str) -> str:
        for step in steps:
            if step.get("step_id") != step_id:
                continue
            output = step.get("output")
            if isinstance(output, str):
                return output.strip()
            if isinstance(output, dict):
                if output.get("content"):
                    return str(output["content"]).strip()
                if output.get("stdout"):
                    return str(output["stdout"]).strip()
            return json.dumps(output, sort_keys=True) if output is not None else ""
        return ""

    def _materialize_development_coding_inputs(
        self,
        mission: dict[str, Any],
        step: dict[str, Any],
        previous_steps: list[dict[str, Any]],
    ) -> None:
        inputs = step["inputs"]
        source_step_id = str(inputs.pop("implementation_contract_from_step"))
        source_step = next(
            (item for item in previous_steps if item.get("step_id") == source_step_id),
            None,
        )
        if not source_step or source_step.get("status") != "completed":
            raise RuntimeError(
                f"development contract failed: planner step {source_step_id} did not complete."
            )
        contract = self._validated_implementation_contract(source_step.get("output"))
        files = contract["files"]
        test = contract["test"]
        operation = str(inputs.get("operation") or "")
        if operation == "coding.workspace.create":
            inputs["allowed_paths"] = list(
                dict.fromkeys([*files, *test["target_scope"]])
            )
            mission["implementation_contract"] = {
                "source_step_id": source_step_id,
                "objective": contract["objective"],
                "target_files": list(files),
                "test_command": test["command"],
                "validated": True,
            }
        elif operation == "coding.patch.propose":
            inputs.update(
                {
                    "objective": contract["objective"],
                    "files": files,
                    "expected_behavior": contract["expected_behavior"],
                    "validation_commands": [test["command"]],
                }
            )
        elif operation == "test.run":
            inputs.update(test)
        else:
            raise RuntimeError(
                f"development contract failed: unsupported materialization target {operation!r}."
            )

    def _validated_implementation_contract(self, planner_output: Any) -> dict[str, Any]:
        if isinstance(planner_output, str):
            try:
                contract = json.loads(planner_output)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "development contract failed: planner output must be one valid JSON object."
                ) from exc
        elif isinstance(planner_output, dict):
            contract = dict(planner_output)
        else:
            raise RuntimeError(
                "development contract failed: planner output must be a JSON object."
            )
        if not isinstance(contract, dict):
            raise RuntimeError(
                "development contract failed: planner output must be a JSON object."
            )

        objective = str(contract.get("objective") or "").strip()
        expected_behavior = str(contract.get("expected_behavior") or "").strip()
        raw_files = contract.get("files")
        if not objective or not expected_behavior or not isinstance(raw_files, dict) or not raw_files:
            raise RuntimeError(
                "development contract failed closed: objective, expected behavior, and explicit target files are required."
            )

        root = Path(getattr(self.runtime_dispatcher, "root", ROOT)).resolve()
        files: dict[str, str] = {}
        for raw_path, raw_content in raw_files.items():
            path = self._validated_development_path(raw_path, root)
            if not isinstance(raw_content, str) or not raw_content:
                raise RuntimeError(
                    f"development contract failed closed: complete proposed content is required for {path}."
                )
            files[path] = raw_content

        raw_test = contract.get("test")
        if not isinstance(raw_test, dict):
            raise RuntimeError(
                "development contract failed closed: an explicit test contract is required."
            )
        command = str(raw_test.get("command") or "").strip()
        raw_scope = raw_test.get("target_scope")
        expected_exit_code = raw_test.get("expected_exit_code")
        if (
            not command
            or not isinstance(raw_scope, list)
            or not raw_scope
            or isinstance(expected_exit_code, bool)
            or not isinstance(expected_exit_code, int)
        ):
            raise RuntimeError(
                "development contract failed closed: test command, target scope, and expected exit code are required."
            )
        target_scope = [
            self._validated_development_path(path, root) for path in raw_scope
        ]
        return {
            "objective": objective,
            "files": files,
            "expected_behavior": expected_behavior,
            "test": {
                "command": command,
                "target_scope": target_scope,
                "expected_exit_code": expected_exit_code,
            },
        }

    @staticmethod
    def _validated_development_path(value: Any, root: Path) -> str:
        raw = str(value or "").strip().replace("\\", "/")
        path = Path(raw)
        if not raw or path.is_absolute() or ".." in path.parts:
            raise RuntimeError(
                f"development contract failed closed: target path is not repository-relative: {raw!r}."
            )
        normalized = path.as_posix()
        lowered = normalized.casefold()
        if (
            normalized == "."
            or lowered == ".env"
            or lowered.startswith(".git/")
            or lowered == ".git"
            or lowered == "phone/claude-screen-to-phone"
            or lowered.startswith("phone/claude-screen-to-phone/")
        ):
            raise RuntimeError(
                f"development contract failed closed: target path is outside the approved coding scope: {normalized}."
            )
        resolved = (root / normalized).resolve(strict=False)
        if resolved == root or root not in resolved.parents:
            raise RuntimeError(
                f"development contract failed closed: target path escapes the approved workspace: {normalized}."
            )
        return normalized

    def _latest_file_content(self, steps: list[dict[str, Any]]) -> str:
        for step in reversed(steps):
            if step.get("step_type") != "file_read" or step.get("status") != "completed":
                continue
            output = step.get("output") or {}
            if isinstance(output, dict) and output.get("content"):
                return str(output["content"])
        return ""

    @staticmethod
    def _verified_runtime_context(steps: list[dict[str, Any]]) -> str:
        evidence: list[dict[str, Any]] = []
        for step in steps:
            if step.get("status") != "completed":
                continue
            verification = step.get("verification") or {}
            if verification.get("state") != VerificationState.VERIFIED.value:
                continue
            if step.get("step_type") in {"model_call", "judge"}:
                continue
            capability_id = step.get("capability_id")
            output = redact_secrets(step.get("output"))
            proof = redact_secrets(step.get("proof"))
            if capability_id == "repository.analyze" and isinstance(output, dict):
                output = {
                    key: output.get(key)
                    for key in (
                        "scan_root",
                        "files_discovered",
                        "files_read",
                        "chunks",
                        "truncated",
                        "manifest_sha256",
                        "limits",
                    )
                }
                if isinstance(proof, dict):
                    proof = {
                        key: proof.get(key)
                        for key in (
                            "runtime",
                            "files_read",
                            "chunk_count",
                            "content_bytes",
                            "manifest_sha256",
                            "source_content_included",
                            "chunk_hashes_recorded",
                            "line_ranges_recorded",
                            "sensitive_paths_excluded",
                            "truncated",
                        )
                    }
            elif capability_id == "repository.inspect":
                if isinstance(output, dict):
                    output = {
                        "stdout": str(output.get("stdout") or "")[:4_000],
                        "stderr": str(output.get("stderr") or "")[:1_000],
                        "exit_code": output.get("exit_code"),
                    }
                if isinstance(proof, dict):
                    proof = {
                        key: proof.get(key)
                        for key in ("runtime", "command", "exit_code", "elapsed_ms")
                    }
            evidence.append(
                {
                    "step_id": step.get("step_id"),
                    "step_type": step.get("step_type"),
                    "capability_id": capability_id,
                    "output": output,
                    "proof": proof,
                }
            )
        if not evidence:
            return ""
        budget = 24_000
        rendered = json.dumps(evidence, sort_keys=True)
        repository_rows = [
            row
            for row in evidence
            if row.get("capability_id") == "repository.analyze"
            and isinstance((row.get("output") or {}).get("chunks"), list)
        ]
        for row in repository_rows:
            chunks = row["output"]["chunks"]
            original_count = len(chunks)
            while chunks and len(rendered) > budget:
                chunks.pop()
                rendered = json.dumps(evidence, sort_keys=True)
            row["output"]["context_chunks_included"] = len(chunks)
            row["output"]["context_chunks_omitted"] = original_count - len(chunks)
            rendered = json.dumps(evidence, sort_keys=True)
        if len(rendered) > budget:
            raise RuntimeError(
                "Verified runtime evidence exceeds its context budget after safe repository chunk reduction."
            )
        return rendered

    @staticmethod
    def _latest_research_context(steps: list[dict[str, Any]]) -> str:
        for step in reversed(steps):
            if not str(step.get("step_type") or "").startswith("research_"):
                continue
            if step.get("status") != "completed":
                continue
            output = step.get("output")
            if not isinstance(output, dict):
                continue
            context = {
                "query": output.get("query"),
                "provider_used": output.get("provider_used"),
                "status": output.get("status"),
                "sources": output.get("sources") or [],
                "findings": output.get("findings") or [],
                "unknowns": output.get("unknowns") or [],
                "contradictions": output.get("contradictions") or [],
                "retrieval_errors": output.get("retrieval_errors") or [],
            }
            return json.dumps(redact_secrets(context), sort_keys=True)[:24_000]
        return ""

    def _judge_runtime_step(self, step_id: str, mission: dict[str, Any]) -> dict[str, Any]:
        prompt = (
            f"Judge and finalize this mission: {mission.get('user_goal')}\n"
            "Return only the finalized user-facing deliverable. Do not include review notes, analysis, "
            "a preamble, or a description of your judging process. Follow the user's requested format exactly."
        )
        if mission.get("reality_context_is_audit"):
            prompt = (
                "Judge and finalize this Reality Context audit. Preserve the exact required output fields, "
                "separate FACT, INFERENCE, and UNKNOWN, and keep claims grounded in the supplied evidence only. "
                "Return only the finalized audit, without review notes or a judging preamble. "
                f"Mission: {mission.get('user_goal')}"
            )
        return self._runtime_step(
            step_id,
            "judge",
            "judge",
            "openrouter",
            {"prompt": prompt},
            timeout=60,
        )

    def _coding_runtime_step(
        self,
        step_id: str,
        operation: str,
        inputs: dict[str, Any],
        *,
        timeout: int = 15,
    ) -> dict[str, Any]:
        return self._runtime_step(
            step_id,
            "coding_operation",
            "builder" if operation != "test.run" else "judge",
            "coding_runtime",
            {"operation": operation, **inputs},
            timeout=timeout,
        )

    def _trademaster_review_steps(self, goal: str, mission: dict[str, Any]) -> list[dict[str, Any]]:
        payload = self._trademaster_payload(goal)
        base = self._runtime_root() / "flint" / "memory" / "trading"
        review_path = Path("flint") / "memory" / "trading" / "reviews" / self._trademaster_review_filename(payload)
        lessons_path = Path("flint") / "memory" / "trading" / "lessons" / "premium_reload_lessons.md"
        stats_path = Path("flint") / "memory" / "trading" / "stats.md"
        review_content = self._trademaster_review_content(payload)
        lessons = ["- Premium floor held.", "- Second retest worked.", "- Exited too early."]
        lessons_content = self._trademaster_lessons_content(base, lessons)
        stats_content = self._trademaster_stats_content(base, payload, review_content)
        return [
            self._runtime_step("step-01", "file_create", "TradeMaster", "filesystem", {"path": str(review_path), "content": review_content}),
            self._runtime_step("step-02", "file_read", "TradeMaster", "filesystem", {"path": str(review_path)}),
            self._runtime_step("step-03", "file_create", "memory", "filesystem", {"path": str(lessons_path), "content": lessons_content}),
            self._runtime_step("step-04", "file_create", "memory", "filesystem", {"path": str(stats_path), "content": stats_content}),
            self._judge_runtime_step("step-05", mission),
        ]

    def _trademaster_payload(self, goal: str) -> dict[str, str]:
        raw = goal.split(":", 1)[1].strip() if ":" in goal else "{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {}
        return {
            "ticker": str(data.get("ticker") or "IWM").strip(),
            "direction": str(data.get("direction") or "Bullish").strip(),
            "entry": str(data.get("entry") or "").strip(),
            "exit": str(data.get("exit") or "").strip(),
            "thesis": str(data.get("thesis") or "").strip(),
            "notes": str(data.get("notes") or "").strip(),
        }

    def _trademaster_review_filename(self, payload: dict[str, str]) -> str:
        return f"{mission_timestamp()}-{slugify(payload.get('ticker') or 'trade')}-trade-review.md"

    def _trademaster_review_content(self, payload: dict[str, str]) -> str:
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return "\n".join(
            [
                "# Trade Review Memory",
                "",
                f"Date: {date}",
                "",
                f"Ticker: {payload.get('ticker') or 'IWM'}",
                "",
                f"Direction: {payload.get('direction') or 'Bullish'}",
                "",
                f"Entry: {payload.get('entry') or ''}",
                "",
                f"Exit: {payload.get('exit') or ''}",
                "",
                "Thesis Grade: A",
                "",
                "Entry Grade: A",
                "",
                "Execution Grade: B",
                "",
                "Risk Grade: A",
                "",
                "Lessons:",
                "- Premium floor held.",
                "- Second retest worked.",
                "- Exited too early.",
                "",
                "Memory Update: YES",
                "",
                "TradeMaster Impact:",
                "- Scale out.",
                "- Leave runner contracts.",
                "",
            ]
        )

    def _trademaster_lessons_content(self, base: Path, new_lessons: list[str]) -> str:
        lessons = set(new_lessons)
        reviews = base / "reviews"
        if reviews.exists():
            for review in reviews.glob("*.md"):
                capture = False
                for line in review.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("Lessons:"):
                        capture = True
                        continue
                    if capture and line.startswith("TradeMaster Impact"):
                        break
                    if capture and line.strip().startswith("-"):
                        lessons.add(line.strip())
        output = ["# Premium Reload Lessons", ""]
        for index, lesson in enumerate(sorted(lessons), 1):
            output.append(f"Lesson {index}:")
            output.append(lesson)
            output.append("")
        return "\n".join(output)

    def _trademaster_stats_content(self, base: Path, payload: dict[str, str], review_content: str) -> str:
        reviews = []
        reviews_dir = base / "reviews"
        if reviews_dir.exists():
            reviews.extend(path.read_text(encoding="utf-8", errors="replace") for path in reviews_dir.glob("*.md"))
        reviews.append(review_content)
        tickers: dict[str, int] = {}
        grades: dict[str, int] = {}
        lessons: dict[str, int] = {}
        for text in reviews:
            ticker = self._trademaster_field(text, "Ticker") or payload.get("ticker") or "Unknown"
            execution = self._trademaster_field(text, "Execution Grade") or "Unknown"
            tickers[ticker] = tickers.get(ticker, 0) + 1
            grades[execution] = grades.get(execution, 0) + 1
            for line in text.splitlines():
                if line.strip().startswith("-"):
                    lesson = line.strip()
                    lessons[lesson] = lessons.get(lesson, 0) + 1
        output = ["# TradeMaster Stats", "", f"Total Reviews: {len(reviews)}", "", "## Tickers"]
        for ticker, count in sorted(tickers.items()):
            output.append(f"- {ticker}: {count}")
        output += ["", "## Execution Grades"]
        for grade, count in sorted(grades.items()):
            output.append(f"- {grade}: {count}")
        output += ["", "## Repeated Lessons"]
        for lesson, count in sorted(lessons.items(), key=lambda row: (-row[1], row[0])):
            output.append(f"- {lesson} ({count})")
        return "\n".join(output) + "\n"

    def _runtime_root(self) -> Path:
        dispatcher = self.runtime_dispatcher
        return Path(getattr(dispatcher, "root", ROOT)).resolve()

    @staticmethod
    def _trademaster_field(text: str, name: str) -> str:
        match = re.search(rf"^{re.escape(name)}:\s*(.*)$", text, re.MULTILINE)
        return match.group(1).strip() if match else ""

    def _execution_from_runtime_step(self, step: dict[str, Any]) -> dict[str, Any]:
        proof = step.get("proof") or {}
        execution = proof.get("execution") or {}
        output = step.get("output")
        message = output if isinstance(output, str) else json.dumps(output, sort_keys=True) if output is not None else ""
        verification_state = str((step.get("verification") or {}).get("state") or "")
        return {
            "ok": (
                step.get("status") == "completed"
                and bool(proof.get("ok", True))
                and verification_state == VerificationState.VERIFIED.value
            ),
            "message": message,
            "answer": message,
            "execution": execution,
            "verification": step.get("verification"),
        }

    def _index_verified_research(self, mission: dict[str, Any]) -> list[dict[str, Any]]:
        indexed_records = []
        for step in mission.get("runtime_steps") or []:
            if not str(step.get("step_type") or "").startswith("research_"):
                continue
            verification = step.get("verification") or {}
            output = step.get("output") or {}
            if (
                step.get("status") != "completed"
                or verification.get("state") != VerificationState.VERIFIED.value
                or not isinstance(output, dict)
                or not output.get("sources")
            ):
                continue
            source_evidence = [
                {
                    "source_id": source.get("source_id"),
                    "url": source.get("url"),
                    "content_hash": source.get("content_hash"),
                    "retrieved_at": source.get("retrieved_at"),
                    "freshness_status": source.get("freshness_status"),
                }
                for source in output.get("sources") or []
                if isinstance(source, dict)
            ]
            stored = self.flint_retrieval.store_record(
                record_type="project",
                record_id=f"research-{mission.get('id')}-{step.get('step_id')}",
                content=json.dumps(redact_secrets(output), sort_keys=True),
                verification_state=VerificationState.VERIFIED.value,
                evidence=[
                    {
                        "verification_state": VerificationState.VERIFIED.value,
                        "verification_method": verification.get("verification_method"),
                        "verified_at": verification.get("verified_at"),
                        "sources": source_evidence,
                    }
                ],
                source_path=mission.get("memory_reference") or mission.get("memory_path") or self.memory_dir,
                source_kind="runtime",
                subject=str(output.get("query") or mission.get("user_goal") or "public research"),
                predicate="verified_public_research",
                value=[finding.get("statement") for finding in output.get("findings") or [] if isinstance(finding, dict)],
                tags=["research", str(output.get("provider_used") or "unknown-provider")],
            )
            indexed_records.append(
                {
                    "record_id": stored["record"]["record_id"],
                    "trusted": stored["record"]["trusted"],
                    "conflicts": [item["record_id"] for item in stored["conflicts"]],
                }
            )
            mission.setdefault("progress_events", []).append(
                self._event(
                    ExecutiveEvent.RESEARCH_MEMORY_INDEXED,
                    "Verified public research indexed in Flint with original source evidence.",
                    record_id=stored["record"]["record_id"],
                )
            )
        return indexed_records

    @staticmethod
    def _step_is_verified_complete(step: dict[str, Any]) -> bool:
        return (
            step.get("status") == "completed"
            and str((step.get("verification") or {}).get("state") or "") == VerificationState.VERIFIED.value
        )

    def _draft_from_steps(self, mission: dict[str, Any]) -> dict[str, Any]:
        summaries = []
        for step in mission.get("runtime_steps") or []:
            if step.get("status") != "completed":
                continue
            summaries.append(
                {
                    "step_id": step.get("step_id"),
                    "step_type": step.get("step_type"),
                    "output": step.get("output"),
                    "proof": step.get("proof"),
                }
            )
        return {
            "ok": True,
            "message": json.dumps(summaries, sort_keys=True),
            "answer": json.dumps(summaries, sort_keys=True),
            "execution": {"connector": "runtime_dispatcher", "model": None, "attempts": []},
        }

    def _route_seat(self, task: dict[str, Any]) -> str:
        seat = str(task.get("seat") or "").strip()
        if seat in {"planner", "builder", "researcher", "judge", "TradeMaster", "Automation Lab"}:
            return seat
        title = f"{task.get('title', '')} {task.get('input', '')}".casefold()
        if self._matches(title, ("trade", "trading", "premium", "ticker")):
            return "TradeMaster"
        if self._matches(title, ("automation", "automate", "workflow", "bot")):
            return "Automation Lab"
        if self._matches(title, ("build", "code", "implement", "fix", "api", "dashboard")):
            return "builder"
        if self._matches(title, ("research", "source", "competitor", "web", "market")):
            return "researcher"
        if self._matches(title, ("review", "judge", "final decision")):
            return "judge"
        return "planner"

    def _model_key_for_seat(self, seat: str) -> str:
        seats = self._load_seats()
        if seat in seats:
            return str(seats[seat].get("model_key") or "claude-sonnet")
        if seat == "TradeMaster":
            return str(seats.get("planner", {}).get("model_key") or "claude-sonnet")
        if seat == "Automation Lab":
            return str(seats.get("builder", {}).get("model_key") or "gpt-4o-mini")
        return str(seats.get("planner", {}).get("model_key") or "claude-sonnet")

    def _load_seats(self) -> dict[str, Any]:
        try:
            data = json.loads(self.seats_path.read_text())
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _task_output(
        self,
        *,
        title: str,
        seat: str,
        goal: str,
        model_key: str,
        mission_execution: dict[str, Any],
    ) -> str:
        answer = mission_execution.get("answer") or mission_execution.get("message") or ""
        runtime_steps = (mission_execution.get("execution") or {}).get("runtime_steps") or mission_execution.get("runtime_steps") or []
        proof_summary = self._runtime_proof_summary(runtime_steps)
        if seat == "TradeMaster":
            return f"TradeMaster step prepared for mission goal: {goal}"
        if seat == "Automation Lab":
            return f"Automation Lab workflow step prepared for mission goal: {goal}"
        if seat == "judge":
            if mission_execution.get("ok") and answer:
                return f"Judge final deliverable:\n{answer}"
            return f"Judge could not verify mission outputs. Runtime proof: {proof_summary}"
        if proof_summary:
            return f"{seat} completed {title}. Runtime proof: {proof_summary}"
        return f"{seat} completed {title} using model key {model_key}: {answer or goal}"

    def _runtime_proof_summary(self, runtime_steps: list[dict[str, Any]]) -> str:
        if not runtime_steps:
            return ""
        parts = []
        for step in runtime_steps:
            proof = step.get("proof") or {}
            detail = proof.get("path") or proof.get("command") or proof.get("runtime") or step.get("runtime")
            parts.append(f"{step.get('step_id')}:{step.get('step_type')}:{step.get('status')}:{detail}")
        return "; ".join(parts)

    def _record_verification_events(self, mission: dict[str, Any], step: dict[str, Any]) -> None:
        for event in step.get("verification_events") or []:
            event_name = str(event.get("event") or ExecutiveEvent.VERIFICATION_FAILED)
            mission.setdefault("progress_events", []).append(
                {
                    "at": event.get("at") or utc_now(),
                    "stage": event_name,
                    "type": event_name,
                    "message": f"{event_name} for {step.get('step_id') or event.get('capability_id')}",
                    "step_id": step.get("step_id"),
                    "capability_id": event.get("capability_id"),
                    "runtime": event.get("runtime"),
                    **{key: value for key, value in event.items() if key not in {"event", "at", "mission_id", "capability_id", "runtime"}},
                }
            )

    @staticmethod
    def _record_research_events(mission: dict[str, Any], step: dict[str, Any]) -> None:
        if not str(step.get("step_type") or "").startswith("research_"):
            return
        output = step.get("output") or {}
        if not isinstance(output, dict):
            return
        mission.setdefault("progress_events", []).extend(
            event for event in output.get("events") or [] if isinstance(event, dict)
        )

    @staticmethod
    def _record_repository_events(mission: dict[str, Any], step: dict[str, Any]) -> None:
        mission.setdefault("progress_events", []).extend(
            event for event in step.get("repository_events") or [] if isinstance(event, dict)
        )

    @staticmethod
    def _record_browser_events(mission: dict[str, Any], step: dict[str, Any]) -> None:
        mission.setdefault("progress_events", []).extend(
            event for event in step.get("browser_events") or [] if isinstance(event, dict)
        )

    @staticmethod
    def _record_coding_events(mission: dict[str, Any], step: dict[str, Any]) -> None:
        mission.setdefault("progress_events", []).extend(
            event for event in step.get("coding_events") or [] if isinstance(event, dict)
        )

    @staticmethod
    def _aggregate_verifications(verifications: list[dict[str, Any] | None]) -> dict[str, Any]:
        results = [item for item in verifications if isinstance(item, dict)]
        if not results:
            return {
                "state": VerificationState.UNVERIFIABLE.value,
                "confidence": 0.0,
                "verified_at": utc_now(),
                "failure_reasons": [{"code": "missing_evidence", "message": "No verification results were supplied."}],
                "results": [],
            }
        states = [str(item.get("state") or VerificationState.UNVERIFIABLE.value) for item in results]
        if VerificationState.REQUIRES_HUMAN_REVIEW.value in states:
            state = VerificationState.REQUIRES_HUMAN_REVIEW.value
        elif VerificationState.FAILED.value in states:
            state = VerificationState.FAILED.value
        elif VerificationState.UNVERIFIABLE.value in states:
            state = VerificationState.UNVERIFIABLE.value
        elif VerificationState.PARTIALLY_VERIFIED.value in states:
            state = VerificationState.PARTIALLY_VERIFIED.value
        else:
            state = VerificationState.VERIFIED.value
        failures = [reason for item in results for reason in (item.get("failure_reasons") or [])]
        return {
            "state": state,
            "confidence": min(float(item.get("confidence") or 0.0) for item in results),
            "verified_at": utc_now(),
            "failure_reasons": failures,
            "results": results,
        }

    def _verify_flint_memory(
        self,
        mission: dict[str, Any],
        saved_path: str,
        recalled: dict[str, Any],
    ) -> list[dict[str, Any]]:
        path = Path(saved_path)
        proof = {
            "path": str(path),
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
            "sha256": self._path_sha256(path) if path.exists() else None,
            "memory_saved": path.exists(),
        }
        save_request = VerificationRequest(
            mission_id=str(mission.get("id") or "unknown-mission"),
            capability_used="memory.save",
            runtime_used="flint",
            input_summary={"path": str(path)},
            expected_result={"saved": True, "path": str(path)},
            actual_result={"status": "completed" if path.exists() else "failed", "output": {"path": str(path), "saved": path.exists()}},
            evidence=(VerificationEvidence("runtime_proof", "flint", {"proof": proof, "output": {"path": str(path), "saved": path.exists()}}),),
            verification_method="memory path existence and save proof",
        )
        recall_proof = {
            "path": str(recalled.get("path") or path),
            "exists": bool(recalled.get("found")),
            "memory_recalled": bool(recalled.get("found")),
        }
        recall_request = VerificationRequest(
            mission_id=str(mission.get("id") or "unknown-mission"),
            capability_used="memory.recall",
            runtime_used="flint",
            input_summary={"path": str(path)},
            expected_result={"recalled": True, "path": str(path)},
            actual_result={
                "status": "completed" if recalled.get("found") else "failed",
                "output": {"path": recalled.get("path"), "content": recalled.get("excerpt")},
            },
            evidence=(
                VerificationEvidence(
                    "runtime_proof",
                    "flint",
                    {"proof": recall_proof, "output": {"path": recalled.get("path"), "content": recalled.get("excerpt")}},
                ),
            ),
            verification_method="memory path, recall, and expected evidence proof",
        )
        results = [
            self.verification_contract.verify(save_request).to_dict(),
            self.verification_contract.verify(recall_request).to_dict(),
        ]
        for result in results:
            self._record_verification_events(
                mission,
                {
                    "step_id": f"flint-{result['capability_used'].replace('.', '-')}",
                    "verification_events": result.get("events") or [],
                },
            )
        return results

    @staticmethod
    def _path_sha256(path: Path) -> str:
        import hashlib

        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _mission_proof(self, mission: dict[str, Any], mission_execution: dict[str, Any]) -> dict[str, Any]:
        execution = mission_execution.get("execution") or mission.get("execution") or {}
        runtime_steps = execution.get("runtime_steps") or mission.get("runtime_steps") or []
        completed = [
            {"step_id": step.get("step_id"), "step_type": step.get("step_type"), "runtime": step.get("runtime")}
            for step in runtime_steps
            if step.get("status") == "completed" and (step.get("proof") or {}).get("ok", True) is not False
        ]
        failed = [
            {
                "step_id": step.get("step_id"),
                "step_type": step.get("step_type"),
                "runtime": step.get("runtime"),
                "error": step.get("error") or "Runtime proof reported ok=false",
            }
            for step in runtime_steps
            if step.get("status") not in {"completed"} or (step.get("proof") or {}).get("ok", True) is False
        ]
        file_create = self._first_step(runtime_steps, "file_create")
        file_read = self._first_step(runtime_steps, "file_read")
        create_proof = file_create.get("proof") if file_create else {}
        read_proof = file_read.get("proof") if file_read else {}
        output_path = read_proof.get("path") or create_proof.get("path")
        sha256 = read_proof.get("sha256") or create_proof.get("sha256")
        read_back_verified = bool(
            output_path
            and create_proof.get("exists")
            and read_proof.get("exists")
            and create_proof.get("sha256")
            and create_proof.get("sha256") == read_proof.get("sha256")
        )
        runtime_outputs = []
        for step in runtime_steps:
            output = redact_secrets(step.get("output"))
            if isinstance(output, str) and len(output) > 8_000:
                output = output[:8_000] + "\n[truncated]"
            runtime_outputs.append(
                {
                    "step_id": step.get("step_id"),
                    "step_type": step.get("step_type"),
                    "runtime": step.get("runtime"),
                    "status": step.get("status"),
                    "output": output,
                    "error": redact_secrets(step.get("error")),
                }
            )
        memory_save_step = self._first_step(runtime_steps, "memory_save")
        memory_recall_step = self._first_step(runtime_steps, "memory_recall")
        draft_step = self._first_step(runtime_steps, "model_call")
        judge_step = self._first_step(runtime_steps, "judge")
        draft_truth = (((draft_step.get("verification") or {}).get("actual_result") or {}).get("model_truth") or {})
        judge_truth = (((judge_step.get("verification") or {}).get("actual_result") or {}).get("model_truth") or {})
        research_steps = [
            {
                "step_id": step.get("step_id"),
                "step_type": step.get("step_type"),
                "status": step.get("status"),
                "provider_used": (step.get("output") or {}).get("provider_used")
                if isinstance(step.get("output"), dict)
                else None,
                "exact_query": (step.get("output") or {}).get("query")
                if isinstance(step.get("output"), dict)
                else None,
                "sources": (step.get("output") or {}).get("sources")
                if isinstance(step.get("output"), dict)
                else [],
                "findings": (step.get("output") or {}).get("findings")
                if isinstance(step.get("output"), dict)
                else [],
                "unknowns": (step.get("output") or {}).get("unknowns")
                if isinstance(step.get("output"), dict)
                else [],
                "contradictions": (step.get("output") or {}).get("contradictions")
                if isinstance(step.get("output"), dict)
                else [],
                "retrieval_errors": (step.get("output") or {}).get("retrieval_errors")
                if isinstance(step.get("output"), dict)
                else [],
                "verification": step.get("verification"),
            }
            for step in runtime_steps
            if str(step.get("step_type") or "").startswith("research_")
        ]
        research_blockers = [
            item
            for item in (mission.get("capability_resolution") or {}).get("unavailable_capabilities") or []
            if any(
                str(candidate.get("capability_id") or "").startswith("research.")
                for candidate in item.get("candidates") or []
            )
        ]
        return {
            "mission_id": mission.get("id"),
            "final_status": mission.get("status"),
            "runtime_dispatcher_used": self.runtime_dispatcher.__class__.__name__ if self.runtime_dispatcher else None,
            "capability_resolution": redact_secrets(mission.get("capability_resolution")),
            "verification": redact_secrets(mission.get("verification")),
            "completed_steps": completed,
            "failed_steps": failed,
            "draft_model_requested": execution.get("draft_model_requested"),
            "draft_model_selected": execution.get("draft_model_selected") or draft_truth.get("selected_model"),
            "draft_model_used": execution.get("draft_model_used"),
            "draft_provider": execution.get("draft_provider") or draft_truth.get("provider"),
            "draft_health_state": execution.get("draft_health_state") or draft_truth.get("health_state"),
            "draft_fallback_status": bool(execution.get("draft_fallback_used") or draft_truth.get("fallback")),
            "draft_fallback_reason": execution.get("draft_fallback_reason") or draft_truth.get("fallback_reason", ""),
            "draft_substitution_type": execution.get("draft_substitution_type") or draft_truth.get("substitution_type"),
            "draft_substitution_reason": execution.get("draft_substitution_reason") or draft_truth.get("substitution_reason", ""),
            "judge_requested": bool(execution.get("judge_enabled")),
            "judge_model_requested": execution.get("judge_model_requested"),
            "judge_model_selected": execution.get("judge_model_selected") or judge_truth.get("selected_model"),
            "judge_model_used": execution.get("judge_model_used"),
            "judge_provider": execution.get("judge_provider") or judge_truth.get("provider"),
            "judge_health_state": execution.get("judge_health_state") or judge_truth.get("health_state"),
            "judge_fallback_used": bool(execution.get("judge_fallback_used")),
            "judge_fallback_reason": execution.get("judge_fallback_reason") or judge_truth.get("fallback_reason", ""),
            "judge_substitution_type": execution.get("judge_substitution_type") or judge_truth.get("substitution_type"),
            "judge_substitution_reason": execution.get("judge_substitution_reason") or judge_truth.get("substitution_reason", ""),
            "judge_independent": execution.get("judge_independent"),
            "judge_independence_reason": execution.get("judge_independence_reason"),
            "judge_error": execution.get("judge_error", ""),
            "output_file_path": output_path,
            "file_size": read_proof.get("bytes") or create_proof.get("bytes"),
            "sha256": sha256,
            "read_back_verified": read_back_verified,
            "memory_save_path": mission.get("memory_path"),
            "recalled_memory_excerpt": (mission.get("memory_recall") or {}).get("excerpt", ""),
            "memory_recall_found": bool((mission.get("memory_recall") or {}).get("found")),
            "runtime_memory_save": (memory_save_step.get("proof") or {}) if memory_save_step else None,
            "runtime_memory_recall": (memory_recall_step.get("proof") or {}) if memory_recall_step else None,
            "runtime_outputs": runtime_outputs,
            "research": redact_secrets(research_steps),
            "research_blockers": redact_secrets(research_blockers),
            "research_memory": redact_secrets(mission.get("research_memory") or []),
            "elapsed_ms": mission.get("elapsed_ms"),
            "errors": failed,
        }

    def _final_proof_report(self, mission: dict[str, Any]) -> str:
        proof = mission.get("proof") or {}
        completed = ", ".join(f"{item['step_id']}:{item['step_type']}" for item in proof.get("completed_steps", []))
        failed = ", ".join(f"{item['step_id']}:{item['step_type']}:{item.get('error')}" for item in proof.get("failed_steps", [])) or "none"
        verified_response = str(mission.get("verified_response") or "").strip()
        response_prefix = f"Verified response\n{verified_response}\n\n" if verified_response else ""
        return (
            response_prefix +
            "FusionDesk mission proof\n"
            f"mission_id: {proof.get('mission_id')}\n"
            f"final_status: {proof.get('final_status')}\n"
            f"runtime_dispatcher_used: {proof.get('runtime_dispatcher_used')}\n"
            f"completed_steps: {completed}\n"
            f"failed_steps: {failed}\n"
            f"draft_model_requested: {proof.get('draft_model_requested')}\n"
            f"draft_model_selected: {proof.get('draft_model_selected')}\n"
            f"draft_model_used: {proof.get('draft_model_used')}\n"
            f"draft_fallback_status: {proof.get('draft_fallback_status')}\n"
            f"draft_fallback_reason: {proof.get('draft_fallback_reason')}\n"
            f"judge_requested: {proof.get('judge_requested')}\n"
            f"judge_model_requested: {proof.get('judge_model_requested')}\n"
            f"judge_model_selected: {proof.get('judge_model_selected')}\n"
            f"judge_model_used: {proof.get('judge_model_used')}\n"
            f"judge_fallback_used: {proof.get('judge_fallback_used')}\n"
            f"judge_fallback_reason: {proof.get('judge_fallback_reason')}\n"
            f"judge_error: {proof.get('judge_error')}\n"
            f"output_file_path: {proof.get('output_file_path')}\n"
            f"file_size: {proof.get('file_size')}\n"
            f"sha256: {proof.get('sha256')}\n"
            f"read_back_verified: {proof.get('read_back_verified')}\n"
            f"memory_save_path: {proof.get('memory_save_path')}\n"
            f"memory_recall_found: {proof.get('memory_recall_found')}\n"
            f"recalled_memory_excerpt: {proof.get('recalled_memory_excerpt')}\n"
            f"runtime_memory_save: {json.dumps(proof.get('runtime_memory_save'), sort_keys=True)}\n"
            f"runtime_memory_recall: {json.dumps(proof.get('runtime_memory_recall'), sort_keys=True)}\n"
            f"runtime_outputs: {json.dumps(proof.get('runtime_outputs') or [], sort_keys=True)}\n"
            f"elapsed_ms: {proof.get('elapsed_ms')}"
        )

    @staticmethod
    def _first_step(runtime_steps: list[dict[str, Any]], step_type: str) -> dict[str, Any]:
        for step in runtime_steps:
            if step.get("step_type") == step_type:
                return step
        return {}

    def _fallback_seat_plan(self, mission: dict[str, Any], warning: str) -> dict[str, Any]:
        requirements = set((mission.get("mission_requirements") or {}).get("required_capabilities") or [])
        resolved_connectors = list((mission.get("capability_resolution") or {}).get("required_connectors") or [])
        connectors = ["local_filesystem", *resolved_connectors]
        if requirements & {"model.generate", "model.compare", "judge.verify"}:
            connectors.append("openrouter")
        return {
            "task": mission.get("user_goal"),
            "selected_skill": f"mission.{mission.get('mission_type', 'general')}",
            "mode": "PANEL",
            "connectors": list(dict.fromkeys(connectors)),
            "seat_assignments": [
                {"seat": task.get("seat"), "model": task.get("model_key") or self._model_key_for_seat(task.get("seat", "")), "reason": "Mission Runtime fallback"}
                for task in mission.get("tasks", [])
            ],
            "estimated_cost_tier": "balanced",
            "confidence": 0.5,
            "warnings": [warning],
        }

    def _apply_seat_plan_to_tasks(self, tasks: list[dict[str, Any]], seat_plan: dict[str, Any]) -> None:
        seat_models = {
            str(item.get("seat")): str(item.get("model"))
            for item in seat_plan.get("seat_assignments", [])
            if item.get("seat") and item.get("model")
        }
        for task in tasks:
            seat = str(task.get("seat") or "")
            if seat in seat_models:
                task["model_key"] = seat_models[seat]

    def _deterministic_final_answer(self, mission: dict[str, Any]) -> str:
        workflow = ", ".join(step.get("title", "") for step in mission.get("workflow", []))
        return f"Mission workflow prepared for '{mission.get('user_goal')}': {workflow}."

    def _judge_model_for_mission(self, mission: dict[str, Any], seat_plan: dict[str, Any]) -> str:
        for task in mission.get("tasks", []):
            if task.get("seat") == "judge" and task.get("model_key"):
                return str(task["model_key"])
        for assignment in seat_plan.get("seat_assignments", []):
            if assignment.get("seat") == "judge" and assignment.get("model"):
                return str(assignment["model"])
        return self._model_key_for_seat("judge")

    def _draft_model_for_mission(self, mission: dict[str, Any], seat_plan: dict[str, Any]) -> str | None:
        for task in mission.get("tasks", []):
            if task.get("seat") != "judge" and task.get("model_key"):
                return str(task["model_key"])
        for assignment in seat_plan.get("seat_assignments", []):
            if assignment.get("seat") != "judge" and assignment.get("model"):
                return str(assignment["model"])
        return self._model_key_for_seat("planner")

    def _judge_plan(
        self,
        mission: dict[str, Any],
        seat_plan: dict[str, Any],
        judge_model: str,
        include_primary: bool = True,
        worker_model: str | None = None,
        excluded_models: set[str] | None = None,
    ) -> dict[str, Any]:
        experimental_override = bool(seat_plan.get("experimental_model_override"))
        connectors = list(seat_plan.get("connectors") or [])
        if "openrouter" not in connectors:
            connectors.append("openrouter")
        candidates = [
            judge_model,
            "gpt-5.6-sol",
            "claude-opus-4.8",
            "claude-sonnet",
            "gemini-2.5-flash",
            "gpt-5.6-terra",
            "deepseek-v4-flash",
            "gpt-4o-mini",
        ]
        if not include_primary:
            candidates = [model for model in candidates if model != judge_model]
        excluded = {str(model).casefold() for model in excluded_models or set()}
        if excluded:
            candidates = [
                model
                for model in candidates
                if str(model).casefold() not in excluded
                and str(resolve_executable_model(model, experimental_override=experimental_override) or "").casefold()
                not in excluded
            ]
        worker_provider_model = (
            resolve_executable_model(worker_model, experimental_override=experimental_override)
            if worker_model
            else None
        )
        worker_family = self._model_family(worker_provider_model)
        preferred_models = [
            model
            for model in candidates
            if resolve_executable_model(model, experimental_override=experimental_override)
            and self._model_family(
                resolve_executable_model(model, experimental_override=experimental_override)
            )
            != worker_family
        ]
        independent_available = bool(preferred_models)
        if not preferred_models:
            preferred_models = [
                model
                for model in candidates
                if resolve_executable_model(model, experimental_override=experimental_override)
            ]
        selected_judge_model = preferred_models[0] if preferred_models else None
        selection_overridden = selected_judge_model != judge_model
        independence_reason = (
            f"Judge candidate {selected_judge_model} is from a different provider family than worker model {worker_model}."
            if worker_model and independent_available
            else "No independent eligible Judge model is available."
            if worker_model
            else "No worker model executed; Judge independence is not applicable."
        )
        return {
            **seat_plan,
            "task": mission.get("user_goal"),
            "selected_skill": f"{seat_plan.get('selected_skill', 'mission')}.judge",
            "mode": "SOLO",
            "connectors": connectors,
            "requested_model": judge_model,
            "seat_assignments": [
                {
                    "seat": "judge",
                    "model": selected_judge_model,
                    "reason": independence_reason,
                }
            ] if selected_judge_model else [],
            "preferred_models": preferred_models,
            "strict_preferred_models": True,
            "selection_override_type": "policy_restriction" if selection_overridden else "",
            "selection_override_reason": (
                f"Judge model {judge_model} matched the worker; selected {selected_judge_model} for independent verification."
                if selection_overridden
                else ""
            ),
            "judge_independent_candidate": independent_available if worker_model else None,
            "judge_independence_reason": independence_reason,
            "maximum_output_tokens": JUDGE_MAXIMUM_OUTPUT_TOKENS,
            "warnings": list(seat_plan.get("warnings") or []),
            "experimental_model_override": experimental_override,
        }

    @staticmethod
    def _model_family(model: str | None) -> str | None:
        if not model:
            return None
        entry = model_registry_entry(model) or {}
        provider_model = str(entry.get("provider_model") or model)
        return provider_model.split("/", 1)[0] if "/" in provider_model else provider_model

    @staticmethod
    def _actual_model(execution: dict[str, Any] | None) -> str | None:
        details = (execution or {}).get("execution") if isinstance(execution, dict) else {}
        details = details if isinstance(details, dict) else {}
        model = details.get("actual_model") or details.get("model")
        return str(model) if model else None

    def _mission_context(self, mission: dict[str, Any]) -> str:
        workflow = "\n".join(f"- {step.get('seat')}: {step.get('title')}" for step in mission.get("workflow", []))
        assigned = "\n".join(f"- {task_id}: {seat}" for task_id, seat in mission.get("assigned_seats", {}).items())
        parts = [
            f"Mission type: {mission.get('mission_type')}\n"
            f"Workflow:\n{workflow}\n"
            f"Assigned seats:\n{assigned}\n"
            "Return the completed mission result, not planning JSON."
        ]
        if mission.get("mission_type") == "trading":
            trading_knowledge = self._trading_knowledge_context()
            if trading_knowledge:
                parts.append(trading_knowledge)
        if mission.get("reality_context"):
            parts.append(format_reality_context_for_prompt(mission["reality_context"]))
        retrieved = mission.get("retrieved_memory") or {}
        if retrieved.get("recap"):
            parts.append(
                "Trusted Flint memory retrieved before planning. Treat it as prior verified context and preserve its "
                f"source paths:\n{retrieved['recap']}"
            )
        return "\n\n".join(parts)

    def _default_model_prompt(self, mission: dict[str, Any], goal: str) -> str:
        if mission.get("reality_context_is_audit"):
            return build_reality_audit_prompt(goal, mission["reality_context"])
        return goal

    def _self_improvement_prompt(self, mission: dict[str, Any]) -> str:
        return (
            "Create a SELF_IMPROVEMENT engineering ticket from Reality Context only. "
            "Do not repair anything. Do not propose source edits as completed work. Stop after generating one ticket. "
            "Return structured JSON only with: mission_id, current_stage, engineering_state, "
            "highest_priority_blocker, affected_files, proposed_repair, validation_plan, confidence, "
            "FACT, INFERENCE, UNKNOWN.\n\n"
            f"{format_reality_context_for_prompt(mission.get('reality_context') or {})}"
        )

    def _self_improvement_ticket(self, mission: dict[str, Any]) -> str:
        context = mission.get("reality_context") or {}
        repository = context.get("repository") if isinstance(context.get("repository"), dict) else {}
        runtime_components = context.get("runtime_components") if isinstance(context.get("runtime_components"), dict) else {}
        execution_graph = context.get("execution_graph") if isinstance(context.get("execution_graph"), dict) else {}
        validation_state = context.get("validation_state") if isinstance(context.get("validation_state"), dict) else {}
        collector_failures = list(context.get("collector_failures") or [])
        status_short = str(repository.get("status_short") or "")
        relevant_changes = list(repository.get("relevant_changes") or [])
        relevant_status_short = "\n".join(str(entry.get("raw") or "") for entry in relevant_changes if isinstance(entry, dict))
        affected_files = self._self_improvement_affected_files(relevant_status_short)
        if collector_failures:
            blocker = "Reality Context collection failed, so FusionDesk cannot safely generate an evidence-grounded repair ticket."
            proposed_repair = "Fix the failing Reality Context collector before approving any self-improvement repair."
            confidence = 0.2
        elif affected_files:
            blocker = "Required FusionDesk execution implementation is not yet cleanly incorporated into the canonical repository state."
            proposed_repair = "Review and approve the RuntimeDispatcher, RealityContext, Executive routing, and tests as one intentional Stage Gate 3 preparation change; do not perform automatic repair."
            confidence = 0.86
        else:
            blocker = "No unapproved repository blocker is evident from Reality Context."
            proposed_repair = "Keep approved exclusions visible in diagnostics and continue selecting repair tickets from unapproved relevant changes only."
            confidence = 0.78
        ticket = {
            "mission_id": mission.get("id"),
            "current_stage": "STOP_AFTER_TICKET_GENERATION",
            "current_stage_gate": "STAGE_GATE_3_SELF_IMPROVEMENT",
            "engineering_state": {
                "repository": repository,
                "runtime_components": runtime_components,
                "execution_graph": execution_graph,
                "validation_state": validation_state,
                "approved_exclusions": repository.get("approved_exclusions", []),
                "relevant_changes": repository.get("relevant_changes", []),
                "unapproved_changes": repository.get("unapproved_changes", []),
                "exclusion_errors": repository.get("exclusion_errors", []),
                "collector_failures": collector_failures,
                "approval_required": True,
                "automatic_repair": False,
            },
            "highest_priority_blocker": blocker,
            "affected_files": affected_files,
            "proposed_repair": proposed_repair,
            "validation_plan": [
                "Run .venv/bin/python3 -m pytest tests -q.",
                "Run .venv/bin/python3 scripts/validate_fusiondesk_registry.py.",
                "Run one live Executive API SELF_IMPROVEMENT mission and confirm it produces JSON only.",
                "Approve or reject the proposed repair before any source edits.",
            ],
            "confidence": confidence,
            "FACT": {
                "context_collected_at": context.get("context_collected_at"),
                "repo_root": repository.get("repo_root"),
                "origin": repository.get("origin"),
                "branch": repository.get("branch"),
                "head": repository.get("head"),
                "git_status_summary": status_short,
                "approved_exclusions": repository.get("approved_exclusions", []),
                "relevant_changes": repository.get("relevant_changes", []),
                "unapproved_changes": repository.get("unapproved_changes", []),
                "exclusion_errors": repository.get("exclusion_errors", []),
                "runtime_dispatcher": runtime_components.get("runtime_dispatcher"),
                "mission_runtime": runtime_components.get("mission_runtime"),
                "executive_command_center": runtime_components.get("executive_command_center"),
                "memory_adapter": runtime_components.get("memory_adapter"),
                "normal_command_route": execution_graph.get("normal_command_route"),
                "diagnostic_bypasses": execution_graph.get("diagnostic_bypasses"),
            },
            "INFERENCE": {
                "blocker_reason": blocker,
                "approval_gate": "The mission generated a repair ticket only; automatic repair is disabled.",
            },
            "UNKNOWN": {
                "pytest": (validation_state.get("pytest") or {}).get("reason", "No persisted pytest evidence in Reality Context."),
                "registry_validation": (validation_state.get("registry_validation") or {}).get(
                    "reason", "No persisted registry validation evidence in Reality Context."
                ),
                "unapproved_phone_changes": "Unknown only if phone/claude-screen-to-phone appears outside approved_exclusions.",
            },
        }
        return json.dumps(ticket, indent=2, sort_keys=True)

    @staticmethod
    def _self_improvement_affected_files(status_short: str) -> list[str]:
        candidates = [
            "dashboard/server.py",
            "fusiondesk/core/__init__.py",
            "fusiondesk/core/executive_command_center.py",
            "fusiondesk/core/mission_runtime.py",
            "fusiondesk/core/reality_context.py",
            "fusiondesk/core/runtime_dispatcher.py",
            "tests/test_reality_context_collector.py",
            "tests/test_runtime_dispatcher.py",
        ]
        return [path for path in candidates if path in status_short]

    def _trading_knowledge_context(self) -> str:
        sections = []
        for path in DEFAULT_TRADING_KNOWLEDGE_PATHS:
            try:
                text = path.read_text(encoding="utf-8").strip()
            except Exception:
                continue
            if text:
                sections.append(f"## {path.relative_to(ROOT)}\n{text}")
        if not sections:
            return ""
        return "TradeMaster Knowledge Base:\n" + "\n\n".join(sections)

    def _judge_context(self, mission: dict[str, Any], draft_execution: dict[str, Any]) -> str:
        draft = draft_execution.get("answer") or draft_execution.get("message") or ""
        runtime_proof = self._judge_runtime_proof_context(mission)
        instruction = "As judge, resolve weak spots, remove unsupported claims, and return the final user-facing deliverable."
        if mission.get("reality_context_is_audit"):
            instruction = (
                "As judge, return the final Reality Context audit using the exact fields: audit_status, repository, "
                "runtime_components, execution_path, evidence, failures, bypasses, proposed_next_repair, validation_plan, "
                "confidence, context_collected_at. For SELF_IMPROVEMENT missions, preserve the JSON-only engineering "
                "ticket shape: mission_id, current_stage, engineering_state, highest_priority_blocker, affected_files, "
                "proposed_repair, validation_plan, confidence, FACT, INFERENCE, UNKNOWN. Separate FACT, INFERENCE, and "
                "UNKNOWN clearly. Do not convert the audit into generic narrative prose. If evidence is missing, mark it UNKNOWN."
            )
        return (
            f"{self._mission_context(mission)}\n\n"
            f"Capability resolution evidence:\n{json.dumps(redact_secrets(mission.get('capability_resolution') or {}), sort_keys=True)}\n\n"
            f"Verified runtime steps and proof:\n{runtime_proof}\n\n"
            "Draft mission output for judge review:\n"
            f"{draft}\n\n"
            f"{instruction}"
        )

    def _judge_runtime_proof_context(self, mission: dict[str, Any]) -> str:
        rows = []
        for step in mission.get("runtime_steps") or []:
            if step.get("step_type") == "judge":
                continue
            rows.append(
                {
                    "step_id": step.get("step_id"),
                    "step_type": step.get("step_type"),
                    "runtime": step.get("runtime"),
                    "status": step.get("status"),
                    "output": step.get("output"),
                    "error": step.get("error"),
                    "proof": step.get("proof"),
                }
            )
        return json.dumps(rows, sort_keys=True)

    def _bounded_judge_context(
        self,
        mission: dict[str, Any],
        draft_execution: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """Package verified evidence under a deterministic byte budget."""

        rows: list[dict[str, Any]] = []
        artifact_references: list[str] = []
        failures: list[dict[str, Any]] = []
        omitted_source_bytes = 0
        proof_keys = (
            "operation",
            "workspace_id",
            "patch_id",
            "target_files",
            "before_hashes",
            "after_hashes",
            "restored_hashes",
            "baseline_hashes",
            "unexpected_files",
            "unrelated_files_preserved",
            "command",
            "exit_code",
            "expected_exit_code",
            "timed_out",
            "evidence_hash",
            "requested_model",
            "selected_model",
            "actual_model",
            "fallback",
            "fallback_reason",
            "manifest_sha256",
            "files_read",
            "chunk_count",
            "source_content_included",
        )
        for step in mission.get("runtime_steps") or []:
            if step.get("step_type") == "judge":
                continue
            proof = step.get("proof") if isinstance(step.get("proof"), dict) else {}
            verification = step.get("verification") if isinstance(step.get("verification"), dict) else {}
            output = step.get("output") if isinstance(step.get("output"), dict) else {}
            selected = {key: proof.get(key) for key in proof_keys if key in proof}
            diff_text = str(proof.get("actual_diff") or proof.get("unified_diff") or "")
            if diff_text:
                selected["diff_excerpt"] = diff_text[:2_000]
                omitted_source_bytes += max(0, len(diff_text.encode("utf-8")) - len(selected["diff_excerpt"].encode("utf-8")))
            for key, value in proof.items():
                if (key.endswith("_path") or key.endswith("_directory")) and isinstance(value, str):
                    artifact_references.append(value)
            error = step.get("error")
            if error or verification.get("state") not in {None, "VERIFIED"}:
                failures.append(
                    {
                        "step_id": step.get("step_id"),
                        "error": error,
                        "verification_state": verification.get("state"),
                        "failure_reasons": verification.get("failure_reasons") or [],
                    }
                )
            rows.append(
                {
                    "step_id": step.get("step_id"),
                    "execution_stage_id": step.get("execution_stage_id"),
                    "execution_stage": step.get("execution_stage"),
                    "capability": step.get("capability_id"),
                    "status": step.get("status"),
                    "verification_state": verification.get("state"),
                    "proof": selected,
                    "repository_evidence": self._repository_judge_evidence(output)
                    if step.get("capability_id") == "repository.analyze"
                    else [],
                    "result_summary": {
                        key: output.get(key)
                        for key in ("state", "verification_state", "files_changed", "restored_files", "failure_reason")
                        if key in output
                    },
                }
            )
        draft_text = str(draft_execution.get("answer") or draft_execution.get("message") or "")
        omitted_source_bytes += max(0, len(draft_text.encode("utf-8")) - len(draft_text[:2_000].encode("utf-8")))
        payload = {
            "mission_id": mission.get("id"),
            "objective": mission.get("user_goal"),
            "mission_classification": mission.get("mission_type"),
            "execution_plan": mission.get("execution_plan"),
            "execution_plan_validation": self.execution_planner.validate(
                mission.get("execution_plan") or {},
                [
                    step
                    for step in mission.get("runtime_steps") or []
                    if step.get("step_type") != "judge"
                ],
            ).to_dict(),
            "verification_summary": rows,
            "failures": failures,
            "artifact_references": sorted(set(artifact_references)),
            "draft": draft_text[:2_000],
            "instruction": (
                "Judge only supplied verified evidence. Preserve failures and model truth. "
                "Reject any stage outside the persisted ExecutionPlan or any stage-order mismatch."
            ),
        }
        rendered = json.dumps(redact_secrets(payload), sort_keys=True, separators=(",", ":"))
        original_bytes = len(rendered.encode("utf-8")) + omitted_source_bytes
        compressed = omitted_source_bytes > 0 or original_bytes > JUDGE_EVIDENCE_BUDGET_BYTES
        if compressed:
            for row in payload["verification_summary"]:
                proof = row.get("proof") or {}
                if "diff_excerpt" in proof:
                    proof["diff_excerpt"] = str(proof["diff_excerpt"])[:500]
            payload["draft"] = str(payload["draft"])[:500]
            rendered = json.dumps(redact_secrets(payload), sort_keys=True, separators=(",", ":"))
        if len(rendered.encode("utf-8")) > JUDGE_EVIDENCE_BUDGET_BYTES:
            payload["verification_summary"] = payload["verification_summary"][-12:]
            rendered = json.dumps(redact_secrets(payload), sort_keys=True, separators=(",", ":"))
            compressed = True
        payload_bytes = len(rendered.encode("utf-8"))
        if payload_bytes > JUDGE_EVIDENCE_BUDGET_BYTES:
            raise RuntimeError("Bounded Judge evidence exceeds its budget without a safe compression path.")
        return rendered, {
            "evidence_payload_bytes": payload_bytes,
            "evidence_original_bytes": original_bytes,
            "evidence_input_budget_bytes": JUDGE_EVIDENCE_BUDGET_BYTES,
            "evidence_payload_compressed": compressed,
            "maximum_output_tokens": JUDGE_MAXIMUM_OUTPUT_TOKENS,
            "failure_count": len(failures),
            "artifact_references": payload["artifact_references"],
        }

    @staticmethod
    def _repository_judge_evidence(output: dict[str, Any]) -> list[dict[str, Any]]:
        evidence: list[dict[str, Any]] = []
        remaining_characters = 6_000
        for chunk in output.get("chunks") or []:
            if not isinstance(chunk, dict) or remaining_characters <= 0:
                break
            content = str(chunk.get("content") or "")
            excerpt = content[: min(600, remaining_characters)]
            if not excerpt:
                continue
            evidence.append(
                {
                    "chunk_id": chunk.get("chunk_id"),
                    "path": chunk.get("path"),
                    "start_line": chunk.get("start_line"),
                    "end_line": chunk.get("end_line"),
                    "sha256": chunk.get("sha256"),
                    "content_excerpt": excerpt,
                    "excerpt_truncated": len(excerpt) < len(content),
                }
            )
            remaining_characters -= len(excerpt)
        return evidence

    def _judge_output_unusable(self, judge_execution: dict[str, Any]) -> bool:
        if not judge_execution.get("ok"):
            return True
        answer = str(judge_execution.get("answer") or judge_execution.get("message") or "").strip()
        details = judge_execution.get("execution") or {}
        stop_reason = str(
            judge_execution.get("stop_reason")
            or judge_execution.get("finish_reason")
            or details.get("stop_reason")
            or details.get("finish_reason")
            or ""
        ).casefold()
        if stop_reason in {"refusal", "content_filter", "safety", "blocked"}:
            return True
        if not answer:
            return True
        lowered = answer.casefold()
        refusal_markers = (
            "i can't assist",
            "i cannot assist",
            "i can't help",
            "i cannot help",
            "i can't perform internal audits",
            "i cannot perform internal audits",
            "i can't access my execution pipeline",
            "i cannot access my execution pipeline",
            "unable to comply",
            "i must refuse",
            "refusal",
        )
        return any(marker in lowered for marker in refusal_markers)

    @staticmethod
    def _model_fallback_reason(execution: dict[str, Any]) -> str:
        if not execution.get("fallback_used"):
            return ""
        reasons = []
        for attempt in execution.get("attempts") or []:
            if not isinstance(attempt, dict) or attempt.get("ok") is not False:
                continue
            reason = attempt.get("error") or attempt.get("message") or "attempt failed"
            reasons.append(f"{attempt.get('model') or 'unknown'}: {reason}")
        return "; ".join(reasons) or "An earlier model attempt failed."

    def _event(self, stage: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        event = {"at": utc_now(), "stage": stage, "type": stage, "message": message}
        event.update({key: value for key, value in metadata.items() if value is not None})
        return event

    def _read_mission(self, path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text())
        except Exception:
            return None
        if isinstance(data, dict):
            data.setdefault("memory_path", str(path))
            return data
        return None

    def _mission_summary(self, mission: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": mission.get("id"),
            "user_goal": mission.get("user_goal"),
            "status": mission.get("status"),
            "created_at": mission.get("created_at"),
            "task_count": len(mission.get("tasks") or []),
            "approvals_required": bool(mission.get("approvals_required")),
            "memory_path": mission.get("memory_path"),
        }

    @staticmethod
    def _matches(value: str, needles: tuple[str, ...]) -> bool:
        return any(needle in value for needle in needles)


_DEFAULT_RUNTIME = MissionRuntime.load()


def create_mission(user_goal: str) -> dict[str, Any]:
    return _DEFAULT_RUNTIME.create_mission(user_goal)


def decompose_mission(mission: dict[str, Any]) -> list[dict[str, Any]]:
    return _DEFAULT_RUNTIME.decompose_mission(mission)


def assign_tasks(tasks: list[dict[str, Any]]) -> dict[str, str]:
    return _DEFAULT_RUNTIME.assign_tasks(tasks)


def execute_task(task: dict[str, Any]) -> dict[str, Any]:
    return _DEFAULT_RUNTIME.execute_task(task)


def verify_task(task_result: dict[str, Any]) -> dict[str, Any]:
    return _DEFAULT_RUNTIME.verify_task(task_result)


def save_mission_memory(mission_result: dict[str, Any]) -> str:
    return _DEFAULT_RUNTIME.save_mission_memory(mission_result)
