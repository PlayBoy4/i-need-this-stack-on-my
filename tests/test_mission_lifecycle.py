import subprocess

import pytest

from dashboard.server import mission_lifecycle_response
from fusiondesk.core import MissionLifecycle, MissionRuntime, MissionState, RuntimeDispatcher


def test_lifecycle_initializes_durable_storage(tmp_path):
    memory_dir = tmp_path / "missions"

    MissionLifecycle(memory_dir)

    assert memory_dir.is_dir()


def lifecycle_mission(tmp_path, mission_id="mission-lifecycle"):
    lifecycle = MissionLifecycle(tmp_path / "missions")
    mission = {
        "id": mission_id,
        "user_goal": "Inspect repository safely",
        "created_at": "2026-07-15T00:00:00Z",
        "progress_events": [],
        "memory_path": None,
    }
    return lifecycle, lifecycle.initialize(mission)


def transition_to_executing(lifecycle, mission):
    lifecycle.transition(mission, MissionState.PLANNING, next_action="plan")
    lifecycle.transition(mission, MissionState.RESOLVING_CAPABILITIES, next_action="resolve")
    lifecycle.transition(mission, MissionState.EXECUTING, next_action="execute")


def test_state_transitions_store_required_contract(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path)
    transition_to_executing(lifecycle, mission)
    lifecycle.transition(mission, MissionState.VERIFYING, next_action="verify")
    lifecycle.transition(mission, MissionState.COMPLETED, next_action="none")

    assert mission["current_state"] == "COMPLETED"
    assert mission["previous_state"] == "VERIFYING"
    assert mission["status"] == "complete"
    assert mission["updated_at"]
    assert mission["memory_reference"]
    assert {
        "mission_id",
        "created_at",
        "updated_at",
        "user_request",
        "current_state",
        "previous_state",
        "next_action",
        "capabilities_required",
        "capabilities_selected",
        "runtime_steps",
        "approval_status",
        "verification_status",
        "evidence",
        "failures",
        "resume_point",
        "memory_reference",
    } <= mission.keys()
    stages = [event["stage"] for event in mission["progress_events"]]
    assert "mission.created" in stages
    assert "mission.state.changed" in stages
    assert "mission.completed" in stages


def test_atomic_persistence_survives_new_lifecycle_instance(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path)
    lifecycle.transition(mission, MissionState.PLANNING, next_action="build plan")

    restarted = MissionLifecycle(tmp_path / "missions")
    loaded = restarted.load(mission["id"])

    assert loaded is not None
    assert loaded["current_state"] == "PLANNING"
    assert loaded["next_action"] == "build plan"
    assert loaded["memory_reference"] == mission["memory_reference"]


def test_restart_recovery_preserves_completed_work_and_resume_point(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path)
    transition_to_executing(lifecycle, mission)
    mission["runtime_steps"] = [
        {
            "step_id": "step-01",
            "step_type": "file_read",
            "status": "completed",
            "verification": {"state": "VERIFIED"},
        },
        {"step_id": "step-02", "step_type": "file_read", "status": "executing"},
    ]
    mission["evidence"] = [{"step_id": "step-01", "verification_state": "VERIFIED"}]
    lifecycle.persist(mission)

    restarted = MissionLifecycle(tmp_path / "missions")
    recovered = restarted.recover_incomplete()

    assert len(recovered) == 1
    record = recovered[0]
    assert record["current_state"] == "RECOVERING"
    assert record["recovery_decision"] == "resume"
    assert record["resume_point"]["step_id"] == "step-02"
    assert record["runtime_steps"][0]["status"] == "completed"
    assert record["runtime_steps"][1]["status"] == "pending"
    assert record["evidence"] == mission["evidence"]
    assert any(event["stage"] == "mission.recovered" for event in record["progress_events"])


class FakeRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(list(args))
        return subprocess.CompletedProcess(args, 0, "opened\n", "")


class FakeModelRouter:
    def __init__(self):
        self.calls = []

    def route(self, *, task, seat_plan, memory_context=None):
        self.calls.append(task)
        model = "anthropic/claude-fable-5" if seat_plan.get("strict_preferred_models") else "openai/gpt-4o-mini"
        return {
            "ok": True,
            "message": f"verified response from {model}",
            "answer": f"verified response from {model}",
            "execution": {
                "connector": "openrouter",
                "model": model,
                "attempts": [{"connector": "openrouter", "model": model, "ok": True}],
                "fallback_used": False,
            },
        }


def test_approval_resume_executes_protected_step_exactly_once(tmp_path):
    runner = FakeRunner()
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router, command_runner=runner)
    runtime = MissionRuntime(
        memory_dir=tmp_path / "missions",
        model_router=router,
        runtime_dispatcher=dispatcher,
    )

    waiting = runtime.run_mission_from_executive_command_center(
        "Open https://example.com and publish externally"
    )

    assert waiting["current_state"] == "WAITING_FOR_APPROVAL"
    assert waiting["approval_status"]["state"] == "PENDING"
    assert runner.calls == []

    completed = runtime.approve_mission(waiting["id"], approved_by="gerald")

    assert completed["current_state"] == "COMPLETED"
    assert completed["approval_status"]["state"] == "GRANTED"
    assert runner.calls == [["open", "https://example.com"]]
    assert any(event["stage"] == "mission.resumed" for event in completed["progress_events"])
    with pytest.raises(ValueError, match="Completed missions cannot be resumed"):
        runtime.resume_mission(completed["id"])
    assert runner.calls == [["open", "https://example.com"]]


@pytest.mark.parametrize("cancellation_type", ["user", "timeout", "failed_dependency"])
def test_cancellation_records_source_and_reason(tmp_path, cancellation_type):
    lifecycle, mission = lifecycle_mission(tmp_path, f"cancel-{cancellation_type}")

    lifecycle.cancel(
        mission,
        reason=f"cancelled by {cancellation_type}",
        cancellation_type=cancellation_type,
    )

    assert mission["current_state"] == "CANCELLED"
    assert mission["failures"][-1]["type"] == f"{cancellation_type}_cancellation"
    assert mission["next_action"] == "none"
    assert any(event["stage"] == "mission.cancelled" for event in mission["progress_events"])


def test_failed_recovery_does_not_repeat_ambiguous_side_effect(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path, "unsafe-recovery")
    transition_to_executing(lifecycle, mission)
    mission["runtime_steps"] = [
        {"step_id": "step-write", "step_type": "file_create", "status": "executing"}
    ]
    lifecycle.persist(mission)

    recovered = MissionLifecycle(tmp_path / "missions").recover_incomplete()[0]

    assert recovered["current_state"] == "FAILED"
    assert recovered["recovery_decision"] == "fail_safely"
    assert recovered["runtime_steps"][0]["status"] == "executing"
    assert recovered["failures"][-1]["type"] == "ambiguous_interrupted_side_effect"


def test_recovery_without_compiled_checkpoint_fails_safely(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path, "planning-recovery")
    lifecycle.transition(mission, MissionState.PLANNING, next_action="compile runtime steps")

    recovered = MissionLifecycle(tmp_path / "missions").recover_incomplete()[0]

    assert recovered["current_state"] == "FAILED"
    assert recovered["recovery_decision"] == "fail_safely"
    assert recovered["failures"][-1]["type"] == "missing_runtime_checkpoint"


def test_checkpoint_evidence_is_preserved_after_restart(tmp_path):
    lifecycle, mission = lifecycle_mission(tmp_path, "evidence-restart")
    transition_to_executing(lifecycle, mission)
    mission["runtime_steps"] = [
        {"step_id": "step-01", "step_type": "file_read", "status": "pending"}
    ]
    lifecycle.checkpoint_before_step(mission, 0)
    lifecycle.checkpoint_after_step(
        mission,
        0,
        {
            "step_id": "step-01",
            "step_type": "file_read",
            "status": "completed",
            "verification": {"state": "VERIFIED", "capability_used": "file.read"},
            "proof": {"path": "/tmp/evidence", "exists": True},
        },
    )

    loaded = MissionLifecycle(tmp_path / "missions").load(mission["id"])

    assert loaded["evidence"][0]["verification_state"] == "VERIFIED"
    assert loaded["evidence"][0]["proof"]["exists"] is True
    assert loaded["resume_point"]["step_index"] == 1


def test_resume_skips_already_verified_runtime_step(tmp_path):
    runner = FakeRunner()
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router, command_runner=runner)
    runtime = MissionRuntime(
        memory_dir=tmp_path / "missions",
        model_router=router,
        runtime_dispatcher=dispatcher,
        recover_on_startup=False,
    )
    mission = runtime.create_mission("Recover repository inspection")
    runtime.decompose_mission(mission)
    runtime.mission_lifecycle.transition(
        mission,
        MissionState.RESOLVING_CAPABILITIES,
        next_action="resolve",
    )
    runtime.mission_lifecycle.transition(
        mission,
        MissionState.EXECUTING,
        next_action="resume judge",
    )
    mission["seat_plan"] = {}
    mission["runtime_steps"] = [
        {
            "step_id": "step-01",
            "step_type": "shell_command",
            "runtime": "safe_shell",
            "inputs": {"command": "git status"},
            "status": "completed",
            "output": {"stdout": "clean", "stderr": "", "exit_code": 0},
            "proof": {"command": "git status", "exit_code": 0, "stdout": "clean", "stderr": ""},
            "verification": {"state": "VERIFIED"},
        },
        {
            "step_id": "step-02",
            "step_type": "judge",
            "runtime": "openrouter",
            "inputs": {"prompt": "Verify saved evidence"},
            "status": "pending",
            "output": None,
            "proof": {},
        },
    ]
    runtime.mission_lifecycle.persist(mission)

    execution = runtime.execute_mission(mission, {})

    assert execution["ok"] is True
    assert runner.calls == []
    assert mission["runtime_steps"][0]["status"] == "completed"
    assert any(event["stage"] == "step.resumed.skip" for event in mission["progress_events"])


def test_command_center_api_routes_explicit_lifecycle_action():
    class Center:
        def __init__(self):
            self.calls = []

        def manage_mission(self, mission_id, action, payload):
            self.calls.append((mission_id, action, payload))
            return {"id": mission_id, "current_state": "PAUSED"}

    center = Center()
    response = mission_lifecycle_response(
        "mission-api",
        "pause",
        {"reason": "user requested pause"},
        command_center=center,
    )

    assert response["ok"] is True
    assert response["mission"]["current_state"] == "PAUSED"
    assert center.calls == [("mission-api", "pause", {"reason": "user requested pause"})]
