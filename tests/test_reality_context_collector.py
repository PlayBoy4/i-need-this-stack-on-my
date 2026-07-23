import json
import subprocess
from pathlib import Path

from fusiondesk.core import ExecutiveCommandCenter, MissionRuntime
from fusiondesk.core.reality_context import (
    RealityContextCollector,
    build_reality_audit_prompt,
    is_reality_context_command,
    redact_secrets,
)


class FakeCollector:
    def __init__(self):
        self.calls = []
        self.capability_calls = []

    def collect(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "collector": "FakeCollector",
            "context_collected_at": "2026-07-11T00:00:00Z",
            "collector_failures": [],
            "repository": {
                "repo_root": "/tmp/fusiondesk-test",
                "origin": "https://github.com/PlayBoy4/i-need-this-stack-on-my.git",
                "branch": "main",
                "head": "abc123",
                "status_short": "?? fusiondesk/core/runtime_dispatcher.py\n?? fusiondesk/core/reality_context.py",
                "relevant_changes": [
                    {"raw": "?? fusiondesk/core/runtime_dispatcher.py", "status": "??", "path": "fusiondesk/core/runtime_dispatcher.py"},
                    {"raw": "?? fusiondesk/core/reality_context.py", "status": "??", "path": "fusiondesk/core/reality_context.py"},
                ],
                "approved_exclusions": [],
                "unapproved_changes": [
                    {"raw": "?? fusiondesk/core/runtime_dispatcher.py", "status": "??", "path": "fusiondesk/core/runtime_dispatcher.py"},
                    {"raw": "?? fusiondesk/core/reality_context.py", "status": "??", "path": "fusiondesk/core/reality_context.py"},
                ],
                "exclusion_errors": [],
            },
            "runtime_components": {
                "executive_command_center": {"status": "available", "class": "ExecutiveCommandCenter"},
                "mission_runtime": {"status": "available", "class": "MissionRuntime"},
                "runtime_dispatcher": {"status": "available", "class": "RuntimeDispatcher"},
                "memory_adapter": {"status": "configured", "exists": True, "path": "/tmp/fusiondesk-test/flint/memory/missions"},
            },
            "execution_graph": {"normal_command_route": ["ExecutiveCommandCenter", "MissionRuntime", "RuntimeDispatcher"]},
            "validation_state": {
                "pytest": {"status": "unknown", "reason": "not persisted"},
                "registry_validation": {"status": "unknown", "reason": "not persisted"},
            },
        }

    def collect_capability_access(self, **kwargs):
        self.capability_calls.append(kwargs)
        return {
            "generated_at": "2026-07-11T00:00:00Z",
            "capabilities": [
                {
                    "capability_id": "model.generate",
                    "registered": True,
                    "wired": True,
                    "configured": True,
                    "reachable": True,
                    "approval_required": False,
                    "runtime": "openrouter:model_call",
                    "state": "LIVE_AND_REACHABLE",
                    "last_verified_at": "2026-07-11T00:00:00Z",
                    "failure_reason": None,
                }
            ],
        }


class FakeExecutionEngine:
    def __init__(self):
        self.calls = []

    def execute(self, *, task, plan, memory_context=None):
        self.calls.append({"task": task, "plan": plan, "memory_context": memory_context})
        is_judge = plan.get("strict_preferred_models")
        model = "anthropic/claude-opus-4.8" if is_judge else "openai/gpt-5.6-luna"
        answer = (
            "audit_status: FACT grounded\n"
            "repository: FACT /tmp/fusiondesk-test\n"
            "runtime_components: FACT RuntimeDispatcher available\n"
            "execution_path: FACT ExecutiveCommandCenter -> MissionRuntime -> RuntimeDispatcher\n"
            "evidence: FACT context_collected_at=2026-07-11T00:00:00Z\n"
            "failures: UNKNOWN none supplied\n"
            "bypasses: FACT diagnostics only\n"
            "proposed_next_repair: INFERENCE none\n"
            "validation_plan: FACT run pytest\n"
            "confidence: FACT medium\n"
            "context_collected_at: FACT 2026-07-11T00:00:00Z"
        )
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


def _runtime(tmp_path) -> MissionRuntime:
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
    return MissionRuntime(memory_dir=tmp_path / "missions", seats_path=seats_path, execution_engine=FakeExecutionEngine())


def _center(tmp_path, collector):
    return ExecutiveCommandCenter(
        mission_runtime=_runtime(tmp_path),
        memory_dir=tmp_path / "executive",
        seats_path=tmp_path / "seats.json",
        reality_context_collector=collector,
    )


def test_self_audit_commands_trigger_reality_context(tmp_path):
    collector = FakeCollector()
    center = _center(tmp_path, collector)

    command = center.run_command("FusionDesk, audit your current execution pipeline")

    assert len(collector.calls) == 1
    assert any(step["stage"] == "reality_context" for step in command["loop"])
    assert command["mission"]["reality_context"]["collector"] == "FakeCollector"


def test_normal_command_collects_capability_context_without_full_engineering_audit(tmp_path):
    collector = FakeCollector()
    center = _center(tmp_path, collector)

    command = center.run_command("Write a short welcome note")

    assert collector.calls == []
    assert len(collector.capability_calls) == 1
    assert any(step["stage"] == "reality_context" for step in command["loop"])
    assert command["mission"]["reality_context"]["collector"] == "RealityContextCollector.capability_access"
    assert command["mission"]["reality_context_is_audit"] is False


def test_reality_context_reaches_model_prompt(tmp_path):
    collector = FakeCollector()
    runtime = _runtime(tmp_path)
    center = ExecutiveCommandCenter(
        mission_runtime=runtime,
        memory_dir=tmp_path / "executive",
        seats_path=tmp_path / "seats.json",
        reality_context_collector=collector,
    )

    center.run_command("FusionDesk, audit your current execution pipeline")

    first_call = runtime.execution_engine.calls[0]
    assert "Reality Context" in first_call["task"]
    assert "FACT, INFERENCE, and UNKNOWN" in first_call["task"]
    assert "FakeCollector" in first_call["task"]
    assert "I can't perform internal audits" not in first_call["task"]


def test_generic_self_inspection_refusal_instruction_is_replaced_by_grounded_contract():
    prompt = build_reality_audit_prompt(
        "FusionDesk, audit yourself.",
        {"context_collected_at": "2026-07-11T00:00:00Z", "repository": {"repo_root": "/tmp/demo"}},
    )

    assert "Do not answer with a generic self-inspection refusal" in prompt
    assert "audit_status" in prompt
    assert "FACT, INFERENCE, and UNKNOWN" in prompt


def test_repo_identity_is_collected_from_git_not_hardcoded(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "remote", "add", "origin", "https://example.com/demo.git"], cwd=tmp_path, check=True)
    (tmp_path / "demo.txt").write_text("demo")

    context = RealityContextCollector(root=tmp_path, timeout_seconds=2).collect()

    assert context["repository"]["repo_root"] == str(tmp_path)
    assert context["repository"]["origin"] == "https://example.com/demo.git"
    assert "demo.txt" in str(context["repository"]["status_short"])


def test_secrets_are_redacted():
    redacted = redact_secrets(
        {
            "OPENROUTER_API_KEY": "sk-or-secret-value",
            "nested": {"authorization": "Bearer abc.def.ghi"},
            "remote": "https://token123@example.com/repo.git",
        }
    )

    assert redacted["OPENROUTER_API_KEY"] == "[REDACTED]"
    assert redacted["nested"]["authorization"] == "[REDACTED]"
    assert redacted["remote"] == "https://[REDACTED]@example.com/repo.git"


def test_collector_failures_are_structured_and_timeouts_are_bounded(tmp_path):
    seen_timeouts = []

    def runner(args, **kwargs):
        seen_timeouts.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(args, kwargs.get("timeout"))

    context = RealityContextCollector(root=tmp_path, timeout_seconds=0.01, command_runner=runner).collect()

    assert seen_timeouts
    assert all(timeout == 0.01 for timeout in seen_timeouts)
    assert context["collector_failures"]
    assert any(failure["error_type"] == "timeout" for failure in context["collector_failures"])


def test_reality_context_collection_is_read_only(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True, text=True)
    (tmp_path / "before.txt").write_text("before")
    before = subprocess.run(["git", "status", "--short"], cwd=tmp_path, check=True, capture_output=True, text=True).stdout

    RealityContextCollector(root=tmp_path, timeout_seconds=2).collect()

    after = subprocess.run(["git", "status", "--short"], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    assert after == before
    assert sorted(path.name for path in Path(tmp_path).iterdir()) == [".git", "before.txt"]


def test_self_audit_detector_is_scoped():
    assert is_reality_context_command("FusionDesk, audit your current execution pipeline")
    assert is_reality_context_command("Why can FusionDesk not complete a filesystem task?")
    assert is_reality_context_command("FusionDesk, audit your current engineering state and identify the exact highest-priority blocker.")
    assert not is_reality_context_command("Write a welcome note")


def test_self_improvement_generates_approval_gated_ticket_without_repair(tmp_path):
    collector = FakeCollector()
    center = _center(tmp_path, collector)

    command = center.run_command(
        "FusionDesk, audit your current engineering state and identify the exact highest-priority blocker preventing reliable real-world execution. Do not change anything."
    )
    mission = command["mission"]
    ticket = json.loads(mission["final_answer"])

    assert mission["mission_type"] == "SELF_IMPROVEMENT"
    assert mission["approvals_required"] is True
    assert ticket["mission_id"] == mission["id"]
    assert ticket["current_stage"] == "STOP_AFTER_TICKET_GENERATION"
    assert ticket["current_stage_gate"] == "STAGE_GATE_3_SELF_IMPROVEMENT"
    assert ticket["engineering_state"]["automatic_repair"] is False
    assert ticket["engineering_state"]["approval_required"] is True
    assert "fusiondesk/core/runtime_dispatcher.py" in ticket["affected_files"]
    assert "fusiondesk/core/reality_context.py" in ticket["affected_files"]
    assert ticket["FACT"]["repo_root"] == "/tmp/fusiondesk-test"
    assert ticket["INFERENCE"]["approval_gate"]
    assert ticket["UNKNOWN"]["pytest"] == "not persisted"
    assert {step["step_type"] for step in mission["execution"]["runtime_steps"]} == {"model_call", "judge"}
    assert all(step["step_type"] not in {"file_create", "file_update", "shell_command"} for step in mission["execution"]["runtime_steps"])
