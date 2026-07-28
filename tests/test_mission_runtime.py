import json
from pathlib import Path

import pytest

from dashboard.server import mission_response
from fusiondesk.core import ExecutiveRouter, MissionRuntime, RuntimeDispatcher
from fusiondesk.core.model_router import ModelRouter


def runtime(tmp_path) -> MissionRuntime:
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(json.dumps({
        "planner": {"model_key": "claude-sonnet"},
        "researcher": {"model_key": "gemini-2.5-flash"},
        "builder": {"model_key": "gpt-5.6-luna"},
        "judge": {"model_key": "gpt-5.6-sol"},
    }))
    return MissionRuntime(memory_dir=tmp_path / "missions", seats_path=seats_path, execution_engine=FakeExecutionEngine())


def runtime_with_dispatcher(tmp_path) -> MissionRuntime:
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(json.dumps({
        "planner": {"model_key": "claude-sonnet"},
        "researcher": {"model_key": "gemini-2.5-flash"},
        "builder": {"model_key": "gpt-5.6-luna"},
        "judge": {"model_key": "gpt-5.6-sol"},
    }))
    execution_engine = FakeExecutionEngine()
    model_router = ModelRouter(execution_engine=execution_engine)
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=model_router)
    return MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=seats_path,
        execution_engine=execution_engine,
        model_router=model_router,
        runtime_dispatcher=dispatcher,
    )


class FakeSeatEngine:
    def __init__(self):
        self.calls = []

    def assign(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "task": kwargs["task"],
            "selected_skill": "business.offer_creation",
            "mode": "PANEL",
            "connectors": ["openrouter", "local_filesystem"],
            "seat_assignments": [
                {"seat": "planner", "model": "claude-sonnet", "reason": "planning"},
                {"seat": "builder", "model": "gpt-5.6-luna", "reason": "build"},
                {"seat": "judge", "model": "gpt-5.6-sol", "reason": "final judge"},
            ],
            "estimated_cost_tier": "balanced",
            "confidence": 0.91,
            "warnings": [],
        }


class FakeExecutionEngine:
    def __init__(self, fail_fable=False, soft_refuse_fable=False):
        self.calls = []
        self.fail_fable = fail_fable
        self.soft_refuse_fable = soft_refuse_fable

    def execute(self, *, task, plan, memory_context=None):
        self.calls.append({"task": task, "plan": plan, "memory_context": memory_context})
        if plan.get("strict_preferred_models"):
            attempts = []
            for model in plan.get("preferred_models", []):
                provider_model = {
                    "gpt-5.6-sol": "openai/gpt-5.6-sol",
                    "claude-opus-4.8": "anthropic/claude-opus-4.8",
                    "gemini-2.5-flash": "google/gemini-2.5-flash",
                    "deepseek-v4-flash": "deepseek/deepseek-v4-flash",
                    "gpt-4o-mini": "openai/gpt-4o-mini",
                    "gpt-5.6-luna": "openai/gpt-5.6-luna",
                    "gpt-5.6-terra": "openai/gpt-5.6-terra",
                    "claude-sonnet": "anthropic/claude-sonnet-5",
                }[model]
                if self.fail_fable and model == "claude-opus-4.8":
                    attempts.append({"connector": "openrouter", "model": provider_model, "ok": False})
                    continue
                attempts.append({"connector": "openrouter", "model": provider_model, "ok": True})
                if self.soft_refuse_fable and model == "claude-opus-4.8":
                    return {
                        "ok": True,
                        "message": "I can't assist with that arbitration.",
                        "answer": "I can't assist with that arbitration.",
                        "execution": {
                            "connector": "openrouter",
                            "model": provider_model,
                            "attempts": attempts,
                            "fallback_used": False,
                            "stop_reason": "refusal",
                        },
                    }
                return {
                    "ok": True,
                    "message": f"judge answer from {provider_model}",
                    "answer": f"judge answer from {provider_model}",
                    "execution": {
                        "connector": "openrouter",
                        "model": provider_model,
                        "attempts": attempts,
                        "fallback_used": len(attempts) > 1,
                    },
                }
        model = "openai/gpt-4o-mini"
        return {
            "ok": True,
            "message": f"draft answer from {model}",
            "answer": f"draft answer from {model}",
            "execution": {
                "connector": "openrouter",
                "model": model,
                "attempts": [{"connector": "openrouter", "model": model, "ok": True}],
                "fallback_used": False,
            },
        }


def test_mission_creation_has_required_shape(tmp_path):
    mission = runtime(tmp_path).create_mission("Build a FusionDesk mission center")

    assert mission["id"]
    assert mission["user_goal"] == "Build a FusionDesk mission center"
    assert mission["status"] == "created"
    assert mission["created_at"].endswith("Z")
    assert mission["tasks"] == []
    assert mission["assigned_seats"] == {}
    assert mission["workflow"] == []
    assert mission["seat_plan"] is None
    assert mission["execution"] is None
    assert mission["final_answer"] == ""
    assert mission["results"] == []
    assert mission["approvals_required"] is False
    assert mission["memory_path"] is None


def test_task_decomposition_routes_mission_work(tmp_path):
    engine = runtime(tmp_path)
    mission = engine.create_mission("Research markets, fix dashboard code, run TradeMaster, and automate reports")

    tasks = engine.decompose_mission(mission)
    seats = [task["seat"] for task in tasks]

    assert seats[0] == "planner"
    assert "researcher" in seats
    assert "builder" in seats
    assert "TradeMaster" in seats
    assert "Automation Lab" in seats


def test_trademaster_review_payload_executes_through_runtime_dispatcher(tmp_path):
    engine = runtime_with_dispatcher(tmp_path)
    payload = {
        "ticker": "IWM",
        "direction": "Bullish",
        "entry": "0.24",
        "exit": "0.40",
        "thesis": "Premium reload second retest",
        "notes": "Exited too early.",
    }

    mission = engine.run_mission_from_executive_command_center(f"TradeMaster review payload: {json.dumps(payload, sort_keys=True)}")
    proof = mission["proof"]
    review_path = Path(proof["output_file_path"])

    assert mission["status"] == "complete"
    assert mission["verification"]["state"] == "VERIFIED"
    assert mission["verified_response"]
    assert mission["requirements_validation"]["state"] == "VERIFIED"
    assert mission["mission_type"] == "trading"
    assert proof["runtime_dispatcher_used"] == "RuntimeDispatcher"
    assert proof["read_back_verified"] is True
    assert review_path.exists()
    assert review_path.read_text().startswith("# Trade Review Memory")
    assert "Ticker: IWM" in review_path.read_text()
    assert (tmp_path / "flint" / "memory" / "trading" / "stats.md").exists()
    assert (tmp_path / "flint" / "memory" / "trading" / "lessons" / "premium_reload_lessons.md").exists()
    assert any(step["step_type"] == "file_create" for step in mission["execution"]["runtime_steps"])


def test_seat_assignment_uses_existing_seat_registry(tmp_path):
    engine = runtime(tmp_path)
    mission = engine.create_mission("Implement dashboard code and review it")
    tasks = engine.decompose_mission(mission)

    assignments = engine.assign_tasks(tasks)
    by_seat = {task["seat"]: task["model_key"] for task in tasks}

    assert assignments["task-01"] == "planner"
    assert by_seat["planner"] == "claude-sonnet"
    assert by_seat["builder"] == "gpt-5.6-luna"
    assert by_seat["judge"] == "gpt-5.6-sol"


def test_memory_save_writes_real_mission_record(tmp_path):
    engine = runtime(tmp_path)
    mission = engine.run_mission_from_executive_command_center("Create an automation workflow for lead follow-up")
    saved = mission["memory_path"]

    data = json.loads(Path(saved).read_text())

    assert data["id"] == mission["id"]
    assert data["status"] == "complete"
    assert data["approvals_required"] is True
    assert data["tasks"]
    assert data["results"]
    assert "flint" not in saved


def test_mission_engine_calls_seat_assignment_and_execution(tmp_path):
    seat_engine = FakeSeatEngine()
    execution_engine = FakeExecutionEngine()
    engine = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=tmp_path / "seats.json",
        seat_engine=seat_engine,
        execution_engine=execution_engine,
    )

    mission = engine.run_mission_from_executive_command_center("Build a landing page for my daycare")

    assert mission["status"] == "complete"
    assert mission["mission_type"] == "business_development"
    assert mission["seat_plan"]["selected_skill"] == "business.offer_creation"
    assert mission["connectors"] == ["openrouter", "local_filesystem"]
    assert "FusionDesk mission proof" in mission["final_answer"]
    assert mission["proof"]["final_status"] == "complete"
    assert seat_engine.calls[0]["task"] == "Build a landing page for my daycare"
    assert len(execution_engine.calls) == 2
    assert execution_engine.calls[0]["task"] == "Build a landing page for my daycare"
    assert execution_engine.calls[1]["task"].startswith("Judge and finalize this mission: Build a landing page for my daycare")
    assert "Return only the finalized user-facing deliverable" in execution_engine.calls[1]["task"]
    assert execution_engine.calls[1]["plan"]["seat_assignments"] == [
        {
            "seat": "judge",
            "model": "claude-opus-4.8",
            "reason": "Judge candidate claude-opus-4.8 is from a different provider family than worker model openai/gpt-4o-mini.",
        }
    ]
    assert execution_engine.calls[1]["plan"]["preferred_models"] == [
        "claude-opus-4.8",
        "claude-sonnet",
        "gemini-2.5-flash",
        "deepseek-v4-flash",
    ]
    assert execution_engine.calls[1]["plan"]["strict_preferred_models"] is True
    assert mission["execution"]["judge_model_requested"] == "gpt-5.6-sol"
    assert mission["execution"]["draft_model_used"] == "openai/gpt-4o-mini"
    assert mission["execution"]["judge_model_used"] == "anthropic/claude-opus-4.8"
    assert mission["execution"]["judge_enabled"] is True
    assert mission["execution"]["judge_fallback_used"] is False
    assert mission["execution"]["judge_independent"] is True
    assert "independently from worker" in mission["execution"]["judge_independence_reason"]
    assert mission["proof"]["judge_model_used"] == "anthropic/claude-opus-4.8"
    assert mission["proof"]["memory_recall_found"] is True
    assert any("judge answer from anthropic/claude-opus-4.8" in task["output"] for task in mission["tasks"] if task["seat"] == "judge")
    assert Path(mission["memory_path"]).exists()


def test_mission_judge_falls_back_if_primary_independent_judge_fails(tmp_path):
    engine = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=tmp_path / "seats.json",
        seat_engine=FakeSeatEngine(),
        execution_engine=FakeExecutionEngine(fail_fable=True),
    )

    mission = engine.run_mission_from_executive_command_center("Build a landing page for my daycare")

    assert mission["status"] == "complete"
    assert "FusionDesk mission proof" in mission["final_answer"]
    assert mission["proof"]["judge_model_used"] == "anthropic/claude-sonnet-5"
    assert mission["execution"]["draft_model_used"] == "openai/gpt-4o-mini"
    assert mission["execution"]["judge_model_used"] == "anthropic/claude-sonnet-5"
    assert mission["execution"]["judge_enabled"] is True
    assert mission["execution"]["judge_fallback_used"] is True
    assert "Judge fallback used: anthropic/claude-sonnet-5" in mission["execution"]["warnings"]


def test_judge_policy_selects_an_independent_model_when_primary_matches_worker(tmp_path):
    engine = MissionRuntime(memory_dir=tmp_path / "missions", recover_on_startup=False)

    plan = engine._judge_plan(
        {"user_goal": "verify"},
        {"connectors": ["openrouter"], "warnings": []},
        "gpt-5.6-sol",
        worker_model="openai/gpt-5.6-luna",
    )

    assert plan["requested_model"] == "gpt-5.6-sol"
    assert plan["preferred_models"][0] == "claude-opus-4.8"
    assert plan["seat_assignments"][0]["model"] == "claude-opus-4.8"
    assert plan["selection_override_type"] == "policy_restriction"
    assert plan["judge_independent_candidate"] is True


def test_judge_plan_discloses_when_no_independent_model_is_available(tmp_path, monkeypatch):
    engine = MissionRuntime(memory_dir=tmp_path / "missions", recover_on_startup=False)

    monkeypatch.setattr(
        "fusiondesk.core.mission_runtime.resolve_executable_model",
        lambda model, **kwargs: "anthropic/claude-fable-5" if model in {"claude-fable-5", "anthropic/claude-fable-5"} else None,
    )
    plan = engine._judge_plan(
        {"user_goal": "verify"},
        {"connectors": ["openrouter"], "warnings": []},
        "claude-fable-5",
        worker_model="anthropic/claude-fable-5",
    )

    assert plan["judge_independent_candidate"] is False
    assert plan["seat_assignments"][0]["model"] == "claude-fable-5"
    assert plan["judge_independence_reason"] == "No independent eligible Judge model is available."


def test_mission_judge_falls_back_on_soft_refusal(tmp_path):
    execution_engine = FakeExecutionEngine(soft_refuse_fable=True)
    engine = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=tmp_path / "seats.json",
        seat_engine=FakeSeatEngine(),
        execution_engine=execution_engine,
    )

    mission = engine.run_mission_from_executive_command_center("Build a landing page for my daycare")

    assert mission["status"] == "complete"
    assert len(execution_engine.calls) == 3
    assert execution_engine.calls[1]["plan"]["preferred_models"][0] == "claude-opus-4.8"
    assert execution_engine.calls[2]["plan"]["preferred_models"][0] == "claude-sonnet"
    assert "claude-opus-4.8" not in execution_engine.calls[2]["plan"]["preferred_models"]
    assert "FusionDesk mission proof" in mission["final_answer"]
    assert mission["proof"]["judge_model_used"] == "anthropic/claude-sonnet-5"
    assert mission["execution"]["draft_model_used"] == "openai/gpt-4o-mini"
    assert mission["execution"]["judge_model_used"] == "anthropic/claude-sonnet-5"
    assert mission["execution"]["judge_enabled"] is True
    assert mission["execution"]["judge_fallback_used"] is True
    assert "Judge soft refusal detected from anthropic/claude-opus-4.8" in mission["execution"]["warnings"]
    assert "Judge fallback used: anthropic/claude-sonnet-5" in mission["execution"]["warnings"]


def test_mission_engine_marks_execution_failure_needs_review(tmp_path):
    class FailingExecutionEngine(FakeExecutionEngine):
        def execute(self, *, task, plan, memory_context=None):
            return {"ok": False, "message": "OpenRouter unavailable", "answer": "", "execution": {"attempts": []}}

    engine = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=tmp_path / "seats.json",
        seat_engine=FakeSeatEngine(),
        execution_engine=FailingExecutionEngine(),
    )

    mission = engine.run_mission_from_executive_command_center("Build a landing page for my daycare")

    assert mission["status"] == "needs_review"
    assert "FusionDesk mission proof" in mission["final_answer"]
    assert mission["proof"]["final_status"] == "needs_review"
    assert mission["proof"]["failed_steps"]
    assert Path(mission["memory_path"]).exists()


def test_mission_api_response_shape(tmp_path):
    result = mission_response(
        {"user_goal": "Analyze the local implementation summary"},
        runtime=runtime(tmp_path),
    )

    assert result["ok"] is True
    assert result["command"]["mission"]["id"] == result["mission"]["id"]
    mission = result["mission"]
    assert mission["id"]
    assert mission["status"] == "complete"
    assert mission["verification"]["state"] == "VERIFIED"
    assert mission["verified_response"]
    assert mission["requirements_validation"]["state"] == "VERIFIED"
    assert mission["memory_path"]
    assert isinstance(mission["tasks"], list)
    assert isinstance(mission["assigned_seats"], dict)
    assert isinstance(mission["results"], list)


def test_model_preflight_blocks_invalid_assignment_before_dispatch(tmp_path):
    seats_path = tmp_path / "seats.json"
    seats_path.write_text(
        json.dumps(
            {
                "planner": {"model_key": "missing-planner-model"},
                "researcher": {"model_key": "missing-research-model"},
                "builder": {"model_key": "missing-builder-model"},
                "judge": {"model_key": "gpt-5.6-sol"},
            }
        )
    )
    execution_engine = FakeExecutionEngine()
    engine = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=seats_path,
        execution_engine=execution_engine,
    )

    mission = engine.run_mission_from_executive_command_center("Draft a local implementation summary")

    assert mission["current_state"] == "FAILED"
    assert mission["execution"]["error"] == "MODEL_PREFLIGHT_FAILED"
    assert mission["proof"]["model_invoked"] is False
    assert execution_engine.calls == []


def test_job_application_document_workflow_compiles_verified_artifacts(tmp_path):
    engine = runtime(tmp_path)
    mission = {
        "id": "job-doc-proof",
        "user_goal": (
            "Research current remote healthcare roles and create a resume, professional profile, "
            "cover letter, and application tracker."
        ),
        "mission_requirements": {
            "required_capabilities": [
                "research.search",
                "model.reasoning",
                "filesystem.write",
                "filesystem.read",
                "verification.judge",
                "memory.write",
            ]
        },
    }

    steps = engine._build_runtime_steps(
        mission,
        {
            "seat_assignments": [
                {"seat": "builder", "model": "gpt-5.6-luna"},
                {"seat": "judge", "model": "gpt-5.6-sol"},
            ]
        },
    )

    assert steps[0]["step_type"] == "research_search"
    artifact_paths = [
        step["inputs"]["path"]
        for step in steps
        if step["step_type"] == "file_create"
    ]
    assert artifact_paths == [
        "dashboard/runtime/generated-documents/job-doc-proof/resume.md",
        "dashboard/runtime/generated-documents/job-doc-proof/professional-profile.md",
        "dashboard/runtime/generated-documents/job-doc-proof/cover-letter.md",
        "dashboard/runtime/generated-documents/job-doc-proof/application-tracker.csv",
    ]
    assert all("content" not in step["inputs"] for step in steps if step["step_type"] == "file_create")
    assert [step["step_type"] for step in steps].count("file_read") == 4
    assert steps[-2]["step_type"] == "judge"
    assert steps[-1]["step_type"] == "memory_save"


def test_development_mission_ignores_inherited_public_research_route(tmp_path):
    engine = runtime(tmp_path)
    mission = engine.create_mission("Implement feature X")
    mission["mission_requirements"] = {
        "required_capabilities": ["research.search", "model.generate", "judge.verify"]
    }
    engine.decompose_mission(mission)

    steps = engine._build_runtime_steps(mission, {})
    for step in steps:
        step["capability_id"] = engine.capability_resolver.capability_for_step(step)
    plan = engine.execution_planner.plan(mission, steps)

    assert plan.to_dict()["stage_names"] == [
        "repository.discovery",
        "planner",
        "coding",
        "testing",
        "judge",
    ]
    assert mission["mission_type"] == "development"
    assert "research.search" not in [step.get("capability_id") for step in steps]
    assert steps[0]["step_type"] == "repository_scan"
    assert steps[2]["inputs"]["operation"] == "coding.workspace.create"


@pytest.mark.parametrize(
    "goal",
    ["Implement feature X", "Build feature X", "Fix bug X", "Add feature X"],
)
def test_development_wording_compiles_complete_coding_strategy(tmp_path, goal):
    engine = runtime(tmp_path)
    mission = engine.create_mission(goal)
    engine.decompose_mission(mission)

    steps = engine._build_runtime_steps(mission, {})
    capabilities = [
        engine.capability_resolver.capability_for_step(step) for step in steps
    ]

    assert mission["mission_type"] == "development"
    assert capabilities == [
        "repository.analyze",
        "model.generate",
        "coding.workspace.create",
        "coding.patch.propose",
        "coding.patch.apply",
        "test.run",
        "judge.verify",
    ]


@pytest.mark.parametrize(
    "goal",
    ["Implement feature X", "Build feature X", "Fix bug X", "Add feature X"],
)
def test_development_wording_retains_required_coding_capabilities(goal):
    requirements = ExecutiveRouter().interpret(goal).mission_requirements

    assert requirements["required_capabilities"] == [
        "repository.analyze",
        "model.generate",
        "coding.workspace.create",
        "coding.patch.propose",
        "coding.patch.apply",
        "test.run",
        "judge.verify",
        "memory.retrieve",
        "memory.save",
    ]
    assert requirements["required_evidence_types"] == [
        "verification_contract_acceptance",
        "flint_persistence",
        "repository_source_evidence",
        "coding_patch_evidence",
        "test_execution_evidence",
    ]


def test_research_mission_uses_public_research_without_repository_discovery(tmp_path):
    engine = runtime(tmp_path)
    mission = engine.create_mission("Research Rust async runtimes")
    mission["mission_requirements"] = {
        "required_capabilities": ["research.search", "model.generate", "judge.verify"]
    }
    engine.decompose_mission(mission)

    steps = engine._build_runtime_steps(mission, {})
    for step in steps:
        step["capability_id"] = engine.capability_resolver.capability_for_step(step)
    plan = engine.execution_planner.plan(mission, steps)

    assert plan.to_dict()["stage_names"] == ["research.search", "analysis", "judge"]
    assert mission["mission_type"] == "research"
    assert steps[0]["step_type"] == "research_search"
    assert "repository.analyze" not in [step.get("capability_id") for step in steps]
    assert not any(step["step_type"] == "coding_operation" for step in steps)


def _development_contract(files, *, test_scope):
    return {
        "objective": "Apply the explicit bounded change.",
        "files": files,
        "expected_behavior": "The declared test command exits successfully.",
        "test": {
            "command": f".venv/bin/python3 -m pytest {test_scope[0]} -q",
            "target_scope": test_scope,
            "expected_exit_code": 0,
        },
    }


def _completed_planner_step(contract):
    return {
        "step_id": "step-02",
        "step_type": "model_call",
        "status": "completed",
        "output": json.dumps(contract),
        "verification": {"state": "VERIFIED"},
    }


def _bound_coding_step(engine, step_id, operation, inputs):
    step = engine._coding_runtime_step(step_id, operation, inputs)
    step["capability_id"] = engine.capability_resolver.capability_for_step(step)
    return step


def test_development_contract_without_explicit_files_fails_before_patch_proposal(tmp_path):
    engine = runtime_with_dispatcher(tmp_path)
    mission = {"id": "missing-files", "implementation_contract": None}
    planner = _completed_planner_step(
        _development_contract({}, test_scope=["tests/test_feature.py"])
    )
    proposal = _bound_coding_step(
        engine,
        "step-04",
        "coding.patch.propose",
        {"implementation_contract_from_step": "step-02"},
    )

    with pytest.raises(RuntimeError, match="failed closed"):
        engine._materialize_development_coding_inputs(
            mission,
            proposal,
            [planner],
        )

    assert "files" not in proposal["inputs"]
    assert proposal["status"] == "pending"


def test_valid_development_contract_reaches_patch_proposal_and_apply(tmp_path):
    (tmp_path / "source.py").write_text("value = 1\n")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_source.py").write_text(
        "from source import value\n\n\ndef test_value():\n    assert value == 2\n"
    )
    engine = runtime_with_dispatcher(tmp_path)
    mission = {"id": "valid-development"}
    planner = _completed_planner_step(
        _development_contract(
            {"source.py": "value = 2\n"},
            test_scope=["tests/test_source.py"],
        )
    )
    workspace = _bound_coding_step(
        engine,
        "step-03",
        "coding.workspace.create",
        {"implementation_contract_from_step": "step-02"},
    )
    proposal = _bound_coding_step(
        engine,
        "step-04",
        "coding.patch.propose",
        {"implementation_contract_from_step": "step-02"},
    )
    apply_step = _bound_coding_step(
        engine,
        "step-05",
        "coding.patch.apply",
        {"patch_id_from_step": "step-04"},
    )

    engine._materialize_development_coding_inputs(mission, workspace, [planner])
    workspace_result = engine.runtime_dispatcher.dispatch(
        workspace, mission=mission, seat_plan={}
    )
    engine._materialize_development_coding_inputs(
        mission, proposal, [planner, workspace_result]
    )
    proposal_result = engine.runtime_dispatcher.dispatch(
        proposal, mission=mission, seat_plan={}
    )
    apply_step["inputs"]["patch_id"] = proposal_result["output"]["patch"]["patch_id"]
    apply_step["inputs"].pop("patch_id_from_step")
    apply_result = engine.runtime_dispatcher.dispatch(
        apply_step, mission=mission, seat_plan={}
    )

    assert workspace_result["status"] == "completed"
    assert proposal_result["status"] == "completed"
    assert apply_result["status"] == "completed"
    assert apply_result["verification"]["state"] == "VERIFIED"
    assert (tmp_path / "source.py").read_text() == "value = 2\n"


def test_approval_required_development_pauses_before_patch_apply(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project]\nname = \"before\"\n")
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_project.py").write_text("def test_project():\n    assert True\n")
    engine = runtime_with_dispatcher(tmp_path)
    mission = {"id": "approval-development"}
    planner = _completed_planner_step(
        _development_contract(
            {"pyproject.toml": "[project]\nname = \"after\"\n"},
            test_scope=["tests/test_project.py"],
        )
    )
    workspace = _bound_coding_step(
        engine,
        "step-03",
        "coding.workspace.create",
        {"implementation_contract_from_step": "step-02"},
    )
    proposal = _bound_coding_step(
        engine,
        "step-04",
        "coding.patch.propose",
        {"implementation_contract_from_step": "step-02"},
    )
    apply_step = _bound_coding_step(
        engine,
        "step-05",
        "coding.patch.apply",
        {},
    )

    engine._materialize_development_coding_inputs(mission, workspace, [planner])
    workspace_result = engine.runtime_dispatcher.dispatch(
        workspace, mission=mission, seat_plan={}
    )
    engine._materialize_development_coding_inputs(
        mission, proposal, [planner, workspace_result]
    )
    proposal_result = engine.runtime_dispatcher.dispatch(
        proposal, mission=mission, seat_plan={}
    )
    apply_step["inputs"]["patch_id"] = proposal_result["output"]["patch"]["patch_id"]
    apply_result = engine.runtime_dispatcher.dispatch(
        apply_step, mission=mission, seat_plan={}
    )

    assert proposal_result["proof"]["approval_required"] is True
    assert apply_result["status"] == "waiting_for_approval"
    assert apply_result["proof"]["approval_required"] is True
    assert (tmp_path / "pyproject.toml").read_text() == '[project]\nname = "before"\n'


def test_mission_api_rejects_missing_goal(tmp_path):
    result = mission_response({}, runtime=runtime(tmp_path))

    assert result == {"ok": False, "message": "user_goal is required."}
