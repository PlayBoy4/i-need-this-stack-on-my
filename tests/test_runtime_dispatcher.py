import subprocess

from fusiondesk.core import MissionRuntime, RuntimeDispatcher


class FakeRunner:
    def __init__(self):
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append({"args": args, "kwargs": kwargs})
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="ok\n", stderr="")


class TimeoutRunner:
    def __call__(self, args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args, timeout=kwargs.get("timeout"))


class FakeModelRouter:
    def __init__(self, fail_first=False):
        self.calls = []
        self.fail_first = fail_first

    def route(self, *, task, seat_plan, memory_context=None):
        self.calls.append({"task": task, "seat_plan": seat_plan, "memory_context": memory_context})
        is_judge = seat_plan.get("strict_preferred_models")
        model = "anthropic/claude-fable-5" if is_judge else "openai/gpt-4o-mini"
        attempts = [{"connector": "openrouter", "model": model, "ok": True}]
        return {
            "ok": True,
            "message": f"{'judge' if is_judge else 'draft'}: {task}",
            "answer": f"{'judge' if is_judge else 'draft'}: {task}",
            "execution": {"connector": "openrouter", "model": model, "attempts": attempts, "fallback_used": False},
        }


class FailingModelRouter:
    def route(self, *, task, seat_plan, memory_context=None):
        return {
            "ok": False,
            "message": "model runtime unavailable",
            "answer": "",
            "execution": {"connector": "openrouter", "model": None, "attempts": [], "fallback_used": False},
        }


def step(step_type, inputs, timeout=5):
    return {
        "step_id": "step-01",
        "step_type": step_type,
        "assigned_seat": "builder",
        "runtime": "filesystem",
        "inputs": inputs,
        "timeout": timeout,
        "approval_required": False,
        "status": "pending",
        "output": None,
        "error": None,
        "proof": {},
    }


def test_filesystem_create_read_and_sha256_are_real(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)

    created = dispatcher.dispatch(step("file_create", {"path": "proof.md", "content": "real proof"}), mission={}, seat_plan={})
    read = dispatcher.dispatch(step("file_read", {"path": "proof.md"}), mission={}, seat_plan={})

    assert created["status"] == "completed"
    assert created["proof"]["exists"] is True
    assert len(created["proof"]["sha256"]) == 64
    assert read["output"]["content"] == "real proof"
    assert read["proof"]["sha256"] == created["proof"]["sha256"]
    assert read["dispatch_trace"]["requested_capability_or_intent"] == "file.read"
    assert read["dispatch_trace"]["selected_capability"] == "file.read"
    assert read["dispatch_trace"]["runtime_adapter_invoked"] == "filesystem:file_read"
    assert read["proof"]["dispatch_trace"] == read["dispatch_trace"]


def test_dispatch_preserves_resolver_candidates_rejections_and_adapter(tmp_path):
    (tmp_path / "proof.txt").write_text("verified")
    dispatcher = RuntimeDispatcher(root=tmp_path)
    read_step = step("file_read", {"path": "proof.txt"})
    read_step.update(
        {
            "requested_capability_id": "repo.read",
            "capability_id": "file.read",
            "capability_contract": {
                "capability_id": "file.read",
                "status": "LIVE",
                "runtime": "filesystem",
                "adapter": "file_read",
            },
            "capability_selection_trace": {
                "requested_capability_or_intent": "repo.read",
                "requirement_id": "repository_read",
                "requirement_name": "Repository read",
                "decision_policy": "declared_candidate_order_first_executable",
                "candidate_capabilities": [
                    {
                        "capability_id": "repo.read",
                        "order": 0,
                        "status": "MISSING_ADAPTER",
                        "runtime": None,
                        "adapter": None,
                        "considered": True,
                        "executable": False,
                        "selected": False,
                        "selection_rationale": None,
                        "rejection_reason": "No runtime adapter is wired.",
                    },
                    {
                        "capability_id": "file.read",
                        "order": 1,
                        "status": "LIVE",
                        "runtime": "filesystem",
                        "adapter": "file_read",
                        "considered": True,
                        "executable": True,
                        "selected": True,
                        "selection_rationale": "First executable capability in declared candidate order.",
                        "rejection_reason": None,
                    },
                ],
                "selected_capability": "file.read",
                "selection_rationale": "Selected the first executable capability in declared candidate order.",
            },
        }
    )

    result = dispatcher.dispatch(read_step, mission={}, seat_plan={})
    trace = result["dispatch_trace"]

    assert result["status"] == "completed"
    assert trace["requested_capability_or_intent"] == "repo.read"
    assert [item["capability_id"] for item in trace["candidate_capabilities"]] == ["repo.read", "file.read"]
    assert trace["candidate_capabilities"][0]["rejection_reason"] == "No runtime adapter is wired."
    assert trace["selected_capability"] == "file.read"
    assert trace["runtime_adapter_invoked"] == "filesystem:file_read"


def test_dispatch_records_no_adapter_invocation_when_contract_is_rejected(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)
    read_step = step("file_read", {"path": "proof.txt"})
    read_step.update(
        {
            "capability_id": "file.read",
            "capability_contract": {
                "capability_id": "file.read",
                "status": "MISSING_ADAPTER",
                "runtime": "filesystem",
                "adapter": None,
            },
        }
    )

    result = dispatcher.dispatch(read_step, mission={}, seat_plan={})

    assert result["status"] == "failed"
    assert result["dispatch_trace"]["selected_capability"] == "file.read"
    assert result["dispatch_trace"]["runtime_adapter_invoked"] is None


def test_directory_list_returns_actual_entries(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    dispatcher = RuntimeDispatcher(root=tmp_path)

    result = dispatcher.dispatch(step("directory_list", {"path": "."}), mission={}, seat_plan={})

    assert result["status"] == "completed"
    assert "a.txt" in result["output"]["entries"]
    assert result["proof"]["entry_count"] >= 1


def test_browser_open_invokes_configured_adapter(tmp_path):
    runner = FakeRunner()
    dispatcher = RuntimeDispatcher(root=tmp_path, command_runner=runner)

    result = dispatcher.dispatch(step("browser_open", {"url": "https://example.com"}), mission={}, seat_plan={})

    assert result["status"] == "completed"
    assert runner.calls[0]["args"] == ["open", "https://example.com"]
    assert result["proof"]["runtime"] == "browser"


def test_safe_shell_allowlist_executes_allowed_command(tmp_path):
    runner = FakeRunner()
    dispatcher = RuntimeDispatcher(root=tmp_path, command_runner=runner)

    result = dispatcher.dispatch(step("shell_command", {"command": "git status"}), mission={}, seat_plan={})

    assert result["status"] == "completed"
    assert runner.calls[0]["args"] == ["git", "status"]
    assert result["proof"]["exit_code"] == 0


def test_safe_shell_holds_destructive_command_for_approval(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)

    result = dispatcher.dispatch(step("shell_command", {"command": "rm -rf ."}), mission={}, seat_plan={})

    assert result["status"] == "waiting_for_approval"
    assert result["proof"]["approval_required"] is True
    assert result["proof"]["approval_type"] == "destructive_shell"


def test_timeout_returns_structured_runtime_failure(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path, command_runner=TimeoutRunner())

    result = dispatcher.dispatch(step("shell_command", {"command": "pwd"}, timeout=1), mission={}, seat_plan={})

    assert result["status"] == "failed"
    assert "timed out" in result["error"].casefold()
    assert result["step_id"] == "step-01"
    assert result["runtime"] == "filesystem"


def test_file_update_requires_approval_when_step_marks_it(tmp_path):
    (tmp_path / "proof.md").write_text("before")
    dispatcher = RuntimeDispatcher(root=tmp_path)
    update = step("file_update", {"path": "proof.md", "content": "after"})
    update["approval_required"] = True

    result = dispatcher.dispatch(update, mission={}, seat_plan={})

    assert result["status"] == "waiting_for_approval"
    assert (tmp_path / "proof.md").read_text() == "before"


def test_model_runtime_ok_false_returns_failed_step(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=FailingModelRouter())

    result = dispatcher.dispatch(step("model_call", {"prompt": "draft"}), mission={}, seat_plan={})

    assert result["status"] == "failed"
    assert "model runtime unavailable" in result["error"]
    assert result["step_id"] == "step-01"


def test_model_runtime_honors_the_step_seat_assignment(tmp_path):
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router)
    model_step = step("model_call", {"prompt": "draft"})
    model_step["assigned_seat"] = "builder"
    seat_plan = {
        "connectors": ["openrouter"],
        "seat_assignments": [
            {"seat": "planner", "model": "claude-sonnet", "reason": "plan"},
            {"seat": "builder", "model": "gpt-4.1-mini", "reason": "build"},
        ],
    }

    result = dispatcher.dispatch(model_step, mission={}, seat_plan=seat_plan)

    routed_plan = router.calls[0]["seat_plan"]
    assert result["status"] == "completed"
    assert routed_plan["requested_model"] == "gpt-4.1-mini"
    assert routed_plan["preferred_models"] == ["gpt-4.1-mini"]
    assert routed_plan["seat_assignments"] == [seat_plan["seat_assignments"][1]]


def test_runtime_requiring_file_command_does_not_fall_through_to_chat(tmp_path):
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router)
    engine = MissionRuntime(memory_dir=tmp_path / "memory", model_router=router, runtime_dispatcher=dispatcher)

    mission = engine.run_mission_from_executive_command_center(
        "Create a file called fusiondesk-proof.md containing one paragraph describing FusionDesk as an Executive Operating System."
    )

    model_steps = [item for item in mission["execution"]["runtime_steps"] if item["step_type"] == "model_call"]
    file_steps = [item for item in mission["execution"]["runtime_steps"] if item["step_type"] == "file_create"]
    read_steps = [item for item in mission["execution"]["runtime_steps"] if item["step_type"] == "file_read"]
    assert mission["status"] == "complete"
    assert model_steps
    assert file_steps
    assert read_steps
    assert file_steps[0]["proof"]["exists"] is True
    assert read_steps[0]["proof"]["sha256"] == file_steps[0]["proof"]["sha256"]
    assert "Executive Operating System" in file_steps[0]["output"]["content"]
    assert mission["execution"]["judge_model_used"] == "anthropic/claude-fable-5"
    assert mission["proof"]["runtime_dispatcher_used"] == "RuntimeDispatcher"
    assert mission["proof"]["output_file_path"].endswith("fusiondesk-proof.md")
    assert mission["proof"]["read_back_verified"] is True
    assert mission["proof"]["memory_recall_found"] is True
    assert mission["proof"]["recalled_memory_excerpt"]


def test_every_completed_mission_has_required_events_and_proof(tmp_path):
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router)
    engine = MissionRuntime(memory_dir=tmp_path / "memory", model_router=router, runtime_dispatcher=dispatcher)

    mission = engine.run_mission_from_executive_command_center("List the files in the current FusionDesk repository.")
    stages = {event["stage"] for event in mission["progress_events"]}

    assert mission["status"] == "complete"
    assert {"mission.created", "workflow.generated", "seat.assigned", "runtime.called", "judge.started", "judge.completed", "memory.saved", "mission.completed"} <= stages
    assert all(step.get("proof") for step in mission["execution"]["runtime_steps"])
    assert all(step.get("dispatch_trace") for step in mission["execution"]["runtime_steps"])
    assert all(
        "runtime_adapter_invoked" in step["dispatch_trace"]
        for step in mission["execution"]["runtime_steps"]
    )
