import json
import subprocess
from pathlib import Path

from dashboard.server import executive_command_response
from fusiondesk.core import ExecutiveCommandCenter, MissionRuntime, RuntimeDispatcher
from fusiondesk.core.model_router import ModelRouter
from fusiondesk.core.reality_context import capability_access_report


class RecordingExecutionEngine:
    def __init__(self):
        self.calls = []

    def execute(self, *, task, plan, memory_context=None):
        self.calls.append({"task": task, "plan": plan, "memory_context": memory_context})
        is_judge = bool(plan.get("strict_preferred_models"))
        model = "anthropic/claude-fable-5" if is_judge else "openai/gpt-4o-mini"
        answer = "Judge verified the runtime evidence." if is_judge else "Draft completed."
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


class RecordingRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(list(args))
        return subprocess.CompletedProcess(args=args, returncode=0, stdout=f"ran: {' '.join(args)}\n", stderr="")


def command_center(tmp_path, *, command_runner=None):
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(
        json.dumps(
            {
                "planner": {"model_key": "gpt-4.1-mini"},
                "researcher": {"model_key": "gemini-2.5-flash"},
                "builder": {"model_key": "gpt-4.1"},
                "judge": {"model_key": "claude-fable-5"},
            }
        )
    )
    engine = RecordingExecutionEngine()
    router = ModelRouter(execution_engine=engine)
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router, command_runner=command_runner)
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "memory" / "missions",
        seats_path=seats_path,
        execution_engine=engine,
        model_router=router,
        runtime_dispatcher=dispatcher,
    )
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "flint" / "memory" / "executive",
        seats_path=seats_path,
    )
    return center, engine, dispatcher


def test_ui_command_reaches_executive_capability_resolution_and_dispatcher(tmp_path):
    center, engine, _ = command_center(tmp_path)

    response = executive_command_response(
        {"user_goal": "Create a file for FusionDesk execution proof, read it back, calculate SHA-256, save result to Flint memory, and recall memory."},
        command_center=center,
    )

    command = response["command"]
    mission = command["mission"]
    assert response["ok"] is True
    assert [row["stage"] for row in command["loop"]][2] == "reality_context"
    assert mission["capability_resolution"]["selected_skill"]
    assert mission["proof"]["runtime_dispatcher_used"] == "RuntimeDispatcher"
    assert [step["step_type"] for step in mission["execution"]["runtime_steps"]] == [
        "file_create",
        "file_read",
        "memory_save",
        "memory_recall",
        "judge",
    ]
    assert engine.calls[-1]["plan"]["strict_preferred_models"] is True


def test_filesystem_memory_and_judge_proof_are_real(tmp_path):
    center, _, _ = command_center(tmp_path)

    command = center.run_command(
        "Create a file for FusionDesk execution proof, read it back, calculate SHA-256, save result to Flint memory, and recall memory."
    )
    mission = command["mission"]
    artifact = Path(mission["proof"]["output_file_path"])

    assert command["status"] == "complete"
    assert artifact.read_text() == "FusionDesk execution proof."
    assert len(mission["proof"]["sha256"]) == 64
    assert mission["proof"]["read_back_verified"] is True
    assert mission["proof"]["runtime_memory_save"]["memory_saved"] is True
    assert mission["proof"]["runtime_memory_recall"]["memory_recalled"] is True
    assert mission["proof"]["memory_recall_found"] is True
    assert mission["proof"]["judge_model_used"] == "anthropic/claude-fable-5"


def test_safe_shell_proof_resolves_exact_read_only_commands(tmp_path):
    runner = RecordingRunner()
    center, _, _ = command_center(tmp_path, command_runner=runner)

    command = center.run_command("Run safe shell proof: pwd; git rev-parse --show-toplevel; git status --short")

    assert command["status"] == "complete"
    assert runner.calls == [
        ["pwd"],
        ["git", "rev-parse", "--show-toplevel"],
        ["git", "status", "--short"],
    ]
    shell_steps = [step for step in command["mission"]["execution"]["runtime_steps"] if step["step_type"] == "shell_command"]
    assert all(step["status"] == "completed" for step in shell_steps)


def test_protected_execution_stops_at_approval_gate(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)
    protected = {
        "step_id": "step-protected",
        "step_type": "shell_command",
        "assigned_seat": "builder",
        "runtime": "safe_shell",
        "inputs": {"command": "git push origin main"},
        "timeout": 5,
        "approval_required": False,
    }

    result = dispatcher.dispatch(protected, mission={"user_goal": "Push the branch"}, seat_plan={})

    assert result["status"] == "waiting_for_approval"
    assert result["proof"]["approval_type"] == "git_write"
    assert result["output"] is None


def test_capability_access_reports_live_unavailable_and_setup_action_without_secret_leakage():
    root = Path(__file__).resolve().parents[1]
    dispatcher = RuntimeDispatcher(root=root)
    secret = "sk-or-test-secret-value-that-must-not-leak"

    report = capability_access_report(
        root=root,
        runtime_dispatcher=dispatcher,
        environment={"OPENROUTER_API_KEY": secret},
    )
    rows = {(row["connector_id"], row["capability_id"]): row for row in report["capabilities"]}

    assert rows[("local_filesystem", "file.read")]["state"] == "LIVE_AND_REACHABLE"
    assert rows[("agent_reach", "web.search")]["state"] == "REGISTERED_BUT_NOT_WIRED"
    assert rows[("agent_reach", "web.search")]["missing_environment_variables"] == ["AGENT_REACH_API_KEY"]
    assert "credentials alone will not enable it" in rows[("agent_reach", "web.search")]["next_setup_action"]
    assert rows[("social_instagram", "social.publish")]["state"] == "PLACEHOLDER"
    assert secret not in json.dumps(report)


def test_unavailable_external_research_returns_setup_truth_instead_of_fake_success(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    center, engine, _ = command_center(tmp_path)

    command = center.run_command("Find clients using online sources")
    mission = command["mission"]
    step = mission["execution"]["runtime_steps"][0]
    unavailable = next(
        item
        for item in mission["capability_resolution"]["unavailable_capabilities"]
        if item.get("requested_capability") == "research.search"
    )
    research_contract = unavailable["candidates"][0]

    assert command["status"] == "needs_review"
    assert mission["status"] == "needs_review"
    assert step["step_type"] == "capability_unavailable"
    assert step["status"] == "failed"
    assert research_contract["connector_id"] == "openrouter_web_search"
    assert research_contract["registry_state"] == "WIRED_BUT_MISSING_CREDENTIAL"
    assert research_contract["status"] == "MISSING_CREDENTIAL"
    assert research_contract["missing_credentials"] == ["OPENROUTER_API_KEY"]
    assert engine.calls == []


def test_presence_events_cover_real_execution_lifecycle(tmp_path):
    center, _, _ = command_center(tmp_path)

    mission = center.run_command("List the files in the current FusionDesk repository.")["mission"]
    stages = [event["stage"] for event in mission["progress_events"]]

    assert {
        "command.received",
        "capability.resolving",
        "capability.selected",
        "execution.started",
        "execution.completed",
        "judge.running",
        "memory.saved",
        "response.ready",
    } <= set(stages)
    assert stages.index("capability.resolving") < stages.index("execution.started")
    assert stages.index("judge.running") < stages.index("response.ready")


def test_command_center_frontend_has_one_execution_submission_path():
    html = Path("dashboard/static/index.html").read_text()
    app = Path("dashboard/static/app.js").read_text()

    assert html.count('id="executiveForm"') == 1
    assert 'id="missionForm"' not in html
    assert 'api("/api/executive/commands"' in app
    assert 'id="capabilityAccess"' in html
