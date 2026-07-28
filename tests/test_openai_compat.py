import json
import subprocess

import pytest

from fusiondesk.core import ExecutiveCommandCenter, MissionRuntime, RuntimeDispatcher
from fusiondesk.core.model_router import ModelRouter
from fusiondesk.core.openai_compat import OpenAICompatibilityAPI, OpenAICompatibilityError


def completed_command(text="Verified repository summary."):
    return {
        "id": "exec-test",
        "status": "complete",
        "mission": {
            "id": "mission-test",
            "status": "complete",
            "current_state": "COMPLETED",
            "verified_response": text,
            "final_answer": text,
            "memory_path": "/tmp/mission-test.json",
            "verification_status": {"state": "VERIFIED"},
            "execution": {
                "draft_model_requested": "claude-sonnet",
                "draft_model_selected": "anthropic/claude-sonnet-5",
                "draft_model_used": "anthropic/claude-sonnet-5",
                "draft_provider": "openrouter",
                "draft_fallback_used": False,
                "attempts": [
                    {"token_usage": {"input": 12, "output": 8, "total": 20}},
                ],
            },
        },
    }


class FakeCommandCenter:
    def __init__(self, command=None):
        self.command = command or completed_command()
        self.calls = []
        self.management_calls = []

    def run_command(self, text, **kwargs):
        self.calls.append((text, kwargs))
        return self.command

    def manage_mission(self, mission_id, action, payload):
        self.management_calls.append((mission_id, action, payload))
        return {"id": mission_id, "status": "cancelled", "current_state": "CANCELLED"}


class RecordingExecutionEngine:
    def __init__(self):
        self.calls = []

    def execute(self, *, task, plan, memory_context=None):
        self.calls.append({"task": task, "plan": plan, "memory_context": memory_context})
        if "openrouter" not in plan.get("connectors", []):
            return {
                "ok": False,
                "message": "No executable model connector selected.",
                "answer": "",
                "execution": {"connector": None, "model": None, "attempts": []},
            }
        is_judge = bool(plan.get("strict_preferred_models"))
        model = "openai/gpt-5.6-sol" if is_judge else "anthropic/claude-sonnet-5"
        answer = (
            "FusionDesk is a verified executive orchestration repository."
            if is_judge
            else "Draft summary grounded in verified repository evidence."
        )
        return {
            "ok": True,
            "message": answer,
            "answer": answer,
            "execution": {
                "connector": "fixture_provider",
                "provider": "fixture_provider",
                "model": model,
                "actual_model": model,
                "selected_model": model,
                "attempts": [
                    {
                        "connector": "fixture_provider",
                        "model": model,
                        "actual_model": model,
                        "ok": True,
                        "token_usage": {"input": 20, "output": 8, "total": 28},
                    }
                ],
                "fallback_used": False,
            },
        }


def test_openai_models_exposes_only_fusiondesk_virtual_model():
    result = OpenAICompatibilityAPI(FakeCommandCenter()).models()

    assert result["object"] == "list"
    assert [item["id"] for item in result["data"]] == ["fusiondesk"]


def test_openai_chat_completion_routes_intent_to_executive_command_center():
    center = FakeCommandCenter()
    result = OpenAICompatibilityAPI(center).chat_completion(
        {
            "model": "fusiondesk",
            "messages": [{"role": "user", "content": "Summarize this repository."}],
        }
    )

    assert center.calls == [
        (
            "Summarize this repository.",
            {"source": "api", "expected_response_type": "detailed"},
        )
    ]
    assert result["choices"][0]["message"]["content"] == "Verified repository summary."
    assert result["fusiondesk"]["mission_id"] == "mission-test"
    assert result["fusiondesk"]["verification_state"] == "VERIFIED"
    assert result["usage"]["total_tokens"] == 20


def test_openai_stream_has_role_content_terminal_chunk_and_done_compatible_shape():
    chunks = list(
        OpenAICompatibilityAPI(FakeCommandCenter()).chat_completion_chunks(
            {
                "model": "fusiondesk",
                "stream": True,
                "messages": [{"role": "user", "content": "Summarize this repository."}],
            }
        )
    )

    assert chunks[0]["choices"][0]["delta"] == {"role": "assistant"}
    assert chunks[1]["choices"][0]["delta"]["content"] == "Verified repository summary."
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"
    assert chunks[-1]["fusiondesk"]["mission_id"] == "mission-test"


def test_openai_failure_does_not_return_unverified_text():
    command = completed_command("unverified text")
    command["status"] = "needs_review"
    command["mission"]["status"] = "failed"

    with pytest.raises(OpenAICompatibilityError) as caught:
        OpenAICompatibilityAPI(FakeCommandCenter(command)).chat_completion(
            {
                "model": "fusiondesk",
                "messages": [{"role": "user", "content": "Summarize this repository."}],
            }
        )

    assert caught.value.status_code == 502
    assert caught.value.code == "mission_not_verified"


def test_openai_cancel_uses_existing_mission_lifecycle():
    center = FakeCommandCenter()

    result = OpenAICompatibilityAPI(center).cancel_mission("mission-123", reason="Client disconnected.")

    assert result["cancelled"] is True
    assert center.management_calls == [
        (
            "mission-123",
            "cancel",
            {"reason": "Client disconnected.", "cancellation_type": "user"},
        )
    ]


def test_repository_summary_executes_complete_canonical_pipeline(tmp_path):
    (tmp_path / "README.md").write_text(
        "# Fixture Repository\n\nA small repository used to prove verified summary execution.\n"
    )
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    (source_dir / "main.py").write_text(
        "from .service import summarize_repository\n\n"
        "def main():\n"
        "    return summarize_repository('verified source')\n"
    )
    (source_dir / "service.py").write_text(
        "def summarize_repository(subject):\n"
        "    return {'subject': subject, 'verified': True}\n"
    )
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=must-not-enter-evidence\n")
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(
        json.dumps(
            {
                "planner": {"model_key": "claude-sonnet"},
                "researcher": {"model_key": "gemini-2.5-flash"},
                "builder": {"model_key": "gpt-5.6-luna"},
                "judge": {"model_key": "gpt-5.6-sol"},
            }
        )
    )

    def command_runner(args, **kwargs):
        if args == ["git", "rev-parse", "--show-toplevel"]:
            return subprocess.CompletedProcess(args, 0, f"{tmp_path}\n", "")
        if args == ["git", "status", "--short"]:
            return subprocess.CompletedProcess(args, 0, " M README.md\n", "")
        raise AssertionError(f"Unexpected command: {args}")

    execution_engine = RecordingExecutionEngine()
    model_router = ModelRouter(execution_engine=execution_engine)
    dispatcher = RuntimeDispatcher(
        root=tmp_path,
        model_router=model_router,
        command_runner=command_runner,
    )
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "missions",
        seats_path=seats_path,
        execution_engine=execution_engine,
        model_router=model_router,
        runtime_dispatcher=dispatcher,
        recover_on_startup=False,
    )
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "flint" / "executive",
        seats_path=seats_path,
    )

    completion = OpenAICompatibilityAPI(center).chat_completion(
        {
            "model": "fusiondesk",
            "messages": [{"role": "user", "content": "Summarize this repository."}],
        }
    )

    mission = center.get_command(completion["fusiondesk"]["command_id"])["mission"]
    steps = mission["execution"]["runtime_steps"]
    assert mission["status"] == "complete"
    assert mission["verification_status"]["state"] == "VERIFIED"
    assert "openrouter" in mission["seat_plan"]["connectors"]
    resolution_capabilities = {
        item["selected_capability"]
        for item in mission["capability_resolution"]["available_paths"]
    }
    assert "repository.analyze" in resolution_capabilities
    assert "file.read" not in resolution_capabilities
    assert [step["step_type"] for step in steps] == [
        "shell_command",
        "shell_command",
        "repository_scan",
        "model_call",
        "judge",
    ]
    assert all(step["status"] == "completed" for step in steps)
    repository_step = steps[2]
    source_chunks = repository_step["output"]["chunks"]
    assert repository_step["capability_id"] == "repository.analyze"
    assert repository_step["verification"]["state"] == "VERIFIED"
    assert any("summarize_repository" in chunk["content"] for chunk in source_chunks)
    assert all(chunk["path"] != ".env" for chunk in source_chunks)
    assert all(chunk["start_line"] <= chunk["end_line"] for chunk in source_chunks)
    assert repository_step["proof"]["source_content_included"] is True
    draft_call = execution_engine.calls[0]
    assert "Verified runtime evidence:" in draft_call["task"]
    assert "summarize_repository" in draft_call["task"]
    assert "src/service.py#L1-L2" in draft_call["task"]
    assert "must-not-enter-evidence" not in draft_call["task"]
    judge_call = execution_engine.calls[1]
    judge_context = json.dumps(judge_call["memory_context"], sort_keys=True)
    assert "repository_evidence" in judge_context
    assert "summarize_repository" in judge_context
    assert "must-not-enter-evidence" not in judge_context
    event_stages = [event["stage"] for event in mission["progress_events"]]
    assert "repository.scan.started" in event_stages
    assert "repository.source.read" in event_stages
    assert "repository.evidence.created" in event_stages
    assert "repository.scan.completed" in event_stages
    persisted = runtime.mission_lifecycle.load(mission["id"])
    assert persisted is not None
    persisted_repository_step = persisted["runtime_steps"][2]
    assert persisted_repository_step["output"]["manifest_sha256"] == repository_step["output"]["manifest_sha256"]
    assert persisted_repository_step["output"]["chunks"] == source_chunks
    assert completion["choices"][0]["message"]["content"].startswith("FusionDesk is a verified")
    assert completion["fusiondesk"]["memory_reference"]
