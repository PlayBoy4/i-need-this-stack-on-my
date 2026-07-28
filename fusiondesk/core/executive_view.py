"""Read-only Executive Command Center projections over persisted runtime truth."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Sequence

from fusiondesk.core.executive_presence import executive_snapshot
from fusiondesk.core.presence_engine import PresenceState

@dataclass(frozen=True)
class VoiceCommandContract:
    """Future voice input contract; no microphone runtime is implied."""

    command: str
    intent: str
    timestamp: str
    source: str
    confidence: float
    approval_requirement: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ResearchOfficeState:
    active_research: Sequence[Mapping[str, Any]] = ()
    sources_found: Sequence[Mapping[str, Any]] = ()
    evidence_collected: Sequence[Mapping[str, Any]] = ()
    findings: Sequence[Mapping[str, Any]] = ()
    unknowns: Sequence[Any] = ()
    flint_memories: Sequence[Mapping[str, Any]] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CapabilityOfficeState:
    requested_capability: Sequence[Mapping[str, Any]] = ()
    resolved_capability: Sequence[Mapping[str, Any]] = ()
    availability: Sequence[Mapping[str, Any]] = ()
    missing_dependencies: Sequence[Mapping[str, Any]] = ()
    recommendations: Sequence[Mapping[str, Any]] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EngineeringOfficeState:
    detected_issue: str | None = None
    evidence: Sequence[Any] = ()
    suggested_fix: str | None = None
    validation_status: Any = None
    ticket_state: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExecutiveState:   
    current_mission: Mapping[str, Any] | None
    mission_state: str
    active_capabilities: Sequence[Mapping[str, Any]]
    runtime_activity: Sequence[Mapping[str, Any]]
    verification_state: str
    memory_activity: Sequence[Mapping[str, Any]]
    recommendations: Sequence[Mapping[str, Any]]
    engineering_tickets: Sequence[Mapping[str, Any]]
    blockers: Sequence[Mapping[str, Any]]

    executive_presence: Mapping[str, Any] = field(default_factory=dict)

    timeline: Sequence[Mapping[str, Any]] = ()
    research_office: Mapping[str, Any] = field(default_factory=dict)
    capability_office: Mapping[str, Any] = field(default_factory=dict)
    engineering_office: Mapping[str, Any] = field(default_factory=dict)
    model_truth: Mapping[str, Any] = field(default_factory=dict)
    system_health: Mapping[str, Any] = field(default_factory=dict)
    command_id: str | None = None
    executive_plan: Mapping[str, Any] = field(default_factory=dict)
    execution_plan: Mapping[str, Any] = field(default_factory=dict)
    planner_offices: Mapping[str, Any] = field(default_factory=dict)
    planner_recommendation: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ExecutiveView:
    """Project command and mission records into UI state without executing work."""

    def build(
        self,
        *,
        command: Mapping[str, Any] | None = None,
        mission: Mapping[str, Any] | None = None,
        system_health: Mapping[str, Any] | None = None,
        plan: Mapping[str, Any] | None = None,
    ) -> ExecutiveState:
        command_data = dict(command or {})
        mission_data = dict(mission or command_data.get("mission") or {})
        health_data = dict(system_health or {})
        planning_data = dict(plan or command_data.get("executive_plan") or {})
        research = self._research_office(mission_data)
        capability = self._capability_office(mission_data)
        engineering = self._engineering_office(mission_data)
        timeline = self._timeline(mission_data)
        verification_state = self._verification_state(mission_data)
        recommendations = self._recommendations(mission_data, engineering, verification_state)
        engineering_tickets = [engineering.to_dict()] if engineering.detected_issue else []
        presence = PresenceState(
            state=str(
                mission_data.get("current_state")
                or mission_data.get("state")
                or "idle"
            )
        )

        presence_projection = executive_snapshot(presence)
        
        return ExecutiveState(
            current_mission=self._mission_summary(mission_data) if mission_data else None,
            mission_state=str(mission_data.get("current_state") or mission_data.get("status") or "idle"),
            active_capabilities=list(capability.resolved_capability),
            runtime_activity=self._runtime_activity(mission_data),
            verification_state=verification_state,
            executive_presence=presence_projection,
	    memory_activity=self._memory_activity(mission_data),           
	    recommendations=recommendations,
            engineering_tickets=engineering_tickets,
            blockers=self._blockers(mission_data, capability),
            timeline=timeline,
            research_office=research.to_dict(),
            capability_office=capability.to_dict(),
            engineering_office=engineering.to_dict(),
            model_truth=self._model_truth(mission_data),
            system_health=self._health_summary(health_data),
            command_id=str(command_data.get("id")) if command_data.get("id") else None,
            executive_plan=dict(planning_data.get("plan") or planning_data),
            execution_plan=self._execution_plan(mission_data),
            planner_offices=dict(planning_data.get("offices") or {}),
            planner_recommendation=dict(planning_data.get("recommendation") or {}),
        )

    def _timeline(self, mission: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        mission_id = str(mission.get("id") or "")
        for index, raw_event in enumerate(mission.get("progress_events") or []):
            if not isinstance(raw_event, Mapping):
                continue
            source_event = str(raw_event.get("stage") or raw_event.get("event") or raw_event.get("type") or "")
            timestamp = raw_event.get("at") or raw_event.get("timestamp")
            if not source_event or not timestamp:
                continue
            rows.append(
                {
                    "event_id": f"{mission_id or 'mission'}:{index}:{source_event}",
                    "phase": self._phase_for_event(source_event, raw_event),
                    "timestamp": str(timestamp),
                    "status": self._status_for_event(source_event, raw_event),
                    "message": str(raw_event.get("message") or ""),
                    "evidence_reference": self._event_evidence_reference(raw_event, index),
                    "source_event": source_event,
                    "source": "mission.progress_events",
                    "step_id": raw_event.get("step_id"),
                    "capability_id": raw_event.get("capability_id"),
                    "runtime": raw_event.get("runtime"),
                    "execution_stage_id": raw_event.get("execution_stage_id"),
                    "execution_stage": raw_event.get("execution_stage"),
                }
            )
        return rows

    def _execution_plan(self, mission: Mapping[str, Any]) -> dict[str, Any]:
        plan = mission.get("execution_plan")
        if not isinstance(plan, Mapping):
            return {}
        stages = [
            dict(stage)
            for stage in plan.get("stages") or []
            if isinstance(stage, Mapping)
        ]
        runtime_by_id = {
            str(step.get("step_id") or ""): step for step in self._runtime_steps(mission)
        }
        completed = [
            str(stage.get("stage_id") or "")
            for stage in stages
            if str((runtime_by_id.get(str(stage.get("runtime_step_id") or "")) or {}).get("status") or "")
            in {"complete", "completed"}
        ]
        current = next(
            (
                stage
                for stage in stages
                if str(stage.get("stage_id") or "") not in completed
            ),
            None,
        )
        return {
            "mission_type": plan.get("mission_type"),
            "strategy": plan.get("strategy"),
            "stages": stages,
            "stage_names": list(plan.get("stage_names") or []),
            "current_stage": dict(current) if current else None,
            "completed_stage_ids": completed,
            "remaining_stage_ids": [
                str(stage.get("stage_id") or "")
                for stage in stages
                if str(stage.get("stage_id") or "") not in completed
            ],
            "confidence": plan.get("confidence"),
            "reasoning": plan.get("reasoning"),
            "validation": dict(mission.get("execution_plan_validation") or {}),
            "source": "mission.execution_plan",
        }

    def _research_office(self, mission: Mapping[str, Any]) -> ResearchOfficeState:
        queries: list[dict[str, Any]] = []
        sources: list[dict[str, Any]] = []
        evidence: list[dict[str, Any]] = []
        findings: list[dict[str, Any]] = []
        unknowns: list[Any] = []
        seen_queries: set[str] = set()
        seen_sources: set[str] = set()
        seen_findings: set[str] = set()

        for step in self._runtime_steps(mission):
            output = step.get("output")
            if not isinstance(output, Mapping):
                continue
            query = str(output.get("query") or "").strip()
            if query and query not in seen_queries:
                seen_queries.add(query)
                queries.append(
                    {
                        "query": query,
                        "status": output.get("status") or step.get("status"),
                        "provider": output.get("provider_used"),
                        "step_id": step.get("step_id"),
                    }
                )
            for source in output.get("sources") or []:
                if not isinstance(source, Mapping):
                    continue
                source_key = str(source.get("source_id") or source.get("url") or "")
                if not source_key or source_key in seen_sources:
                    continue
                seen_sources.add(source_key)
                sources.append(
                    {
                        "source_id": source.get("source_id"),
                        "title": source.get("title"),
                        "url": source.get("url"),
                        "domain": source.get("domain"),
                        "freshness": source.get("freshness_status"),
                        "retrieved_at": source.get("retrieved_at"),
                    }
                )
                evidence.append(
                    {
                        "source_id": source.get("source_id"),
                        "content_hash": source.get("content_hash"),
                        "retrieval_method": source.get("retrieval_method"),
                    }
                )
            for finding in output.get("findings") or []:
                if not isinstance(finding, Mapping):
                    continue
                finding_key = str(finding.get("finding_id") or finding.get("statement") or "")
                if not finding_key or finding_key in seen_findings:
                    continue
                seen_findings.add(finding_key)
                findings.append(
                    {
                        "finding_id": finding.get("finding_id"),
                        "statement": finding.get("statement"),
                        "classification": finding.get("classification"),
                        "confidence": finding.get("confidence"),
                        "supporting_source_ids": list(finding.get("supporting_source_ids") or []),
                    }
                )
            unknowns.extend(list(output.get("unknowns") or []))

        if not queries:
            for event in mission.get("progress_events") or []:
                if not isinstance(event, Mapping) or not str(event.get("stage") or "").startswith("research."):
                    continue
                query = str(event.get("query") or "").strip()
                if query and query not in seen_queries:
                    seen_queries.add(query)
                    queries.append(
                        {
                            "query": query,
                            "status": self._status_for_event(str(event.get("stage")), event),
                            "provider": event.get("provider"),
                            "step_id": event.get("step_id"),
                        }
                    )

        flint_memories: list[dict[str, Any]] = []
        retrieved = mission.get("retrieved_memory")
        if isinstance(retrieved, Mapping):
            for event in retrieved.get("events") or []:
                if isinstance(event, Mapping):
                    for record_id in event.get("record_ids") or []:
                        flint_memories.append(
                            {
                                "record_id": record_id,
                                "query": retrieved.get("query"),
                                "source_event": event.get("stage") or event.get("type"),
                            }
                        )

        return ResearchOfficeState(queries, sources, evidence, findings, unknowns, flint_memories)

    def _capability_office(self, mission: Mapping[str, Any]) -> CapabilityOfficeState:
        resolution = mission.get("capability_resolution")
        if not isinstance(resolution, Mapping):
            return CapabilityOfficeState()
        requested: list[dict[str, Any]] = []
        resolved: list[dict[str, Any]] = []
        availability: list[dict[str, Any]] = []
        missing: list[dict[str, Any]] = []
        recommendations: list[dict[str, Any]] = []

        for requirement in resolution.get("required_capabilities") or []:
            if not isinstance(requirement, Mapping):
                continue
            requested.append(
                {
                    "requirement_id": requirement.get("requirement_id"),
                    "name": requirement.get("name"),
                    "candidates": list(requirement.get("candidates") or []),
                }
            )
        for path in resolution.get("available_paths") or []:
            if not isinstance(path, Mapping):
                continue
            contract = path.get("contract") if isinstance(path.get("contract"), Mapping) else {}
            row = {
                "requirement_id": path.get("requirement_id"),
                "requested_capability": path.get("requested_capability"),
                "selected_capability": path.get("selected_capability"),
                "capability_key": contract.get("capability_key"),
                "status": contract.get("status") or "UNKNOWN",
                "public_state": contract.get("public_state") or contract.get("registry_state") or "UNKNOWN",
                "adapter": contract.get("adapter"),
                "runtime": contract.get("runtime"),
                "connector": contract.get("connector_id"),
                "approval_required": bool(contract.get("approval_required")),
                "verification_method": contract.get("verification_method"),
                "last_verified": contract.get("last_verified"),
                "fallback_used": bool(path.get("fallback_used")),
                "fallback_reason": path.get("fallback_reason"),
            }
            resolved.append(row)
            availability.append(
                {
                    "capability_id": path.get("selected_capability"),
                    "capability_key": contract.get("capability_key"),
                    "status": contract.get("status") or "UNKNOWN",
                    "public_state": contract.get("public_state") or contract.get("registry_state") or "UNKNOWN",
                    "reachable": bool(contract.get("reachable")),
                    "configured": bool(contract.get("configured")),
                    "failure_reason": contract.get("failure_reason"),
                }
            )
            for credential in contract.get("missing_credentials") or []:
                missing.append(
                    {
                        "type": "credential",
                        "capability_id": path.get("selected_capability"),
                        "dependency": credential,
                    }
                )
            if contract.get("next_setup_action"):
                recommendations.append(
                    {
                        "capability_id": path.get("selected_capability"),
                        "recommendation": contract.get("next_setup_action"),
                    }
                )
        for unavailable in resolution.get("unavailable_capabilities") or []:
            if not isinstance(unavailable, Mapping):
                continue
            missing.append(
                {
                    "type": "capability",
                    "capability_id": unavailable.get("requirement_id"),
                    "dependency": unavailable.get("requirement_name") or unavailable.get("requirement_id"),
                    "candidates": list(unavailable.get("candidates") or []),
                }
            )
        return CapabilityOfficeState(requested, resolved, availability, missing, recommendations)

    def _engineering_office(self, mission: Mapping[str, Any]) -> EngineeringOfficeState:
        verified_response = str(mission.get("verified_response") or "").strip()
        if not verified_response:
            return EngineeringOfficeState()
        payload = self._json_object(verified_response)
        if not payload:
            return EngineeringOfficeState()
        ticket = payload.get("engineering_ticket") if isinstance(payload.get("engineering_ticket"), Mapping) else payload
        issue = ticket.get("highest_priority_blocker") or ticket.get("detected_issue")
        suggested_fix = ticket.get("proposed_repair") or ticket.get("suggested_fix")
        if not issue and not suggested_fix:
            return EngineeringOfficeState()
        engineering_state = ticket.get("engineering_state")
        if isinstance(engineering_state, Mapping):
            ticket_state = "BLOCKED" if engineering_state.get("approval_required") else str(ticket.get("current_stage") or "OPEN")
        else:
            ticket_state = str(engineering_state or ticket.get("current_stage") or "OPEN")
        evidence = ticket.get("FACT") or ticket.get("evidence") or []
        if not isinstance(evidence, Sequence) or isinstance(evidence, (str, bytes)):
            evidence = [evidence] if evidence else []
        validation = ticket.get("validation_plan") or ticket.get("validation_status")
        return EngineeringOfficeState(
            detected_issue=str(issue) if issue else None,
            evidence=list(evidence),
            suggested_fix=str(suggested_fix) if suggested_fix else None,
            validation_status=validation,
            ticket_state=ticket_state,
        )

    def _recommendations(
        self,
        mission: Mapping[str, Any],
        engineering: EngineeringOfficeState,
        verification_state: str,
    ) -> list[dict[str, Any]]:
        verified_response = str(mission.get("verified_response") or "").strip()
        if not verified_response or verification_state != "VERIFIED":
            return []
        verification = mission.get("verification_status")
        confidence = verification.get("confidence") if isinstance(verification, Mapping) else None
        evidence_refs = [
            event.get("path") or event.get("record_id") or event.get("source_id") or event.get("step_id")
            for event in mission.get("progress_events") or []
            if isinstance(event, Mapping)
            and str(event.get("stage") or "").startswith(("verification.", "memory.", "judge."))
            and (event.get("path") or event.get("record_id") or event.get("source_id") or event.get("step_id"))
        ]
        return [
            {
                "recommendation": engineering.suggested_fix or verified_response,
                "confidence": confidence,
                "evidence": evidence_refs,
                "next_action": engineering.validation_status or mission.get("next_action") or "none",
                "verification_state": verification_state,
            }
        ]

    def _runtime_activity(self, mission: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for step in self._runtime_steps(mission):
            verification = step.get("verification") if isinstance(step.get("verification"), Mapping) else {}
            rows.append(
                {
                    "step_id": step.get("step_id"),
                    "step_type": step.get("step_type"),
                    "capability_id": step.get("capability_id"),
                    "runtime": step.get("runtime"),
                    "status": step.get("status"),
                    "error": step.get("error"),
                    "verification_state": verification.get("state"),
                    "evidence_reference": self._step_evidence_reference(step),
                }
            )
        return rows

    def _memory_activity(self, mission: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for event in mission.get("progress_events") or []:
            if not isinstance(event, Mapping):
                continue
            stage = str(event.get("stage") or "")
            if not stage.startswith("memory."):
                continue
            rows.append(
                {
                    "timestamp": event.get("at") or event.get("timestamp"),
                    "source_event": stage,
                    "status": self._status_for_event(stage, event),
                    "path": event.get("path"),
                    "record_id": event.get("record_id"),
                    "message": event.get("message"),
                }
            )
        return rows

    def _blockers(
        self,
        mission: Mapping[str, Any],
        capability: CapabilityOfficeState,
    ) -> list[dict[str, Any]]:
        blockers = list(capability.missing_dependencies)
        for failure in mission.get("failures") or []:
            if isinstance(failure, Mapping):
                blockers.append(
                    {
                        "type": failure.get("type") or "mission_failure",
                        "reason": failure.get("reason"),
                        "timestamp": failure.get("at"),
                    }
                )
        return blockers

    def _model_truth(self, mission: Mapping[str, Any]) -> dict[str, Any]:
        execution = mission.get("execution") if isinstance(mission.get("execution"), Mapping) else {}
        proof = mission.get("proof") if isinstance(mission.get("proof"), Mapping) else {}
        worker = self._role_model_truth(execution, proof, "draft")
        judge = self._role_model_truth(execution, proof, "judge")
        model_steps = [
            step
            for step in self._runtime_steps(mission)
            if str(step.get("runtime") or "") == "openrouter"
            or str(step.get("step_type") or "") in {"model_call", "judge"}
        ]
        primary = worker if any(worker.get(key) for key in ("requested_model", "selected_model", "actual_model")) else judge
        if primary.get("actual_model"):
            truth_status = "RECORDED" if primary.get("provider") else "PARTIALLY_RECORDED"
        elif model_steps:
            truth_status = "NOT_RECORDED"
            primary["fallback_reason"] = primary.get("fallback_reason") or (
                "Model runtime was reached, but requested, selected, and actual model IDs were not persisted before it failed."
            )
        else:
            truth_status = "NOT_APPLICABLE"
            primary["fallback_reason"] = primary.get("fallback_reason") or "No model runtime was invoked for this mission."
        return {
            **primary,
            "role": "worker" if primary is worker else "judge",
            "judge": judge,
            "judge_independent": execution.get("judge_independent")
            if "judge_independent" in execution
            else proof.get("judge_independent"),
            "judge_independence_reason": execution.get("judge_independence_reason")
            or proof.get("judge_independence_reason")
            or "",
            "status": truth_status,
            "source": "mission.execution + mission.proof" if execution or proof else None,
        }

    @staticmethod
    def _role_model_truth(
        execution: Mapping[str, Any],
        proof: Mapping[str, Any],
        role: str,
    ) -> dict[str, Any]:
        prefix = "draft" if role == "draft" else "judge"
        requested = execution.get(f"{prefix}_model_requested") or proof.get(f"{prefix}_model_requested")
        selected = execution.get(f"{prefix}_model_selected") or proof.get(f"{prefix}_model_selected")
        actual = execution.get(f"{prefix}_model_used") or proof.get(f"{prefix}_model_used")
        provider = execution.get(f"{prefix}_provider") or proof.get(f"{prefix}_provider")
        health_state = execution.get(f"{prefix}_health_state") or proof.get(f"{prefix}_health_state")
        fallback_key = "draft_fallback_used" if role == "draft" else "judge_fallback_used"
        proof_fallback_key = "draft_fallback_status" if role == "draft" else "judge_fallback_used"
        fallback = bool(execution.get(fallback_key) or proof.get(proof_fallback_key))
        fallback_reason = execution.get(f"{prefix}_fallback_reason") or proof.get(f"{prefix}_fallback_reason") or ""
        substitution_type = (
            execution.get(f"{prefix}_substitution_type")
            or proof.get(f"{prefix}_substitution_type")
            or ("fallback" if fallback else "none")
        )
        substitution_reason = (
            execution.get(f"{prefix}_substitution_reason")
            or proof.get(f"{prefix}_substitution_reason")
            or fallback_reason
        )
        return {
            "requested_model": requested,
            "selected_model": selected,
            "actual_model": actual,
            "provider": provider,
            "health_state": health_state,
            "fallback": fallback,
            "fallback_reason": fallback_reason,
            "substitution_type": substitution_type,
            "substitution_reason": substitution_reason,
        }

    @staticmethod
    def _mission_summary(mission: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "id": mission.get("id"),
            "user_goal": mission.get("user_goal"),
            "status": mission.get("status"),
            "current_state": mission.get("current_state"),
            "created_at": mission.get("created_at"),
            "updated_at": mission.get("updated_at"),
            "next_action": mission.get("next_action"),
            "approval_status": mission.get("approval_status"),
            "memory_reference": mission.get("memory_reference") or mission.get("memory_path"),
        }

    @staticmethod
    def _health_summary(health: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "ok": health.get("ok"),
            "router_status": health.get("router_status"),
            "execution_engine_status": health.get("execution_engine_status"),
            "seat_assignment_status": health.get("seat_assignment_status"),
            "memory_health": health.get("memory_health"),
        }

    @staticmethod
    def _runtime_steps(mission: Mapping[str, Any]) -> list[Mapping[str, Any]]:
        execution = mission.get("execution")
        if isinstance(execution, Mapping) and isinstance(execution.get("runtime_steps"), Sequence):
            return [step for step in execution.get("runtime_steps") or [] if isinstance(step, Mapping)]
        return [step for step in mission.get("runtime_steps") or [] if isinstance(step, Mapping)]

    @staticmethod
    def _verification_state(mission: Mapping[str, Any]) -> str:
        status = mission.get("verification_status")
        if isinstance(status, Mapping):
            return str(status.get("state") or "UNKNOWN")
        verification = mission.get("verification")
        if isinstance(verification, Mapping):
            return str(verification.get("state") or "UNKNOWN")
        return "UNKNOWN"

    @staticmethod
    def _step_evidence_reference(step: Mapping[str, Any]) -> Any:
        verification = step.get("verification")
        if isinstance(verification, Mapping):
            evidence = verification.get("evidence") or []
            if evidence:
                return f"runtime_steps.{step.get('step_id')}.verification.evidence"
        proof = step.get("proof")
        if isinstance(proof, Mapping) and proof:
            return f"runtime_steps.{step.get('step_id')}.proof"
        return None

    @staticmethod
    def _event_evidence_reference(event: Mapping[str, Any], index: int) -> str:
        for key in ("path", "record_id", "source_id", "finding_id", "step_id", "capability_id"):
            if event.get(key):
                return str(event[key])
        return f"mission.progress_events[{index}]"

    @staticmethod
    def _phase_for_event(stage: str, event: Mapping[str, Any]) -> str:
        if stage.startswith("execution.plan."):
            return "Execution Planning"
        if stage.startswith("execution.stage."):
            return str(event.get("execution_stage") or "Execution")
        if stage.startswith("planner."):
            return "Executive Planning"
        if stage in {ExecutiveEvent.COMMAND_RECEIVED, ExecutiveEvent.MISSION_CREATED}:
            return "Mission received"
        if stage.startswith("command."):
            return "Executive Command"
        if stage == ExecutiveEvent.MISSION_COMPLETED or (
            stage == ExecutiveEvent.MISSION_STATE_CHANGED and event.get("to_state") == "COMPLETED"
        ):
            return "Completion"
        if stage.startswith("mission."):
            return "Mission Lifecycle"
        if stage.startswith(("workflow.", "reality_context.")):
            return "Executive Planning"
        if stage.startswith("research."):
            return "Research Office"
        if stage.startswith("capability.") or stage.startswith("seat."):
            return "Capability Resolution"
        if stage.startswith("repository."):
            return "Repository Evidence"
        if stage.startswith("verification.") or stage.startswith("judge."):
            return "Verification"
        if stage.startswith("memory."):
            return "Flint Memory"
        if stage.startswith("response."):
            return "Recommendation"
        if stage.startswith("engineering.") or stage.startswith("ticket."):
            return "Engineering Ticket"
        if stage.startswith(("execution.", "runtime.", "step.", "model.", "browser.", "coding.", "test.", "artifact.", "approval.")):
            return "Execution"
        return "Executive analysis"

    @staticmethod
    def _status_for_event(stage: str, event: Mapping[str, Any]) -> str:
        explicit = event.get("state") or event.get("status") or event.get("to_state")
        if explicit:
            return str(explicit)
        if any(marker in stage for marker in ("failed", "rejected", "error")):
            return "FAILED"
        if stage == ExecutiveEvent.PLANNER_RECOMMENDATION_CREATED:
            return "COMPLETED"
        if any(marker in stage for marker in ("requires_review", "requires_approval", "waiting")):
            return "REQUIRES_REVIEW"
        if any(marker in stage for marker in ("completed", "passed", "ready", "saved", "recalled", "indexed", "selected", "found")):
            return "COMPLETED"
        if any(marker in stage for marker in ("started", "running", "resolving", "created", "received")):
            return "ACTIVE"
        return "RECORDED"

    @staticmethod
    def _json_object(value: str) -> dict[str, Any] | None:
        text = value.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines:
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start < 0 or end <= start:
                return None
            try:
                payload = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
        return payload if isinstance(payload, dict) else None


__all__ = [
    "CapabilityOfficeState",
    "EngineeringOfficeState",
    "ExecutiveState",
    "ExecutiveView",
    "ResearchOfficeState",
    "VoiceCommandContract",
]
