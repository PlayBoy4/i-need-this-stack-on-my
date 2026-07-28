import json
from pathlib import Path

from dashboard.server import executive_command_response, executive_view_snapshot
from fusiondesk.core import ExecutiveView, PresenceEngine, VoiceCommandContract


def mission_fixture(*, verified=True):
    ticket = {
        "mission_id": "mission-1",
        "current_stage": "STOP_AFTER_TICKET_GENERATION",
        "engineering_state": {"approval_required": True, "automatic_repair": False},
        "highest_priority_blocker": "Registry evidence is incomplete.",
        "proposed_repair": "Acquire registry inspection evidence.",
        "validation_plan": ["Run the focused registry test."],
        "confidence": 0.91,
        "FACT": ["capability.registry event recorded"],
    }
    return {
        "id": "mission-1",
        "user_goal": "Inspect the capability registry.",
        "status": "complete" if verified else "needs_review",
        "current_state": "COMPLETED" if verified else "FAILED",
        "created_at": "2026-07-15T20:00:00Z",
        "updated_at": "2026-07-15T20:00:09Z",
        "next_action": "none" if verified else "inspect evidence",
        "capability_resolution": {
            "required_capabilities": [
                {"requirement_id": "repository_inspection", "name": "Repository inspection", "candidates": ["repository.inspect"]},
                {"requirement_id": "research", "name": "Research", "candidates": ["research.search"]},
            ],
            "available_paths": [
                {
                    "requirement_id": "repository_inspection",
                    "requested_capability": "repository.inspect",
                    "selected_capability": "repository.inspect",
                    "fallback_used": False,
                    "contract": {
                        "status": "LIVE",
                        "adapter": "repository_inspect",
                        "runtime": "filesystem",
                        "connector_id": "local_filesystem",
                        "approval_required": False,
                        "verification_method": "path and source proof",
                        "reachable": True,
                        "configured": True,
                        "last_verified": "2026-07-15T20:00:05Z",
                        "missing_credentials": [],
                    },
                },
                {
                    "requirement_id": "research",
                    "requested_capability": "research.search",
                    "selected_capability": "research.search",
                    "fallback_used": False,
                    "contract": {
                        "status": "MISSING_CREDENTIAL",
                        "adapter": "public_search",
                        "runtime": "internet_intelligence",
                        "connector_id": "public_search",
                        "approval_required": False,
                        "verification_method": "source provenance",
                        "reachable": False,
                        "configured": False,
                        "failure_reason": "SEARCH_API_KEY is missing.",
                        "next_setup_action": "Configure the public search credential.",
                        "missing_credentials": ["SEARCH_API_KEY"],
                    },
                },
            ],
            "unavailable_capabilities": [],
        },
        "execution": {
            "draft_model_requested": "openai/gpt-4o-mini",
            "draft_model_selected": "openai/gpt-4o-mini",
            "draft_model_used": "openai/gpt-4o-mini",
            "draft_provider": "openrouter",
            "draft_health_state": "healthy",
            "draft_fallback_used": False,
            "draft_substitution_type": "none",
            "draft_substitution_reason": "",
            "judge_model_requested": "anthropic/claude-fable-5",
            "judge_model_selected": "anthropic/claude-fable-5",
            "judge_model_used": "anthropic/claude-fable-5",
            "judge_provider": "openrouter",
            "judge_health_state": "healthy",
            "judge_fallback_used": False,
            "judge_substitution_type": "none",
            "judge_substitution_reason": "",
            "judge_independent": True,
            "judge_independence_reason": "Judge used Fable independently from the worker.",
            "runtime_steps": [
                {
                    "step_id": "step-01",
                    "step_type": "repository_inspect",
                    "capability_id": "repository.inspect",
                    "runtime": "filesystem",
                    "status": "completed",
                    "proof": {"path": "fusiondesk/connectors/registry.json"},
                    "verification": {"state": "VERIFIED", "evidence": [{"source": "filesystem"}]},
                },
                {
                    "step_id": "step-02",
                    "step_type": "research_search",
                    "capability_id": "research.search",
                    "runtime": "internet_intelligence",
                    "status": "completed",
                    "output": {
                        "query": "FusionDesk capability registry",
                        "status": "COMPLETED",
                        "provider_used": "public_search",
                        "sources": [
                            {
                                "source_id": "source-1",
                                "title": "Registry source",
                                "url": "https://example.com/registry",
                                "domain": "example.com",
                                "freshness_status": "RECENT",
                                "retrieved_at": "2026-07-15T20:00:04Z",
                                "content_hash": "abc123",
                                "retrieval_method": "direct_https",
                            }
                        ],
                        "findings": [
                            {
                                "finding_id": "finding-1",
                                "statement": "The registry exposes repository inspection.",
                                "classification": "FACT",
                                "confidence": 1.0,
                                "supporting_source_ids": ["source-1"],
                            }
                        ],
                        "unknowns": ["External connector reachability."],
                    },
                },
            ],
        },
        "proof": {
            "judge_model_requested": "anthropic/claude-fable-5",
            "judge_model_selected": "anthropic/claude-fable-5",
            "judge_model_used": "anthropic/claude-fable-5",
            "judge_fallback_used": False,
            "memory_save_path": "/tmp/mission-1.json",
        },
        "verification_status": {
            "state": "VERIFIED" if verified else "FAILED",
            "confidence": 1.0,
            "verified_at": "2026-07-15T20:00:08Z",
        },
        "verified_response": json.dumps(ticket) if verified else "",
        "final_answer": json.dumps(ticket),
        "memory_path": "/tmp/mission-1.json",
        "retrieved_memory": {
            "query": "Inspect the capability registry.",
            "events": [
                {
                    "stage": "memory.retrieved",
                    "record_ids": ["record-previous"],
                    "at": "2026-07-15T20:00:01Z",
                }
            ],
        },
        "progress_events": [
            {"at": "2026-07-15T20:00:00Z", "stage": "command.received", "message": "Received."},
            {"at": "2026-07-15T20:00:01Z", "stage": "workflow.generated", "message": "Planned."},
            {"at": "2026-07-15T20:00:02Z", "stage": "research.started", "message": "Research started.", "query": "FusionDesk capability registry"},
            {"at": "2026-07-15T20:00:03Z", "stage": "capability.selected", "message": "Selected.", "capability_id": "repository.inspect"},
            {"at": "2026-07-15T20:00:04Z", "stage": "execution.started", "message": "Executing."},
            {"at": "2026-07-15T20:00:05Z", "stage": "verification.passed", "message": "Verified.", "step_id": "step-01", "state": "VERIFIED"},
            {"at": "2026-07-15T20:00:06Z", "stage": "memory.saved", "message": "Saved.", "path": "/tmp/mission-1.json"},
            {"at": "2026-07-15T20:00:07Z", "stage": "response.ready", "message": "Ready."},
            {"at": "2026-07-15T20:00:08Z", "stage": "mission.completed", "message": "Complete."},
            {"stage": "not.persisted", "message": "Missing a real timestamp."},
        ],
        "failures": [] if verified else [{"type": "verification_failed", "reason": "Evidence missing.", "at": "2026-07-15T20:00:08Z"}],
    }


def test_executive_state_generation_uses_runtime_records():
    state = ExecutiveView().build(mission=mission_fixture(), system_health={"ok": True}).to_dict()

    assert state["current_mission"]["id"] == "mission-1"
    assert state["mission_state"] == "COMPLETED"
    assert state["verification_state"] == "VERIFIED"
    assert state["system_health"]["ok"] is True
    assert state["model_truth"] == {
        "requested_model": "openai/gpt-4o-mini",
        "selected_model": "openai/gpt-4o-mini",
        "actual_model": "openai/gpt-4o-mini",
        "provider": "openrouter",
        "health_state": "healthy",
        "fallback": False,
        "fallback_reason": "",
        "substitution_type": "none",
        "substitution_reason": "",
        "role": "worker",
        "judge": {
            "requested_model": "anthropic/claude-fable-5",
            "selected_model": "anthropic/claude-fable-5",
            "actual_model": "anthropic/claude-fable-5",
            "provider": "openrouter",
            "health_state": "healthy",
            "fallback": False,
            "fallback_reason": "",
            "substitution_type": "none",
            "substitution_reason": "",
        },
        "judge_independent": True,
        "judge_independence_reason": "Judge used Fable independently from the worker.",
        "status": "RECORDED",
        "source": "mission.execution + mission.proof",
    }


def test_failed_model_runtime_reports_missing_model_truth_without_guessing():
    mission = mission_fixture(verified=False)
    mission["execution"]["runtime_steps"] = [
        {
            "step_id": "judge-failed",
            "step_type": "judge",
            "runtime": "openrouter",
            "status": "failed",
            "error": "OpenRouter HTTP 402",
        }
    ]
    for key in list(mission["execution"]):
        if key.startswith("judge_") or key.startswith("draft_"):
            mission["execution"].pop(key)
    mission["proof"] = {}

    truth = ExecutiveView().build(mission=mission).model_truth

    assert truth["requested_model"] is None
    assert truth["selected_model"] is None
    assert truth["actual_model"] is None
    assert truth["fallback"] is False
    assert truth["status"] == "NOT_RECORDED"
    assert "not persisted" in truth["fallback_reason"]


def test_executive_view_does_not_merge_worker_selection_with_judge_actual_model():
    mission = mission_fixture()
    mission["execution"].update(
        {
            "draft_model_requested": "claude-sonnet",
            "draft_model_selected": "anthropic/claude-sonnet-5",
            "draft_model_used": "anthropic/claude-sonnet-5",
            "draft_provider": "openrouter",
            "draft_substitution_type": "provider_normalization",
            "draft_substitution_reason": "Internal seat normalized to provider model.",
            "judge_model_requested": "claude-fable-5",
            "judge_model_selected": "anthropic/claude-fable-5",
            "judge_model_used": "anthropic/claude-fable-5",
            "judge_provider": "openrouter",
        }
    )

    truth = ExecutiveView().build(mission=mission).model_truth

    assert truth["requested_model"] == "claude-sonnet"
    assert truth["selected_model"] == "anthropic/claude-sonnet-5"
    assert truth["actual_model"] == "anthropic/claude-sonnet-5"
    assert truth["fallback"] is False
    assert truth["judge"]["actual_model"] == "anthropic/claude-fable-5"


def test_mission_timeline_preserves_timestamp_source_and_evidence():
    mission = mission_fixture()
    timeline = ExecutiveView().build(mission=mission).timeline

    assert len(timeline) == len(mission["progress_events"]) - 1
    assert [event["source_event"] for event in timeline] == [event["stage"] for event in mission["progress_events"][:-1]]
    assert timeline[3]["timestamp"] == "2026-07-15T20:00:03Z"
    assert timeline[3]["evidence_reference"] == "repository.inspect"
    assert all(event["source"] == "mission.progress_events" for event in timeline)


def test_capability_office_reports_adapter_connector_and_missing_credential():
    office = ExecutiveView().build(mission=mission_fixture()).capability_office

    assert office["resolved_capability"][0]["adapter"] == "repository_inspect"
    assert office["resolved_capability"][0]["connector"] == "local_filesystem"
    assert office["availability"][0]["reachable"] is True
    assert office["missing_dependencies"] == [
        {"type": "credential", "capability_id": "research.search", "dependency": "SEARCH_API_KEY"}
    ]


def test_research_office_reports_query_sources_evidence_findings_and_memory():
    office = ExecutiveView().build(mission=mission_fixture()).research_office

    assert office["active_research"][0]["query"] == "FusionDesk capability registry"
    assert office["sources_found"][0]["source_id"] == "source-1"
    assert office["evidence_collected"][0]["content_hash"] == "abc123"
    assert office["findings"][0]["supporting_source_ids"] == ["source-1"]
    assert office["unknowns"] == ["External connector reachability."]
    assert office["flint_memories"][0]["record_id"] == "record-previous"


def test_verified_engineering_ticket_and_recommendation_are_exposed():
    state = ExecutiveView().build(mission=mission_fixture())

    assert state.engineering_office["detected_issue"] == "Registry evidence is incomplete."
    assert state.engineering_office["suggested_fix"] == "Acquire registry inspection evidence."
    assert state.engineering_office["ticket_state"] == "BLOCKED"
    assert state.recommendations[0]["verification_state"] == "VERIFIED"
    assert state.recommendations[0]["confidence"] == 1.0


def test_unverified_model_text_cannot_become_recommendation_or_ticket():
    state = ExecutiveView().build(mission=mission_fixture(verified=False))

    assert state.recommendations == []
    assert state.engineering_tickets == []
    assert state.engineering_office["detected_issue"] is None
    assert state.blockers[-1]["reason"] == "Evidence missing."


def test_presence_mapping_uses_original_mission_timestamp():
    engine = PresenceEngine()

    event = engine.ingest_mission_event(
        {"at": "2026-07-15T20:00:03Z", "stage": "capability.selected", "message": "Selected."},
        mission_id="mission-1",
    )

    assert event.timestamp == "2026-07-15T20:00:03Z"
    assert event.event_type == "capability.selected"
    assert event.state == "thinking"


def test_presence_terminal_events_keep_truthful_terminal_state():
    completed = PresenceEngine()
    completed.ingest_mission_event({"at": "2026-07-15T20:00:08Z", "stage": "memory.indexed"})
    needs_review = PresenceEngine()
    needs_review.ingest_mission_event({"at": "2026-07-15T20:00:08Z", "stage": "response.requires_review"})

    assert completed.state.state == "complete"
    assert needs_review.state.state == "waiting_for_review"
    assert needs_review.state.severity == "warning"


class FakeCenter:
    def __init__(self, command):
        self.command = command

    def run_command(self, user_goal):
        assert user_goal == "Inspect the capability registry."
        return self.command

    def get_command(self, command_id):
        return self.command if command_id == self.command["id"] else None

    def list_commands(self):
        return [{"id": self.command["id"]}]


class FakeRuntime:
    def __init__(self, mission):
        self.mission = mission

    def get_mission(self, mission_id):
        return self.mission if mission_id == self.mission["id"] else None


def test_api_response_and_snapshot_use_same_executive_projection():
    mission = mission_fixture()
    command = {"id": "exec-1", "user_goal": mission["user_goal"], "mission": mission}
    center = FakeCenter(command)

    response = executive_command_response(
        {"user_goal": mission["user_goal"]},
        command_center=center,
        health={"ok": True},
    )
    snapshot = executive_view_snapshot(
        command_id="exec-1",
        command_center=center,
        runtime=FakeRuntime(mission),
        health={"ok": True},
    )

    assert response["executive"] == snapshot["executive"]
    assert snapshot["source"]["timeline"] == "mission.progress_events"


def test_dashboard_uses_truthful_executive_api_and_sse_without_timer_polling():
    server = Path("dashboard/server.py").read_text()
    app = Path("dashboard/static/app.js").read_text()
    event_stream = Path("fusiondesk/core/executive_event_stream.py").read_text()

    assert 'path == "/api/executive/view"' in server
    assert 'path == "/api/executive/events"' in server
    assert "ExecutiveEventStream" in server
    assert "SSEFrame(ExecutiveEvent.EXECUTIVE_EVENT" in event_stream
    assert "new EventSource" in app
    assert 'addEventListener("executive.event"' in app
    assert "mergeExecutiveTimelineEvent" in app
    assert 'parameters.set("last_event_id"' in app
    assert "renderMissionStream" not in app
    assert "setInterval(refresh" not in app


def test_operations_view_is_an_existing_event_stream_projection():
    index = Path("dashboard/static/index.html").read_text()
    app = Path("dashboard/static/app.js").read_text()
    styles = Path("dashboard/static/styles.css").read_text()

    for node_id in (
        "executive",
        "planner",
        "capability-resolver",
        "repository-analysis",
        "runtime-dispatcher",
        "worker-model",
        "judge",
        "verification",
        "mission-memory",
        "flint",
    ):
        assert f'data-node-id="{node_id}"' in index

    assert "operationsNodeForEvent" in app
    assert "renderExecutiveOperations" in app
    assert 'id="operationsPlan"' in index
    assert "renderExecutionPlan(executive.execution_plan || {})" in app
    assert "plan.current_stage?.name" in app
    assert "plan.completed_stage_ids" in app
    assert "plan.stages" in app
    assert "selectOperationsEvent" in app
    assert "queueOperationsEvent(timelineEvent)" in app
    assert "renderExecutiveView(JSON.parse(event.data), { operationsFromStream: true })" in app
    assert "if (operationsFromStream) renderExecutiveOperations" in app
    assert "startExecutiveEventStream(null, missionId, { fromBeginning: true })" in app
    assert 'parameters.set("last_event_id"' in app
    assert "setInterval(" not in app
    assert "/api/executive/events" in app
    assert "MissionTrace" not in app
    assert "EventBus" not in app
    assert "var(--fusion-semantic-state-active-color)" in styles
    assert "@media (prefers-reduced-motion: reduce)" in styles


def test_operations_timeline_and_graph_share_event_identity():
    app = Path("dashboard/static/app.js").read_text()

    assert 'data-event-id="${escapeHtml(event.event_id || "")}"' in app
    assert "state.selectedOperationsEventId = eventId" in app
    assert 'row.dataset.eventId === state.selectedOperationsEventId' in app
    assert "operationsNodeForEvent(item) === node.dataset.nodeId" in app


def test_repository_and_lifecycle_events_have_explicit_timeline_phases():
    view = ExecutiveView()

    assert view._phase_for_event("repository.source.read", {}) == "Repository Evidence"
    assert view._phase_for_event("mission.state.changed", {"to_state": "EXECUTING"}) == "Mission Lifecycle"
    assert view._phase_for_event("command.routed", {}) == "Executive Command"
    assert view._phase_for_event("reality_context.collected", {}) == "Executive Planning"


def test_voice_command_contract_is_architecture_only():
    contract = VoiceCommandContract(
        command="Executive, research this",
        intent="research",
        timestamp="2026-07-15T20:00:00Z",
        source="future_voice_adapter",
        confidence=0.94,
        approval_requirement="none",
    )

    assert contract.to_dict()["intent"] == "research"
    assert contract.to_dict()["source"] == "future_voice_adapter"
