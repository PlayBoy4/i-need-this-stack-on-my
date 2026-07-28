import json
from pathlib import Path

import pytest

from dashboard.server import (
    executive_contract_command_response,
    executive_contract_command_status,
)
from fusiondesk.core import (
    CommandSource,
    ExecutiveCommandCenter,
    ExecutiveRouter,
    MissionRuntime,
    PresenceEngine,
    ResponseStyle,
)


class FakeExecutionEngine:
    def execute(self, *, task, plan, memory_context=None):
        is_judge = bool(plan.get("strict_preferred_models"))
        model = "anthropic/claude-opus-4.8" if is_judge else "openai/gpt-5.6-luna"
        answer = f"{'judge' if is_judge else 'draft'} verified recommendation"
        return {
            "ok": True,
            "message": answer,
            "answer": answer,
            "execution": {
                "connector": "openrouter",
                "model": model,
                "attempts": [{"connector": "openrouter", "model": model, "ok": True}],
                "fallback_used": False,
            },
        }


def command_center(tmp_path: Path, execution_engine=None) -> ExecutiveCommandCenter:
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(json.dumps({
        "planner": {"model_key": "claude-sonnet"},
        "researcher": {"model_key": "gemini-2.5-flash"},
        "builder": {"model_key": "gpt-5.6-luna"},
        "judge": {"model_key": "gpt-5.6-sol"},
    }))
    runtime = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=seats_path,
        execution_engine=execution_engine or FakeExecutionEngine(),
    )
    return ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "executive",
        seats_path=seats_path,
    )


def test_command_creation_and_intent_extraction():
    command = ExecutiveRouter().interpret(
        "Inspect FusionDesk registry and recommend the next capability to build.",
        source=CommandSource.TEXT,
        response_style=ResponseStyle.CONCISE,
    )

    assert command.command_id.startswith("exec-")
    assert command.intent.intent_type == "inspect"
    assert command.intent.user_goal.startswith("Inspect FusionDesk")
    assert "repository.inspect" in command.intent.required_capabilities
    assert "judge.verify" in command.intent.required_capabilities
    assert command.expected_response_type is ResponseStyle.CONCISE
    assert [event["stage"] for event in command.events] == ["command.received", "command.interpreted"]


def test_repository_summary_is_inspection_intent():
    command = ExecutiveRouter().interpret("Summarize this repository.")

    assert command.intent.intent_type == "inspect"
    assert command.intent.required_capabilities[:3] == (
        "repository.inspect",
        "repository.analyze",
        "model.generate",
    )


def test_router_decides_without_executing():
    router = ExecutiveRouter()
    command = router.interpret("Research browser automation capabilities")
    decision = router.decide(command)

    assert decision.primary_route == "capability_acquisition"
    assert decision.research_needed is True
    assert decision.capability_acquisition_needed is True
    assert decision.direct_execution_possible is False
    assert not hasattr(router, "mission_runtime")


def test_router_detects_approval_requirements():
    command = ExecutiveRouter().interpret("Deploy this change to production")

    assert command.approval_required is True
    assert command.risk_level.value == "high"


@pytest.mark.parametrize("value", ["", "help", "do it"])
def test_invalid_or_missing_commands_are_rejected(value):
    with pytest.raises(ValueError):
        ExecutiveRouter().interpret(value)


def test_command_integrates_with_mission_runtime_and_capability_resolution(tmp_path):
    record = command_center(tmp_path).run_command(
        "Inspect FusionDesk registry and recommend the next capability to build."
    )

    mission = record["mission"]
    assert mission["executive_command"]["command_id"] == record["id"]
    assert mission["capability_resolution"]
    assert "repository.inspect" in mission["capabilities_required"]
    assert [event["stage"] for event in record["progress_events"][:3]] == [
        "command.received",
        "command.interpreted",
        "command.routed",
    ]
    assert record["progress_events"][-1]["stage"] == "command.completed"


def test_response_contains_only_verified_recommendation(tmp_path):
    record = command_center(tmp_path).run_command("Analyze the local implementation summary")

    response = record["response"]
    assert response["command_id"] == record["id"]
    assert response["verification_state"] == "VERIFIED"
    assert response["recommendation"] == record["mission"]["verified_response"]
    assert response["evidence"]


def test_unverified_model_text_is_not_returned_as_recommendation(tmp_path):
    class FailedExecutionEngine:
        def execute(self, *, task, plan, memory_context=None):
            return {
                "ok": False,
                "message": "unverified model claim",
                "answer": "unverified model claim",
                "execution": {
                    "connector": "openrouter",
                    "model": "openai/gpt-4o-mini",
                    "attempts": [{"model": "openai/gpt-4o-mini", "ok": False}],
                    "fallback_used": False,
                },
            }

    record = command_center(tmp_path, FailedExecutionEngine()).run_command("Analyze this implementation")

    assert record["status"] == "needs_review"
    assert record["response"]["recommendation"] == ""
    assert record["progress_events"][-1]["stage"] == "command.failed"


def test_presence_engine_maps_real_command_events():
    engine = PresenceEngine()

    interpreted = engine.ingest_mission_event({"stage": "command.interpreted", "message": "Intent parsed."})
    routed = engine.ingest_mission_event({"stage": "command.routed", "message": "Mission Runtime selected."})

    assert interpreted.state == "thinking"
    assert routed.state == "planning"


def test_singular_executive_api_creates_and_reads_command(tmp_path):
    center = command_center(tmp_path)
    created = executive_contract_command_response(
        {"command": "Inspect FusionDesk registry and recommend the next capability to build."},
        command_center=center,
    )

    assert created["ok"] is True
    assert created["command"]["source"] == "api"
    assert created["mission_id"]
    assert created["route"]["primary_route"] == "engineering_ticket"
    assert created["verification"]["state"] == "VERIFIED"
    assert Path(created["flint_record"]).exists()

    status = executive_contract_command_status(created["command"]["command_id"], command_center=center)
    assert status["ok"] is True
    assert status["command_state"]["status"] == "complete"
    assert status["mission_id"] == created["mission_id"]


def test_singular_executive_api_rejects_missing_information(tmp_path):
    center = command_center(tmp_path)

    assert executive_contract_command_response({}, command_center=center)["status_code"] == 400
    result = executive_contract_command_response({"command": "help"}, command_center=center)
    assert result["ok"] is False
    assert result["status_code"] == 400


def test_server_declares_singular_command_routes():
    source = Path("dashboard/server.py").read_text()

    assert 'path == "/api/executive/command"' in source
    assert 'path.startswith("/api/executive/command/")' in source
