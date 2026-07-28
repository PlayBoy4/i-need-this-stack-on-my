"""Executive Command Center for FusionDesk outcome-driven missions."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .executive_command import ExecutiveCommand, ExecutiveResponse
from .executive_planner import ExecutivePlanner, PlannerFailure
from .executive_router import ExecutiveRouteDecision, ExecutiveRouter
from .mission_runtime import MissionRuntime, mission_timestamp
from .reality_context import RealityContextCollector, is_reality_context_command


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXECUTIVE_MEMORY_DIR = ROOT / "flint" / "memory" / "executive"
DEFAULT_SEATS_PATH = ROOT / "fusiondesk" / "registry" / "seats.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(value: str, limit: int = 34) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return (slug or "command")[:limit].strip("-") or "command"


class ExecutiveCommandCenter:
    """Top-level executive loop that owns FusionDesk workflow orchestration."""

    def __init__(
        self,
        mission_runtime: MissionRuntime | None = None,
        memory_dir: Path | str = DEFAULT_EXECUTIVE_MEMORY_DIR,
        seats_path: Path | str = DEFAULT_SEATS_PATH,
        reality_context_collector: RealityContextCollector | None = None,
        executive_router: ExecutiveRouter | None = None,
        executive_planner: ExecutivePlanner | None = None,
    ):
        self.mission_runtime = mission_runtime or MissionRuntime.load()
        self.memory_dir = Path(memory_dir)
        self.seats_path = Path(seats_path)
        self.reality_context_collector = reality_context_collector or RealityContextCollector(root=ROOT)
        self.executive_router = executive_router or ExecutiveRouter()
        self.executive_planner = executive_planner or ExecutivePlanner(
            root=ROOT,
            memory_dir=self.memory_dir.parent / "executive_plans",
            capability_resolver=getattr(self.mission_runtime, "capability_resolver", None),
            reality_context_collector=self.reality_context_collector,
            flint_retrieval=getattr(self.mission_runtime, "flint_retrieval", None),
            executive_router=self.executive_router,
        )

    @classmethod
    def load(cls) -> "ExecutiveCommandCenter":
        return cls()

    def run_command(
        self,
        user_goal: str,
        *,
        source: str = "text",
        expected_response_type: str = "detailed",
    ) -> dict[str, Any]:
        contract, route_decision = self.executive_router.route(
            user_goal,
            source=source,
            response_style=expected_response_type,
        )
        command = self.create_command(user_goal, contract=contract, route_decision=route_decision)
        try:
            planning_context = self._planning_reality_context(command)
            command["planning_reality_context"] = planning_context
            planning = self.executive_planner.create_plan(
                contract,
                route_decision=route_decision,
                reality_context=planning_context,
            )
            command["executive_plan"] = planning
            command["progress_events"].extend(planning.get("events") or [])
            observed = self.observe(command)
            decision = self.decide(command, observed)
            delegated = self.delegate(command, decision)
            executed = self.execute(command, delegated)
            verified = self.verify(command, executed)
            learned = self.learn(command, verified)
            report = self.report(command, learned)
            command["status"] = "complete" if verified.get("ok") else "needs_review"
            command["report"] = report
            terminal_stage = ExecutiveEvent.COMMAND_COMPLETED if verified.get("ok") else ExecutiveEvent.COMMAND_FAILED
            terminal_message = (
                "Executive command completed with verified evidence."
                if verified.get("ok")
                else "Executive command did not satisfy the verification contract."
            )
            command["progress_events"].append(self._command_event(command, terminal_stage, terminal_message))
            self._append_mission_command_event(command, command["progress_events"][-1])
            command["response"] = self._executive_response(command, verified).to_dict()
        except Exception as exc:
            command["status"] = "failed"
            command["error"] = str(exc)
            if isinstance(exc, PlannerFailure):
                command["progress_events"].extend(exc.events)
            command["progress_events"].append(
                self._command_event(command, ExecutiveEvent.COMMAND_FAILED, f"Executive command failed: {exc}")
            )
            self._append_mission_command_event(command, command["progress_events"][-1])
            command["response"] = self._executive_response(
                command,
                {"ok": False, "status": "failed", "error": str(exc)},
            ).to_dict()
        command["memory_path"] = self.save_command_memory(command)
        return command

    def create_command(
        self,
        user_goal: str,
        *,
        contract: ExecutiveCommand | None = None,
        route_decision: ExecutiveRouteDecision | None = None,
    ) -> dict[str, Any]:
        goal = str(user_goal or "").strip()
        if not goal:
            raise ValueError("user_goal is required")
        if contract is None:
            contract, inferred_route = self.executive_router.route(goal)
            route_decision = route_decision or inferred_route
        route_decision = route_decision or self.executive_router.decide(contract)
        command_id = contract.command_id
        events = [dict(event) for event in contract.events]
        events.append(self.executive_router.routed_event(contract, route_decision))
        return {
            "id": command_id,
            "user_goal": goal,
            "status": "created",
            "created_at": contract.timestamp,
            "command_contract": contract.to_dict(),
            "route_decision": route_decision.to_dict(),
            "progress_events": events,
            "loop": [],
            "services": {},
            "mission": None,
            "workflow": [],
            "results": [],
            "approvals_required": False,
            "memory_path": None,
            "report": "",
            "executive_plan": None,
            "planning_reality_context": None,
        }

    def observe(self, command: dict[str, Any]) -> dict[str, Any]:
        goal = command["user_goal"]
        lowered = goal.casefold()
        outcome_type = "general"
        if self._matches(lowered, ("website", "app", "build", "code", "fix")):
            outcome_type = "development"
        elif self._matches(lowered, ("lead", "client", "sales", "outreach", "daycare")):
            outcome_type = "business_development"
        elif self._matches(lowered, ("trade", "trading", "premium", "ticker", "market")):
            outcome_type = "trading"
        elif self._matches(lowered, ("content", "social", "ad", "campaign", "video")):
            outcome_type = "marketing_media"
        observation = {
            "stage": "observe",
            "status": "complete",
            "outcome_type": outcome_type,
            "summary": f"Observed user outcome: {goal}",
        }
        command["loop"].append(observation)
        command["status"] = "observed"
        return observation

    def decide(self, command: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
        goal = command["user_goal"].casefold()
        services = {
            "mission_planner": "Connected",
            "seat_engine": "Connected",
            "workflow_engine": "MissionRuntime built-in; no standalone DAG engine",
            "memory_engine": "Connected",
            "model_orchestrator": "Partial: OpenRouter registry/failover only",
            "runtime_dispatcher": "Connected",
            "execution_engine": "Partial: OpenRouter model backend behind RuntimeDispatcher",
            "connector_layer": "Partial",
        }
        needed_connectors = ["local_filesystem"]
        if self._matches(goal, ("research", "find", "lead", "client", "competitor", "web")):
            needed_connectors.append("agent_reach")
        if self._matches(goal, ("trade", "trading", "market", "ticker")):
            needed_connectors.append("polygon_io")
        if self._matches(goal, ("video", "image", "voice", "runpod")):
            needed_connectors.append("runpod")
        decision = {
            "stage": "decide",
            "status": "complete",
            "outcome_type": observation["outcome_type"],
            "services": services,
            "needed_connectors": needed_connectors,
            "notes": "Executive Command Center delegates to Mission Runtime. Unwired connectors are requirements, not live workers.",
        }
        command["services"] = services
        command["workflow"] = [
            "Observe goal",
            "Decide service requirements",
            "Delegate mission tasks",
            "Execute through Mission Runtime",
            "Verify saved outputs",
            "Learn into Flint memory",
            "Report executive summary",
        ]
        command["loop"].append(decision)
        command["status"] = "decided"
        return decision

    def delegate(self, command: dict[str, Any], decision: dict[str, Any]) -> dict[str, Any]:
        is_audit = is_reality_context_command(command["user_goal"])
        reality_context = command.get("planning_reality_context") or self._planning_reality_context(command)
        command["loop"].append(
            {
                "stage": "reality_context",
                "status": "partial" if reality_context.get("collector_failures") else "complete",
                "collector": reality_context.get("collector"),
                "context_collected_at": reality_context.get("context_collected_at"),
                "collector_failures": reality_context.get("collector_failures", []),
                "capability_count": len((reality_context.get("capability_access") or {}).get("capabilities") or []),
                "audit_mode": is_audit,
            }
        )
        mission = self.mission_runtime.run_mission_from_executive_command_center(
            command["user_goal"],
            reality_context=reality_context,
            required_capabilities=(command.get("command_contract") or {}).get("mission_requirements", {}).get("required_capabilities"),
            executive_context={
                "command_id": command.get("id"),
                "intent": (command.get("command_contract") or {}).get("intent"),
                "route_decision": command.get("route_decision"),
                "executive_plan": command.get("executive_plan"),
                "mission_requirements": (command.get("command_contract") or {}).get("mission_requirements"),
                "events": command.get("progress_events") or [],
            },
        )
        command["mission"] = mission
        command["approvals_required"] = bool(mission.get("approvals_required"))
        delegated = {
            "stage": "delegate",
            "status": "complete",
            "mission_id": mission.get("id"),
            "task_count": len(mission.get("tasks") or []),
            "assigned_seats": mission.get("assigned_seats") or {},
            "needed_connectors": decision.get("needed_connectors") or [],
        }
        command["loop"].append(delegated)
        command["status"] = "delegated"
        return delegated

    def _planning_reality_context(self, command: dict[str, Any]) -> dict[str, Any]:
        if is_reality_context_command(command["user_goal"]):
            return self.reality_context_collector.collect(
                mission_runtime=self.mission_runtime,
                command_center=self,
            )
        return {
            "context_collected_at": utc_now(),
            "collector": "RealityContextCollector.capability_access",
            "read_only": True,
            "capability_access": self.reality_context_collector.collect_capability_access(
                mission_runtime=self.mission_runtime,
                command_center=self,
            ),
            "collector_failures": [],
        }

    def execute(self, command: dict[str, Any], delegated: dict[str, Any]) -> dict[str, Any]:
        mission = command.get("mission") or {}
        results = mission.get("results") or []
        executed = {
            "stage": "execute",
            "status": "complete" if mission.get("status") == "complete" else "needs_review",
            "mission_status": mission.get("status"),
            "completed_tasks": sum(1 for result in results if result.get("status") == "complete"),
            "result_count": len(results),
        }
        command["results"] = results
        command["loop"].append(executed)
        command["status"] = "executed"
        return executed

    def verify(self, command: dict[str, Any], executed: dict[str, Any]) -> dict[str, Any]:
        mission = command.get("mission") or {}
        tasks = mission.get("tasks") or []
        verified = {
            "stage": "verify",
            "status": "complete",
            "ok": mission.get("status") == "complete"
            and bool(tasks)
            and all(task.get("verification_status") == "verified" for task in tasks),
            "verified_tasks": sum(1 for task in tasks if task.get("verification_status") == "verified"),
            "task_count": len(tasks),
            "approvals_required": command.get("approvals_required", False),
        }
        command["loop"].append(verified)
        command["status"] = "verified" if verified["ok"] else "needs_review"
        return verified

    def learn(self, command: dict[str, Any], verified: dict[str, Any]) -> dict[str, Any]:
        learned = {
            "stage": "learn",
            "status": "complete",
            "memory_engine": "Connected",
            "mission_memory_path": (command.get("mission") or {}).get("memory_path"),
            "executive_memory_pending": True,
        }
        command["loop"].append(learned)
        command["status"] = "learned"
        return learned

    def report(self, command: dict[str, Any], learned: dict[str, Any]) -> str:
        mission = command.get("mission") or {}
        task_count = len(mission.get("tasks") or [])
        approvals = "approval required" if command.get("approvals_required") else "no approval required"
        return f"Executive Command Center completed mission {mission.get('id')} with {task_count} tasks; {approvals}."

    def _executive_response(self, command: dict[str, Any], verified: dict[str, Any]) -> ExecutiveResponse:
        mission = command.get("mission") or {}
        verification = mission.get("verification_status") or mission.get("verification") or {}
        verification_state = str(
            verification.get("state")
            if isinstance(verification, dict)
            else "VERIFIED" if verified.get("ok") else "REQUIRES_HUMAN_REVIEW"
        )
        if not verification_state or verification_state == "None":
            verification_state = "VERIFIED" if verified.get("ok") else "REQUIRES_HUMAN_REVIEW"
        evidence = []
        if command.get("progress_events"):
            evidence.append(
                {
                    "type": "command_event",
                    "reference": f"command.progress_events[{len(command['progress_events']) - 1}]",
                    "stage": command["progress_events"][-1].get("stage"),
                }
            )
        if mission.get("memory_path"):
            evidence.append({"type": "flint_mission_record", "reference": mission["memory_path"]})
        if isinstance(verification, dict) and verification:
            evidence.append({"type": "verification", "reference": "mission.verification_status", "state": verification_state})
        recommendation = str(mission.get("verified_response") or "") if verified.get("ok") else ""
        response_style = str((command.get("command_contract") or {}).get("expected_response_type") or "detailed")
        if verified.get("ok"):
            summary = "Executive command completed with a verified result."
            next_action = "Review the verified recommendation and evidence."
        else:
            summary = "Executive command requires review because its result was not fully verified."
            next_action = "Resolve the recorded blocker, then resume or rerun the mission."
        if response_style == "voice":
            summary = "Executive command completed." if verified.get("ok") else "Executive command requires review."
        return ExecutiveResponse(
            response_id=f"response-{uuid.uuid4().hex[:12]}",
            command_id=str(command.get("id") or ""),
            status=str(command.get("status") or "failed"),
            summary=summary,
            evidence=evidence,
            recommendation=recommendation,
            next_action=next_action,
            verification_state=verification_state,
        )

    def _append_mission_command_event(self, command: dict[str, Any], event: dict[str, Any]) -> None:
        mission = command.get("mission")
        if not isinstance(mission, dict):
            return
        mission.setdefault("progress_events", []).append(dict(event))
        self.mission_runtime.mission_lifecycle.persist(mission)

    @staticmethod
    def _command_event(command: dict[str, Any], stage: ExecutiveEvent | str, message: str) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {
            "at": utc_now(),
            "stage": stage,
            "type": stage,
            "message": message,
            "command_id": command.get("id"),
            "mission_id": (command.get("mission") or {}).get("id"),
        }

    def save_command_memory(self, command: dict[str, Any]) -> str:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        path = self.memory_dir / f"{mission_timestamp()}-{command['id']}.json"
        command["memory_path"] = str(path)
        path.write_text(json.dumps(command, indent=2, sort_keys=True) + "\n")
        return str(path)

    def manage_mission(
        self,
        mission_id: str,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        data = payload or {}
        normalized = str(action or "").strip().casefold()
        if normalized == "approve":
            return self.mission_runtime.approve_mission(
                mission_id,
                approved_by=str(data.get("approved_by") or data.get("actor") or ""),
            )
        if normalized == "reject":
            return self.mission_runtime.reject_mission_approval(
                mission_id,
                rejected_by=str(data.get("rejected_by") or data.get("actor") or ""),
                reason=str(data.get("reason") or "Approval rejected by user."),
            )
        if normalized == "resume":
            return self.mission_runtime.resume_mission(mission_id)
        if normalized == "pause":
            return self.mission_runtime.pause_mission(
                mission_id,
                reason=str(data.get("reason") or "Paused by user."),
            )
        if normalized == "cancel":
            return self.mission_runtime.cancel_mission(
                mission_id,
                reason=str(data.get("reason") or "Cancelled by user."),
                cancellation_type=str(data.get("cancellation_type") or "user"),
            )
        if normalized == "recover":
            return self.mission_runtime.recover_mission(
                mission_id,
                resume=bool(data.get("resume")),
            )
        raise ValueError(f"Unsupported mission lifecycle action: {action}")

    def list_commands(self) -> list[dict[str, Any]]:
        if not self.memory_dir.exists():
            return []
        rows = []
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            command = self._read_command(path)
            if command:
                rows.append(
                    {
                        "id": command.get("id"),
                        "user_goal": command.get("user_goal"),
                        "status": command.get("status"),
                        "created_at": command.get("created_at"),
                        "mission_id": (command.get("mission") or {}).get("id"),
                        "task_count": len((command.get("mission") or {}).get("tasks") or []),
                        "approvals_required": bool(command.get("approvals_required")),
                        "memory_path": command.get("memory_path") or str(path),
                    }
                )
        return rows

    def get_command(self, command_id: str) -> dict[str, Any] | None:
        target = str(command_id or "").strip()
        if not target or not self.memory_dir.exists():
            return None
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            command = self._read_command(path)
            if command and command.get("id") == target:
                return command
        return None

    def dashboard_snapshot(self, system_health: dict[str, Any] | None = None) -> dict[str, Any]:
        missions = self.mission_runtime.list_missions()
        commands = self.list_commands()
        full_missions = [self.mission_runtime.get_mission(row["id"]) for row in missions[:25]]
        full_missions = [mission for mission in full_missions if mission]
        task_rows = [task for mission in full_missions for task in mission.get("tasks", [])]
        completed_tasks = sum(1 for task in task_rows if task.get("status") == "complete")
        failed_tasks = sum(1 for task in task_rows if task.get("verification_status") == "failed")
        running_tasks = sum(1 for task in task_rows if task.get("status") not in {"complete", "failed"})
        active_agents = 0
        registered_seats = len(self._load_seats())
        health_score = self._health_score(system_health or {})
        return {
            "ok": True,
            "health": health_score,
            "running_jobs": running_tasks,
            "active_missions": sum(1 for row in missions if row.get("status") not in {"complete", "failed"}),
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "cost_today": "Not Connected",
            "revenue_generated": "Not Connected",
            "active_agents": active_agents,
            "registered_agents": registered_seats,
            "registered_seats": registered_seats,
            "agent_status_note": "No persistent worker/agent runtime is connected. These counts come from saved mission task records and registered seats.",
            "last_mission": missions[0] if missions else None,
            "last_command": commands[0] if commands else None,
            "ceo_loop": ["Observe", "Decide", "Delegate", "Execute", "Verify", "Learn", "Report"],
            "services": {
                "mission_planner": "Connected",
                "seat_engine": "Connected",
                "workflow_engine": "MissionRuntime built-in; no standalone DAG engine",
                "memory_engine": "Connected",
                "model_orchestrator": "Partial: OpenRouter registry/failover only",
                "connector_layer": "Partial",
                "runtime_dispatcher": "Connected",
                "execution_engine": (system_health or {}).get("execution_engine_status", "Not Connected"),
            },
            "commands": commands[:8],
        }

    def _read_command(self, path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text())
        except Exception:
            return None
        if isinstance(data, dict):
            data.setdefault("memory_path", str(path))
            return data
        return None

    def _load_seats(self) -> dict[str, Any]:
        try:
            data = json.loads(self.seats_path.read_text())
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _health_score(system_health: dict[str, Any]) -> int:
        if not system_health:
            return 0
        checks = [
            system_health.get("router_status") == "Ready",
            system_health.get("seat_assignment_status") == "Ready",
            system_health.get("streaming_status") == "Ready",
            system_health.get("execution_engine_status") in {"Configured", "Ready", "Connected"},
            (system_health.get("memory_health") or {}).get("session_store") == "Connected",
        ]
        return round((sum(1 for check in checks if check) / len(checks)) * 100)

    @staticmethod
    def _matches(value: str, needles: tuple[str, ...]) -> bool:
        return any(needle in value for needle in needles)
