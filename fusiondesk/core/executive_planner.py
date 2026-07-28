"""Evidence-backed, non-executing Executive Planner for FusionDesk."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

from .capability_resolver import CapabilityResolver
from .executive_command import ExecutiveCommand
from .executive_router import ExecutiveRouteDecision, ExecutiveRouter
from .flint_retrieval import FlintRetrieval
from .reality_context import RealityContextCollector
from .runtime_dispatcher import RuntimeDispatcher


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PLAN_MEMORY_DIR = ROOT / "flint" / "memory" / "executive_plans"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ExecutivePlan:
    plan_id: str
    command_id: str
    goal: str
    intent: str
    objectives: Sequence[str]
    required_capabilities: Sequence[str]
    research_questions: Sequence[str]
    capability_gaps: Sequence[Mapping[str, Any]]
    engineering_actions: Sequence[Mapping[str, Any]]
    risks: Sequence[Mapping[str, Any]]
    constraints: Sequence[str]
    approval_requirements: Sequence[Mapping[str, Any]]
    success_criteria: Sequence[str]
    confidence: float
    evidence: Sequence[Mapping[str, Any]]
    mission_requirements: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in (
            "objectives",
            "required_capabilities",
            "research_questions",
            "capability_gaps",
            "engineering_actions",
            "risks",
            "constraints",
            "approval_requirements",
            "success_criteria",
            "evidence",
        ):
            payload[key] = list(payload[key])
        payload["mission_requirements"] = dict(payload["mission_requirements"])
        return payload


@dataclass(frozen=True)
class PlannerDecision:
    decision: str
    reasoning: str
    supporting_evidence: Sequence[Mapping[str, Any]]
    confidence: float
    next_action: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"supporting_evidence": [dict(item) for item in self.supporting_evidence]}


@dataclass(frozen=True)
class ExecutiveRecommendation:
    recommendation_id: str
    plan_id: str
    summary: str
    recommended_action: str
    alternatives: Sequence[str]
    blockers: Sequence[Mapping[str, Any]]
    verification_required: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {
            "alternatives": list(self.alternatives),
            "blockers": [dict(item) for item in self.blockers],
        }


@dataclass(frozen=True)
class ResearchOfficeProjection:
    research_questions: Sequence[str]
    sources_needed: Sequence[str]
    evidence_needed: Sequence[str]

    def to_dict(self) -> dict[str, Any]:
        return {key: list(value) for key, value in asdict(self).items()}


@dataclass(frozen=True)
class CapabilityOfficeProjection:
    available_capabilities: Sequence[Mapping[str, Any]]
    missing_capabilities: Sequence[Mapping[str, Any]]
    acquisition_plan: Sequence[Mapping[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {key: list(value) for key, value in asdict(self).items()}


@dataclass(frozen=True)
class EngineeringOfficeProjection:
    implementation_tasks: Sequence[Mapping[str, Any]]
    dependencies: Sequence[Mapping[str, Any]]
    validation_requirements: Sequence[str]

    def to_dict(self) -> dict[str, Any]:
        return {key: list(value) for key, value in asdict(self).items()}


@dataclass(frozen=True)
class ExecutiveOfficeProjection:
    recommendation: Mapping[str, Any]
    confidence: float
    approval_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PlannerFailure(RuntimeError):
    def __init__(self, message: str, events: Sequence[Mapping[str, Any]]):
        super().__init__(message)
        self.events = [dict(event) for event in events]


class ExecutivePlanner:
    """Build plans from registered facts without invoking execution runtimes."""

    GAP_PRIORITY = {
        "MISSING_ADAPTER": 0,
        "MISSING_CONFIGURATION": 1,
        "MISSING_CREDENTIAL": 2,
        "REGISTERED_ONLY": 3,
        "DISABLED": 4,
        "UNKNOWN": 5,
    }
    NON_EXECUTABLE_STATES = set(GAP_PRIORITY)
    ROUTE_CAPABILITY_PRIORITY = {
        "engineering_ticket": ("code.search", "repo.read", "issue.read", "pull_request.read", "repo.search"),
        "research": ("web.search", "web.read", "github.search", "github.repo_read", "rss.read"),
        "capability_acquisition": ("web.search", "repo.read", "code.search", "issue.read"),
    }

    def __init__(
        self,
        *,
        root: Path | str = ROOT,
        memory_dir: Path | str = DEFAULT_PLAN_MEMORY_DIR,
        capability_resolver: CapabilityResolver | None = None,
        reality_context_collector: RealityContextCollector | None = None,
        flint_retrieval: FlintRetrieval | None = None,
        executive_router: ExecutiveRouter | None = None,
    ):
        self.root = Path(root).resolve()
        dispatcher = RuntimeDispatcher(root=self.root)
        self.capability_resolver = capability_resolver or CapabilityResolver(
            root=self.root,
            runtime_dispatcher=dispatcher,
        )
        self.reality_context_collector = reality_context_collector or RealityContextCollector(root=self.root)
        self.flint_retrieval = flint_retrieval or FlintRetrieval(self.root / "flint" / "memory")
        self.executive_router = executive_router or ExecutiveRouter()
        self.memory_dir = Path(memory_dir)
        self.last_events: list[dict[str, Any]] = []

    def plan_text(self, raw_input: str, *, source: str = "api") -> dict[str, Any]:
        command, route = self.executive_router.route(raw_input, source=source)
        return self.create_plan(command, route_decision=route)

    def create_plan(
        self,
        command: ExecutiveCommand,
        *,
        route_decision: ExecutiveRouteDecision | None = None,
        reality_context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(command, ExecutiveCommand):
            raise TypeError("ExecutivePlanner requires an ExecutiveCommand")
        plan_id = f"plan-{uuid.uuid4().hex[:12]}"
        events = [self._event(ExecutiveEvent.PLANNER_STARTED, "Executive planning started.", plan_id, command.command_id)]
        self.last_events = events
        try:
            route = route_decision or self.executive_router.decide(command)
            context = self._reality_context(reality_context)
            memory = self.flint_retrieval.context_for(command.raw_input, limit=5)
            events.append(
                self._event(
                    ExecutiveEvent.PLANNER_RESEARCHING,
                    f"Planner reviewed {memory.get('result_count', 0)} trusted Flint record(s).",
                    plan_id,
                    command.command_id,
                    record_ids=[item.get("record_id") for item in memory.get("results") or []],
                )
            )
            required = list(dict.fromkeys(str(item) for item in command.intent.required_capabilities))
            resolution = self.capability_resolver.resolve(
                command.raw_input,
                reality_context=context,
                required_capabilities=required,
            )
            catalog = self.capability_resolver.catalog(reality_context=context)
            available = self._available_capabilities(resolution)
            gaps = self._capability_gaps(command, route, resolution, catalog)
            events.append(
                self._event(
                    ExecutiveEvent.PLANNER_CAPABILITY_ANALYSIS,
                    f"Planner found {len(available)} available and {len(gaps)} missing capability path(s).",
                    plan_id,
                    command.command_id,
                    available_capabilities=[item["capability_id"] for item in available],
                    missing_capabilities=[item["capability_id"] for item in gaps],
                )
            )

            questions = self._research_questions(command, gaps)
            actions = self._engineering_actions(gaps)
            approvals = self._approval_requirements(command, available, gaps)
            risks = self._risks(command, gaps, memory)
            evidence = self._evidence(command, context, resolution, memory, available, gaps)
            confidence = self._confidence(command, required, available, memory, context)
            recommendation = self._recommendation(plan_id, route, available, gaps)
            decision = PlannerDecision(
                decision=route.primary_route,
                reasoning=self._decision_reasoning(route, required, available, gaps, memory),
                supporting_evidence=evidence,
                confidence=confidence,
                next_action=recommendation.recommended_action,
            )
            plan = ExecutivePlan(
                plan_id=plan_id,
                command_id=command.command_id,
                goal=command.requested_outcome,
                intent=self._combined_intent(command, route),
                objectives=self._objectives(command, route),
                required_capabilities=required,
                research_questions=questions,
                capability_gaps=gaps,
                engineering_actions=actions,
                risks=risks,
                constraints=list(command.intent.constraints),
                approval_requirements=approvals,
                success_criteria=list(command.intent.success_criteria),
                confidence=confidence,
                evidence=evidence,
                mission_requirements=command.mission_requirements,
            )
            offices = {
                "research_office": ResearchOfficeProjection(
                    research_questions=questions,
                    sources_needed=(
                        "FusionDesk capability registry",
                        "Reality Context capability access report",
                        "trusted Flint records",
                    ),
                    evidence_needed=(
                        "registered capability contract",
                        "runtime reachability and last verification",
                        "downstream Verification Contract result",
                    ),
                ).to_dict(),
                "capability_office": CapabilityOfficeProjection(
                    available_capabilities=available,
                    missing_capabilities=gaps,
                    acquisition_plan=actions,
                ).to_dict(),
                "engineering_office": EngineeringOfficeProjection(
                    implementation_tasks=actions,
                    dependencies=self._dependencies(gaps),
                    validation_requirements=(
                        "registry validation passes",
                        "capability-specific evidence is collected",
                        "full FusionDesk test suite passes",
                    ),
                ).to_dict(),
                "executive_office": ExecutiveOfficeProjection(
                    recommendation=recommendation.to_dict(),
                    confidence=confidence,
                    approval_status="required" if approvals else "not_required_for_planning",
                ).to_dict(),
            }
            events.append(
                self._event(
                    ExecutiveEvent.PLANNER_RECOMMENDATION_CREATED,
                    "Evidence-backed Executive recommendation created; downstream verification is still required.",
                    plan_id,
                    command.command_id,
                    recommendation_id=recommendation.recommendation_id,
                )
            )
            result = {
                "status": "PLANNED",
                "created_at": utc_now(),
                "command": command.to_dict(),
                "route": route.to_dict(),
                "plan": plan.to_dict(),
                "decision": decision.to_dict(),
                "recommendation": recommendation.to_dict(),
                "offices": offices,
                "events": events,
                "capability_analysis": resolution,
                "flint_record": None,
            }
            plan_path = self._persist(result)
            result["plan_path"] = str(plan_path)
            result["flint_record"] = self._store_flint_record(result, plan_path)
            self._atomic_write(plan_path, result)
            self.last_events = [dict(event) for event in events]
            return result
        except Exception as exc:
            events.append(self._event(ExecutiveEvent.PLANNER_FAILED, f"Executive planning failed: {exc}", plan_id, command.command_id))
            self.last_events = [dict(event) for event in events]
            raise PlannerFailure(str(exc), events) from exc

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        target = str(plan_id or "").strip()
        if not target or not self.memory_dir.exists():
            return None
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            if (data.get("plan") or {}).get("plan_id") == target:
                data.setdefault("plan_path", str(path))
                return data
        return None

    def list_plans(self) -> list[dict[str, Any]]:
        if not self.memory_dir.exists():
            return []
        rows = []
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            plan = data.get("plan") or {}
            rows.append(
                {
                    "plan_id": plan.get("plan_id"),
                    "command_id": plan.get("command_id"),
                    "goal": plan.get("goal"),
                    "status": data.get("status"),
                    "confidence": plan.get("confidence"),
                    "plan_path": str(path),
                }
            )
        return rows

    def _reality_context(self, supplied: Mapping[str, Any] | None) -> dict[str, Any]:
        if supplied is not None:
            data = dict(supplied)
            return data if "capability_access" in data else {"capability_access": data}
        runtime = SimpleNamespace(runtime_dispatcher=self.capability_resolver.runtime_dispatcher)
        access = self.reality_context_collector.collect_capability_access(mission_runtime=runtime)
        return {
            "context_collected_at": utc_now(),
            "collector": "RealityContextCollector.capability_access",
            "read_only": True,
            "capability_access": access,
            "collector_failures": [],
        }

    @staticmethod
    def _available_capabilities(resolution: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows = []
        for path in resolution.get("available_paths") or []:
            contract = path.get("contract") or {}
            rows.append(
                {
                    "capability_id": path.get("selected_capability"),
                    "requested_capability": path.get("requested_capability"),
                    "status": contract.get("status"),
                    "adapter": contract.get("adapter"),
                    "runtime": contract.get("runtime"),
                    "verification_method": contract.get("verification_method"),
                    "last_verified": contract.get("last_verified"),
                    "approval_required": bool(contract.get("approval_required")),
                    "fallback_used": bool(path.get("fallback_used")),
                    "fallback_reason": path.get("fallback_reason"),
                }
            )
        return rows

    def _capability_gaps(
        self,
        command: ExecutiveCommand,
        route: ExecutiveRouteDecision,
        resolution: Mapping[str, Any],
        catalog: Mapping[str, Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for unavailable in resolution.get("unavailable_capabilities") or []:
            candidates = unavailable.get("candidates") or []
            contract = candidates[0] if candidates else {}
            rows.append(
                self._gap_row(
                    str(unavailable.get("requested_capability") or "unknown"),
                    contract,
                    unavailable.get("reason"),
                    source="required",
                )
            )
        if route.capability_acquisition_needed or "next capability" in command.raw_input.casefold():
            for capability_id, contract in catalog.items():
                if contract.get("status") not in self.NON_EXECUTABLE_STATES:
                    continue
                if str(capability_id).startswith("social."):
                    continue
                rows.append(self._gap_row(capability_id, contract, contract.get("failure_reason"), source="registry"))
        deduped = {str(row["capability_id"]): row for row in rows}
        route_priority = self.ROUTE_CAPABILITY_PRIORITY.get(route.primary_route, ())
        route_rank = {capability_id: index for index, capability_id in enumerate(route_priority)}
        ordered = sorted(
            deduped.values(),
            key=lambda item: (
                0 if item.get("source") == "required" else 1,
                route_rank.get(str(item.get("capability_id")), len(route_rank) + 1),
                self.GAP_PRIORITY.get(str(item.get("status")), 99),
                str(item.get("capability_id")),
            ),
        )
        for item in ordered:
            capability_id = str(item.get("capability_id"))
            if item.get("source") == "required":
                item["priority_reason"] = "Required by the Executive Command intent."
            elif capability_id in route_rank:
                item["priority_reason"] = f"Matches the {route.primary_route} office route."
            else:
                item["priority_reason"] = "Ranked by registered capability state and identifier."
        return ordered

    @staticmethod
    def _gap_row(
        capability_id: str,
        contract: Mapping[str, Any],
        reason: Any,
        *,
        source: str,
    ) -> dict[str, Any]:
        return {
            "capability_id": capability_id,
            "source": source,
            "status": contract.get("status") or "UNKNOWN",
            "reason": str(reason or f"No executable path is verified for {capability_id}."),
            "adapter": contract.get("adapter"),
            "runtime": contract.get("runtime"),
            "missing_credentials": list(contract.get("missing_credentials") or []),
            "approval_required": bool(contract.get("approval_required")),
            "verification_method": contract.get("verification_method"),
            "registry_evidence": contract.get("evidence"),
        }

    @staticmethod
    def _research_questions(command: ExecutiveCommand, gaps: Sequence[Mapping[str, Any]]) -> list[str]:
        questions = [
            f"What verified evidence describes the current state relevant to: {command.requested_outcome}?",
            "What measurable result would prove the requested outcome is complete?",
        ]
        questions.extend(
            f"What registered adapter and runtime can make {gap['capability_id']} executable without creating a parallel path?"
            for gap in gaps[:3]
        )
        return questions

    def _engineering_actions(self, gaps: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return [self._acquisition_action(gap) for gap in gaps[:5]]

    @staticmethod
    def _acquisition_action(gap: Mapping[str, Any]) -> dict[str, Any]:
        capability_id = str(gap.get("capability_id") or "unknown")
        status = str(gap.get("status") or "UNKNOWN")
        if status == "MISSING_ADAPTER":
            action = f"Implement the registered runtime adapter for capability {capability_id}."
        elif status == "MISSING_CONFIGURATION":
            action = f"Configure the existing adapter for capability {capability_id}."
        elif status == "MISSING_CREDENTIAL":
            action = f"Configure approved credentials for capability {capability_id} without storing secrets in code."
        elif status == "REGISTERED_ONLY":
            action = f"Connect registered capability {capability_id} to the canonical RuntimeDispatcher."
        elif status == "DISABLED":
            action = f"Review policy and approval requirements before enabling capability {capability_id}."
        else:
            action = f"Collect registry and runtime evidence to classify capability {capability_id}."
        return {
            "capability_gained": capability_id,
            "current_state": status,
            "action": action,
            "verification_method": gap.get("verification_method") or "registry and runtime evidence",
            "approval_required": bool(gap.get("approval_required") or gap.get("missing_credentials")),
        }

    @staticmethod
    def _approval_requirements(
        command: ExecutiveCommand,
        available: Sequence[Mapping[str, Any]],
        gaps: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        rows = []
        if command.approval_required:
            rows.append({"type": "command_risk", "risk_level": command.risk_level.value, "required": True})
        for item in [*available, *gaps]:
            if item.get("approval_required") or item.get("missing_credentials"):
                rows.append(
                    {
                        "type": "capability",
                        "capability_id": item.get("capability_id"),
                        "required": True,
                        "reason": "Capability contract requires approval or protected configuration.",
                    }
                )
        return rows

    @staticmethod
    def _risks(command: ExecutiveCommand, gaps: Sequence[Mapping[str, Any]], memory: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows = [
            {"type": "capability_gap", "capability_id": gap.get("capability_id"), "reason": gap.get("reason")}
            for gap in gaps[:8]
        ]
        if not memory.get("results"):
            rows.append({"type": "knowledge_gap", "reason": "No relevant trusted Flint memory was retrieved."})
        if command.approval_required:
            rows.append({"type": "approval", "reason": f"Command risk is {command.risk_level.value}."})
        return rows

    @staticmethod
    def _evidence(
        command: ExecutiveCommand,
        context: Mapping[str, Any],
        resolution: Mapping[str, Any],
        memory: Mapping[str, Any],
        available: Sequence[Mapping[str, Any]],
        gaps: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = [
            {
                "evidence_type": "executive_command",
                "reference": command.command_id,
                "intent": command.intent.intent_type,
                "confidence": command.confidence,
            },
            {
                "evidence_type": "capability_registry",
                "reference": resolution.get("registry_path"),
                "generated_at": resolution.get("generated_at"),
                "available_count": len(available),
                "gap_count": len(gaps),
            },
            {
                "evidence_type": "reality_context",
                "reference": context.get("collector") or "RealityContext.capability_access",
                "collected_at": context.get("context_collected_at"),
                "read_only": bool(context.get("read_only", True)),
            },
        ]
        rows.extend(
            {
                "evidence_type": "capability_contract",
                "reference": item.get("capability_id"),
                "status": item.get("status"),
                "runtime": item.get("runtime"),
                "adapter": item.get("adapter"),
                "last_verified": item.get("last_verified"),
            }
            for item in available
        )
        rows.extend(
            {
                "evidence_type": "capability_gap",
                "reference": item.get("capability_id"),
                "status": item.get("status"),
                "reason": item.get("reason"),
            }
            for item in gaps
        )
        rows.extend(
            {
                "evidence_type": "flint_memory",
                "reference": item.get("record_id"),
                "source_path": item.get("source_path"),
                "relevance_score": item.get("relevance_score"),
                "relevance_explanation": item.get("relevance_explanation"),
                "trusted": item.get("trusted"),
            }
            for item in memory.get("results") or []
        )
        return rows

    @staticmethod
    def _confidence(
        command: ExecutiveCommand,
        required: Sequence[str],
        available: Sequence[Mapping[str, Any]],
        memory: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> float:
        required_count = max(1, len(required))
        available_requested = {str(item.get("requested_capability")) for item in available}
        coverage = len(available_requested.intersection(required)) / required_count
        score = 0.35 + (min(command.confidence, 0.95) * 0.25) + (coverage * 0.25)
        if memory.get("results"):
            score += 0.05
        if context.get("capability_access"):
            score += 0.05
        return round(min(score, 0.9), 3)

    @staticmethod
    def _recommendation(
        plan_id: str,
        route: ExecutiveRouteDecision,
        available: Sequence[Mapping[str, Any]],
        gaps: Sequence[Mapping[str, Any]],
    ) -> ExecutiveRecommendation:
        if gaps:
            primary = gaps[0]
            action = ExecutivePlanner._acquisition_action(primary)["action"]
            summary = f"The highest-priority evidenced gap is {primary['capability_id']} ({primary['status']})."
            alternatives = [ExecutivePlanner._acquisition_action(gap)["action"] for gap in gaps[1:4]]
        else:
            capability_ids = [str(item.get("capability_id")) for item in available]
            action = "Submit the plan to Mission Runtime for execution and Verification Contract evaluation."
            summary = f"All {len(capability_ids)} required capability path(s) are currently available."
            alternatives = ["Collect fresher Reality Context evidence before execution."]
        return ExecutiveRecommendation(
            recommendation_id=f"recommendation-{uuid.uuid4().hex[:12]}",
            plan_id=plan_id,
            summary=summary,
            recommended_action=action,
            alternatives=alternatives,
            blockers=list(gaps[:5]),
            verification_required=True,
        )

    @staticmethod
    def _combined_intent(command: ExecutiveCommand, route: ExecutiveRouteDecision) -> str:
        parts = [command.intent.intent_type.replace("_", " ")]
        if route.research_needed:
            parts.append("research")
        if route.capability_acquisition_needed:
            parts.append("capability acquisition")
        if route.engineering_ticket_needed:
            parts.append("engineering recommendation")
        return " + ".join(dict.fromkeys(parts))

    @staticmethod
    def _objectives(command: ExecutiveCommand, route: ExecutiveRouteDecision) -> list[str]:
        rows = [f"Produce an evidence-backed plan for: {command.requested_outcome}."]
        if route.research_needed:
            rows.append("Identify missing knowledge before execution.")
        if route.capability_acquisition_needed:
            rows.append("Identify capability gaps without adding a parallel execution path.")
        if route.engineering_ticket_needed:
            rows.append("Define implementation and validation work for the highest-priority gap.")
        return rows

    @staticmethod
    def _decision_reasoning(
        route: ExecutiveRouteDecision,
        required: Sequence[str],
        available: Sequence[Mapping[str, Any]],
        gaps: Sequence[Mapping[str, Any]],
        memory: Mapping[str, Any],
    ) -> str:
        return (
            f"Route {route.primary_route} was selected from the Executive Command. "
            f"The registry analysis covered {len(required)} required capability IDs, found "
            f"{len(available)} executable path(s) and {len(gaps)} gap(s), and retrieved "
            f"{memory.get('result_count', 0)} trusted Flint record(s)."
        )

    @staticmethod
    def _dependencies(gaps: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "capability_id": gap.get("capability_id"),
                "state": gap.get("status"),
                "credentials": list(gap.get("missing_credentials") or []),
                "adapter": gap.get("adapter"),
                "runtime": gap.get("runtime"),
            }
            for gap in gaps[:8]
        ]

    def _persist(self, result: Mapping[str, Any]) -> Path:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        plan_id = str((result.get("plan") or {}).get("plan_id") or "plan")
        path = self.memory_dir / f"{plan_id}.json"
        self._atomic_write(path, result)
        return path

    def _store_flint_record(self, result: Mapping[str, Any], plan_path: Path) -> dict[str, Any]:
        plan = result.get("plan") or {}
        recommendation = result.get("recommendation") or {}
        stored = self.flint_retrieval.store_record(
            record_type="decision",
            record_id=f"planner-{plan.get('plan_id')}",
            content=str(recommendation.get("summary") or recommendation.get("recommended_action") or "Executive plan"),
            verification_state="UNVERIFIABLE",
            evidence=list(plan.get("evidence") or []),
            source_path=plan_path,
            source_kind="runtime",
            subject=str(plan.get("plan_id") or ""),
            predicate="executive_recommendation",
            value=recommendation,
            tags=["executive_planner", str(plan.get("intent") or "planning")],
        )
        record = stored["record"]
        record_path = self.flint_retrieval.records_dir / f"{record['record_id']}.json"
        return {
            "record_id": record.get("record_id"),
            "record_path": str(record_path),
            "verification_state": record.get("verification_state"),
            "trusted": bool(record.get("trusted")),
            "trust_reason": record.get("trust_reason"),
            "conflicts": stored.get("conflicts") or [],
        }

    @staticmethod
    def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, plan_id: str, command_id: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {
            "at": utc_now(),
            "stage": stage,
            "type": stage,
            "message": message,
            "plan_id": plan_id,
            "command_id": command_id,
            **metadata,
        }
