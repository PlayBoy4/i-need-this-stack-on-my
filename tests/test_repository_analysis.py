import hashlib
import json
import subprocess

from fusiondesk.core import ExecutiveCommandCenter, MissionRuntime
from fusiondesk.core.model_router import ModelRouter
from fusiondesk.core.repository_analysis import RepositoryAnalyzer, RepositoryScanLimits
from fusiondesk.core.runtime_dispatcher import RuntimeDispatcher


def _fixture_repository(root):
    source = root / "src"
    source.mkdir()
    (source / "main.py").write_text(
        "from .worker import inspect_repository\n\n"
        "def main():\n"
        "    return inspect_repository()\n"
    )
    (source / "worker.py").write_text(
        "def inspect_repository():\n"
        "    return {'source_evidence': True}\n"
    )
    (root / "README.md").write_text("# Repository Analysis Fixture\n")
    (root / ".env").write_text("SECRET_TOKEN=excluded\n")
    excluded_phone = root / "phone" / "claude-screen-to-phone"
    excluded_phone.mkdir(parents=True)
    (excluded_phone / "secret.py").write_text("PHONE_SECRET = 'excluded'\n")


def test_repository_analyzer_reads_chunks_and_excludes_sensitive_paths(tmp_path):
    _fixture_repository(tmp_path)
    result = RepositoryAnalyzer(
        tmp_path,
        limits=RepositoryScanLimits(maximum_files=8, maximum_chunks=8),
    ).scan()

    assert result["files_read"]
    assert result["chunks"]
    assert any("inspect_repository" in chunk["content"] for chunk in result["chunks"])
    assert all(chunk["path"] != ".env" for chunk in result["chunks"])
    assert all("phone/claude-screen-to-phone" not in chunk["path"] for chunk in result["chunks"])
    for chunk in result["chunks"]:
        assert chunk["start_line"] <= chunk["end_line"]
        assert chunk["sha256"] == hashlib.sha256(chunk["content"].encode("utf-8")).hexdigest()
    assert [event["stage"] for event in result["events"]][0] == "repository.scan.started"
    assert [event["stage"] for event in result["events"]][-1] == "repository.scan.completed"


def test_runtime_dispatcher_verifies_repository_source_evidence(tmp_path):
    _fixture_repository(tmp_path)
    dispatcher = RuntimeDispatcher(root=tmp_path)
    step = {
        "step_id": "step-01",
        "step_type": "repository_scan",
        "capability_id": "repository.analyze",
        "runtime": "repository_analysis",
        "inputs": {"path": "."},
    }

    result = dispatcher.dispatch(step, mission={"id": "mission-repository"}, seat_plan={})

    assert result["status"] == "completed"
    assert result["verification"]["state"] == "VERIFIED"
    assert result["proof"]["source_content_included"] is True
    assert result["proof"]["chunk_hashes_recorded"] is True
    assert result["proof"]["line_ranges_recorded"] is True
    assert result["dispatch_trace"]["runtime_adapter_invoked"] == "repository_analysis:repository_scan"
    assert any(event["stage"] == "repository.evidence.created" for event in result["repository_events"])


class RecordingRepositoryEngine:
    def __init__(self):
        self.calls = []

    def execute(self, *, task, plan, memory_context=None):
        self.calls.append({"task": task, "plan": plan, "memory_context": memory_context})
        is_judge = bool(plan.get("strict_preferred_models"))
        model = "openai/gpt-5.6-sol" if is_judge else "anthropic/claude-sonnet-5"
        answer = (
            "Verified architecture summary citing src/worker.py lines 1-2."
            if is_judge
            else "Architecture draft citing src/worker.py lines 1-2."
        )
        return {
            "ok": True,
            "message": answer,
            "answer": answer,
            "execution": {
                "connector": "fixture_provider",
                "provider": "fixture_provider",
                "model": model,
                "selected_model": model,
                "actual_model": model,
                "fallback_used": False,
                "attempts": [
                    {
                        "connector": "fixture_provider",
                        "model": model,
                        "actual_model": model,
                        "ok": True,
                        "token_usage": {"input": 20, "output": 8, "total": 28},
                    }
                ],
            },
        }


def test_executive_repository_analysis_reaches_judge_and_durable_memory(tmp_path):
    _fixture_repository(tmp_path)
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
            return subprocess.CompletedProcess(args, 0, " M src/worker.py\n", "")
        raise AssertionError(f"Unexpected command: {args}")

    engine = RecordingRepositoryEngine()
    router = ModelRouter(execution_engine=engine)
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router, command_runner=command_runner)
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "missions",
        seats_path=seats_path,
        execution_engine=engine,
        model_router=router,
        runtime_dispatcher=dispatcher,
        recover_on_startup=False,
    )
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "flint" / "executive",
        seats_path=seats_path,
    )

    command = center.run_command(
        "Analyze this repository and produce a verified architecture summary with source citations."
    )
    mission = command["mission"]
    repository_step = next(
        step for step in mission["execution"]["runtime_steps"] if step["capability_id"] == "repository.analyze"
    )
    chunks = repository_step["output"]["chunks"]

    assert mission["status"] == "complete"
    assert mission["verification_status"]["state"] == "VERIFIED"
    assert repository_step["verification"]["state"] == "VERIFIED"
    assert any("inspect_repository" in chunk["content"] for chunk in chunks)
    assert "inspect_repository" in engine.calls[0]["task"]
    worker_evidence = json.loads(
        mission["execution"]["runtime_steps"][3]["inputs"]["memory_context"]["verified_runtime_evidence"]
    )
    repository_context = next(
        item for item in worker_evidence if item["capability_id"] == "repository.analyze"
    )
    assert repository_context["output"]["context_chunks_omitted"] == 0
    assert repository_context["output"]["context_chunks_included"] == len(chunks)
    judge_context = json.dumps(engine.calls[1]["memory_context"], sort_keys=True)
    assert "repository_evidence" in judge_context
    assert "inspect_repository" in judge_context
    assert "SECRET_TOKEN" not in engine.calls[0]["task"]
    assert "SECRET_TOKEN" not in judge_context
    event_stages = {event["stage"] for event in mission["progress_events"]}
    assert {
        "mission.classified",
        "execution.plan.started",
        "execution.plan.created",
        "execution.stage.started",
        "execution.stage.completed",
        "execution.plan.completed",
        "repository.scan.started",
        "repository.source.read",
        "repository.evidence.created",
        "repository.scan.completed",
    }.issubset(event_stages)
    assert mission["execution_plan"]["strategy"] == "Local Workflow"
    assert mission["execution_plan"]["stage_names"][:2] == [
        "repository.discovery",
        "planner",
    ]
    assert "research.search" not in mission["execution_plan"]["stage_names"]
    assert mission["execution_plan_validation"]["ok"] is True
    planned_stage_ids = {
        stage["stage_id"] for stage in mission["execution_plan"]["stages"]
    }
    assert {
        step["execution_stage_id"] for step in mission["execution"]["runtime_steps"]
    } == planned_stage_ids
    persisted = runtime.mission_lifecycle.load(mission["id"])
    assert persisted is not None
    persisted_step = next(
        step for step in persisted["runtime_steps"] if step["capability_id"] == "repository.analyze"
    )
    assert persisted_step["output"]["chunks"] == chunks
