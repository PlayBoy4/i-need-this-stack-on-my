from __future__ import annotations

import json
from pathlib import Path

from dashboard.server import executive_plan_response, executive_plan_status
from fusiondesk.core import (
    CapabilityResolver,
    ExecutiveCommandCenter,
    ExecutivePlanner,
    ExecutiveRouter,
    ExecutiveView,
    FlintRetrieval,
    MissionRuntime,
    PresenceEngine,
    RuntimeDispatcher,
)


ROOT = Path(__file__).resolve().parents[1]


def access_row(
    capability_id: str,
    connector_id: str,
    runtime: str,
    *,
    state: str = "LIVE_AND_REACHABLE",
    missing: list[str] | None = None,
) -> dict:
    return {
        "capability_id": capability_id,
        "connector_id": connector_id,
        "registered": True,
        "wired": True,
        "configured": not missing,
        "reachable": state == "LIVE_AND_REACHABLE",
        "approval_required": False,
        "runtime": runtime,
        "state": state,
        "last_verified_at": "2026-07-15T22:00:00Z" if state == "LIVE_AND_REACHABLE" else None,
        "failure_reason": None if state == "LIVE_AND_REACHABLE" else f"{capability_id} is unavailable",
        "missing_environment_variables": missing or [],
        "setup_location": str(ROOT / ".env") if missing else None,
        "next_setup_action": "Configure through the approved secrets path." if missing else None,
        "restart_required": bool(missing),
    }


def live_rows() -> list[dict]:
    return [
        access_row("file.read", "local_filesystem", "filesystem:file_read"),
        access_row("model.generate", "openrouter", "openrouter:model_call"),
        access_row("judge.verify", "fusiondesk_runtime", "openrouter:judge"),
        access_row("memory.retrieve", "fusiondesk_runtime", "memory:retrieve"),
        access_row("memory.save", "fusiondesk_runtime", "memory:save"),
        access_row("repository.inspect", "fusiondesk_runtime", "filesystem:repository_inspect"),
    ]


class FakeRealityContextCollector:
    def __init__(self, rows):
        self.rows = rows

    def collect_capability_access(self, **kwargs):
        return {"generated_at": "2026-07-15T22:00:00Z", "capabilities": self.rows}


def planner(tmp_path: Path, rows: list[dict] | None = None) -> ExecutivePlanner:
    rows = rows if rows is not None else live_rows()
    dispatcher = RuntimeDispatcher(root=ROOT)
    resolver = CapabilityResolver(
        root=ROOT,
        runtime_dispatcher=dispatcher,
        access_report_provider=lambda **_: {"capabilities": rows},
    )
    return ExecutivePlanner(
        root=ROOT,
        memory_dir=tmp_path / "plans",
        capability_resolver=resolver,
        reality_context_collector=FakeRealityContextCollector(rows),
        flint_retrieval=FlintRetrieval(tmp_path / "flint"),
    )


def test_plan_creation_uses_executive_command_contract(tmp_path):
    active = planner(tmp_path)
    command, route = ExecutiveRouter().route("Analyze the local evidence")

    result = active.create_plan(command, route_decision=route)
    plan = result["plan"]

    assert plan["plan_id"].startswith("plan-")
    assert plan["command_id"] == command.command_id
    assert plan["goal"] == "Analyze the local evidence"
    assert plan["intent"] == "analyze"
    assert plan["required_capabilities"] == list(command.intent.required_capabilities)
    assert 0 < plan["confidence"] <= 0.9
    assert result["status"] == "PLANNED"
    assert not hasattr(active, "mission_runtime")


def test_planner_discovers_only_registered_capabilities(tmp_path):
    active = planner(tmp_path)
    result = active.plan_text("Analyze FusionDesk and recommend the next capability to build.")
    capability_office = result["offices"]["capability_office"]
    known = set(active.capability_resolver.catalog(
        reality_context={"capability_access": {"capabilities": live_rows()}}
    ))

    reported = {
        item["capability_id"]
        for item in [
            *capability_office["available_capabilities"],
            *capability_office["missing_capabilities"],
        ]
    }
    assert reported
    assert reported <= known
    assert "imaginary.execute" not in reported


def test_engineering_route_prioritizes_registered_code_capability(tmp_path):
    result = planner(tmp_path).plan_text(
        "Analyze FusionDesk and recommend the next capability to build."
    )

    primary_gap = result["plan"]["capability_gaps"][0]
    assert primary_gap["capability_id"] == "code.search"
    assert primary_gap["priority_reason"] == "Matches the engineering_ticket office route."
    assert "code.search" in result["recommendation"]["recommended_action"]


def test_research_and_office_projections_are_evidence_backed(tmp_path):
    result = planner(tmp_path).plan_text("Research FusionDesk capability gaps")

    research = result["offices"]["research_office"]
    engineering = result["offices"]["engineering_office"]
    executive = result["offices"]["executive_office"]

    assert research["research_questions"]
    assert "FusionDesk capability registry" in research["sources_needed"]
    assert engineering["validation_requirements"]
    assert executive["recommendation"] == result["recommendation"]
    assert result["plan"]["evidence"]
    assert result["decision"]["supporting_evidence"]
    assert result["recommendation"]["verification_required"] is True


def test_missing_credential_becomes_gap_not_live_capability(tmp_path):
    rows = [
        row
        for row in live_rows()
        if row["capability_id"] != "model.generate"
    ]
    rows.append(
        access_row(
            "model.generate",
            "openrouter",
            "openrouter:model_call",
            state="WIRED_BUT_MISSING_CREDENTIAL",
            missing=["OPENROUTER_API_KEY"],
        )
    )

    result = planner(tmp_path, rows).plan_text("Analyze local evidence")
    gaps = result["plan"]["capability_gaps"]
    model_gap = next(item for item in gaps if item["capability_id"] == "model.generate")

    assert model_gap["status"] == "MISSING_CREDENTIAL"
    assert model_gap["missing_credentials"] == ["OPENROUTER_API_KEY"]
    assert "approved credentials" in result["recommendation"]["recommended_action"]
    assert result["offices"]["capability_office"]["missing_capabilities"] == gaps


def test_planner_flint_record_remains_untrusted_until_verification(tmp_path):
    result = planner(tmp_path).plan_text("Analyze the implementation evidence")
    flint = result["flint_record"]

    assert Path(result["plan_path"]).exists()
    assert Path(flint["record_path"]).exists()
    assert flint["verification_state"] == "UNVERIFIABLE"
    assert flint["trusted"] is False
    saved = json.loads(Path(result["plan_path"]).read_text())
    assert saved["flint_record"]["record_id"] == flint["record_id"]


def test_executive_view_projects_plan_without_second_ui(tmp_path):
    result = planner(tmp_path).plan_text("Analyze the local implementation evidence")
    command = {"id": result["plan"]["command_id"], "executive_plan": result}

    view = ExecutiveView().build(command=command)

    assert view.executive_plan["plan_id"] == result["plan"]["plan_id"]
    assert view.planner_offices["research_office"]
    assert view.planner_recommendation == result["recommendation"]


def test_planner_presence_events_are_real_state_transitions():
    engine = PresenceEngine()

    started = engine.ingest_mission_event({"stage": "planner.started", "message": "Planning."})
    completed = engine.ingest_mission_event(
        {"stage": "planner.recommendation_created", "message": "Recommendation recorded."}
    )

    assert started.state == "planning"
    assert completed.state == "context_ready"


def test_plan_api_creates_and_reads_persisted_plan_without_mission(tmp_path):
    active = planner(tmp_path)
    created = executive_plan_response(
        {"command": "Analyze FusionDesk and recommend the next capability to build."},
        planner=active,
    )

    assert created["ok"] is True
    assert created["plan"]["plan_id"]
    assert created["plan"]["command_id"]
    assert created["recommendation"]
    assert created["evidence"] == created["plan"]["evidence"]
    assert "mission_id" not in created

    status = executive_plan_status(created["plan"]["plan_id"], planner=active)
    assert status["ok"] is True
    assert status["status"] == "PLANNED"
    assert status["recommendation"] == created["recommendation"]


def test_plan_api_rejects_missing_command(tmp_path):
    result = executive_plan_response({}, planner=planner(tmp_path))

    assert result == {"ok": False, "message": "command is required.", "status_code": 400}


class FakeExecutionEngine:
    def execute(self, *, task, plan, memory_context=None):
        is_judge = bool(plan.get("strict_preferred_models"))
        model = "anthropic/claude-opus-4.8" if is_judge else "openai/gpt-5.6-luna"
        answer = "verified planner integration"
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


def test_command_center_persists_plan_before_mission_execution(tmp_path):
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
        execution_engine=FakeExecutionEngine(),
    )
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "executive",
        seats_path=seats_path,
    )

    record = center.run_command("Analyze local implementation evidence")

    assert record["executive_plan"]["status"] == "PLANNED"
    assert record["mission"]["executive_command"]["executive_plan"]["plan"]["plan_id"]
    stages = [event["stage"] for event in record["mission"]["progress_events"]]
    assert stages.index("planner.started") < stages.index("execution.started")
