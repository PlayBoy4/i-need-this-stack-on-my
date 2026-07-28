from fusiondesk.core.execution_planner import ExecutionPlanner
from fusiondesk.core.executive_view import ExecutiveView
from fusiondesk.core.mission_runtime import MissionRuntime


def step(step_id, capability_id, step_type, runtime="runtime"):
    return {
        "step_id": step_id,
        "capability_id": capability_id,
        "step_type": step_type,
        "runtime": runtime,
        "status": "pending",
    }


def completed(stage, source):
    return {
        **source,
        "execution_stage_id": stage.stage_id,
        "execution_stage": stage.name,
        "status": "completed",
    }


def test_development_execution_plan_uses_repository_before_workers():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "repository.analyze", "repository_scan", "repository_analysis"),
        step("step-02", "model.generate", "model_call", "openrouter"),
        step("step-03", "coding.patch.apply", "coding_operation", "coding_runtime"),
        step("step-04", "test.run", "coding_operation", "bounded_test"),
        step("step-05", "judge.verify", "judge", "openrouter"),
    ]

    plan = planner.plan(
        {"mission_type": "development", "user_goal": "Implement feature X"},
        steps,
    )

    assert plan.mission_type == "DEVELOPMENT"
    assert plan.strategy == "Development"
    assert plan.to_dict()["stage_names"] == [
        "repository.discovery",
        "planner",
        "coding",
        "testing",
        "judge",
    ]
    assert "research.search" not in plan.to_dict()["stage_names"]
    assert planner.validate(plan, [completed(stage, source) for stage, source in zip(plan.stages, steps)], require_complete=True).ok


def test_development_rejects_research_before_repository():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "research.search", "research_search", "internet_intelligence"),
        step("step-02", "repository.analyze", "repository_scan", "repository_analysis"),
        step("step-03", "judge.verify", "judge", "openrouter"),
    ]
    plan = planner.plan(
        {"mission_type": "development", "user_goal": "Implement feature X"},
        steps,
    )

    validation = planner.validate(plan, ())

    assert not validation.ok
    assert validation.failures[0]["code"] == "DEVELOPMENT_RESEARCH_BEFORE_REPOSITORY"


def test_research_rejects_repository_discovery():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "repository.analyze", "repository_scan", "repository_analysis"),
        step("step-02", "research.search", "research_search", "internet_intelligence"),
    ]
    plan = planner.plan(
        {"mission_type": "research", "user_goal": "Research current market evidence"},
        steps,
    )

    validation = planner.validate(plan, ())

    assert not validation.ok
    assert validation.failures[0]["code"] == "RESEARCH_REPOSITORY_DISCOVERY_FORBIDDEN"


def test_document_research_requires_explicit_mission_capability():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "research.search", "research_search", "internet_intelligence"),
        step("step-02", "model.generate", "model_call", "openrouter"),
        step("step-03", "judge.verify", "judge", "openrouter"),
    ]
    mission = {
        "mission_type": "development",
        "user_goal": "Create a resume document",
        "mission_requirements": {"required_capabilities": ["model.generate", "judge.verify"]},
    }

    blocked = planner.plan(mission, steps)
    allowed = planner.plan(
        {
            **mission,
            "mission_requirements": {
                "required_capabilities": ["research.search", "model.generate", "judge.verify"]
            },
        },
        steps,
    )

    assert not planner.validate(blocked, ()).ok
    assert planner.validate(allowed, ()).ok


def test_automation_rejects_research_stage():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "research.search", "research_search", "internet_intelligence"),
        step("step-02", "judge.verify", "judge", "openrouter"),
    ]
    plan = planner.plan(
        {"mission_type": "automation", "user_goal": "Automate report delivery"},
        steps,
    )

    validation = planner.validate(plan, ())

    assert not validation.ok
    assert validation.failures[0]["code"] == "AUTOMATION_RESEARCH_FORBIDDEN"


def test_unplanned_and_out_of_order_stages_fail_closed():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "model.generate", "model_call", "openrouter"),
        step("step-02", "judge.verify", "judge", "openrouter"),
    ]
    plan = planner.plan(
        {"mission_type": "general", "user_goal": "Recommend a next action"},
        steps,
    )
    out_of_order = completed(plan.stages[1], steps[1])

    validation = planner.validate(plan, [out_of_order])

    assert not validation.ok
    assert validation.failures[0]["code"] == "EXECUTION_STAGE_ORDER_VIOLATION"


def test_validation_reports_completed_and_remaining_stage_ids():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "model.generate", "model_call", "openrouter"),
        step("step-02", "judge.verify", "judge", "openrouter"),
    ]
    plan = planner.plan(
        {"mission_type": "general", "user_goal": "Recommend a next action"},
        steps,
    )

    validation = planner.validate(plan, [completed(plan.stages[0], steps[0])])

    assert validation.ok
    assert validation.completed_stage_ids == (plan.stages[0].stage_id,)
    assert validation.remaining_stage_ids == (plan.stages[1].stage_id,)


def test_executive_view_projects_persisted_execution_plan():
    planner = ExecutionPlanner()
    steps = [
        step("step-01", "model.generate", "model_call", "openrouter"),
        step("step-02", "judge.verify", "judge", "openrouter"),
    ]
    plan = planner.plan(
        {"mission_type": "general", "user_goal": "Recommend a next action"},
        steps,
    )
    steps[0] = completed(plan.stages[0], steps[0])
    steps[1]["execution_stage_id"] = plan.stages[1].stage_id
    steps[1]["execution_stage"] = plan.stages[1].name

    executive = ExecutiveView().build(
        mission={
            "id": "mission-plan",
            "user_goal": "Recommend a next action",
            "current_state": "EXECUTING",
            "execution_plan": plan.to_dict(),
            "runtime_steps": steps,
            "progress_events": [],
        }
    ).to_dict()

    assert executive["execution_plan"]["source"] == "mission.execution_plan"
    assert executive["execution_plan"]["strategy"] == "General"
    assert executive["execution_plan"]["completed_stage_ids"] == [plan.stages[0].stage_id]
    assert executive["execution_plan"]["current_stage"]["stage_id"] == plan.stages[1].stage_id


def test_mission_runtime_does_not_dispatch_a_step_outside_plan_order(tmp_path, monkeypatch):
    runtime = MissionRuntime(
        memory_dir=tmp_path / "missions",
        seats_path=tmp_path / "seats.json",
        recover_on_startup=False,
    )
    mission = runtime.create_mission("Recommend a next action")
    steps = [
        {**step("step-01", "model.generate", "model_call", "openrouter"), "inputs": {}},
        {**step("step-02", "judge.verify", "judge", "openrouter"), "inputs": {}},
    ]
    plan = runtime.execution_planner.plan(
        {"mission_type": "general", "user_goal": mission["user_goal"]},
        steps,
    )
    for stage, runtime_step in zip(plan.stages, steps):
        runtime_step["execution_stage_id"] = stage.stage_id
        runtime_step["execution_stage"] = stage.name
    mission["mission_type"] = "general"
    mission["execution_plan"] = plan.to_dict()
    mission["runtime_steps"] = list(reversed(steps))
    mission["current_state"] = "EXECUTING"
    mission["status"] = "executing"
    runtime.mission_lifecycle.persist(mission)
    dispatched = []
    monkeypatch.setattr(
        runtime.runtime_dispatcher,
        "dispatch",
        lambda *args, **kwargs: dispatched.append((args, kwargs)),
    )

    result = runtime.execute_mission(mission, {})

    assert result["ok"] is False
    assert dispatched == []
    assert result["execution"]["error"] == "Execution pipeline violated planned strategy."
    assert any(
        event["stage"] == "execution.plan.failed"
        for event in mission["progress_events"]
    )
