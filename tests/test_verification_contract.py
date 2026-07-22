import subprocess

from fusiondesk.core import (
    RuntimeDispatcher,
    VerificationContract,
    VerificationEvidence,
    VerificationRequest,
    VerificationState,
)


def request(*, capability="process.run", runtime="safe_shell", status="completed", proof=None, output=None):
    return VerificationRequest(
        mission_id="mission-test",
        capability_used=capability,
        runtime_used=runtime,
        input_summary={"command": "git status"},
        expected_result={"status": "completed"},
        actual_result={"status": status, "output": output or {}, "error": None},
        evidence=(
            VerificationEvidence(
                evidence_type="runtime_proof",
                source=runtime,
                data={"proof": proof or {}, "output": output or {}},
            ),
        ),
        verification_method="test verification",
    )


def test_successful_verification_emits_real_events():
    result = VerificationContract().verify(
        request(proof={"command": "git status", "exit_code": 0, "stdout": "clean", "stderr": ""})
    )

    assert result.state is VerificationState.VERIFIED
    assert result.confidence == 1.0
    assert [event["event"] for event in result.events] == [
        "verification.started",
        "verification.evidence.collected",
        "verification.passed",
    ]


def test_failed_verification_reports_contradictory_evidence():
    result = VerificationContract().verify(
        request(proof={"command": "git status", "exit_code": 2, "stdout": "", "stderr": "fatal"})
    )

    assert result.state is VerificationState.FAILED
    assert any(reason.code == "nonzero_exit" for reason in result.failure_reasons)
    assert result.events[-1]["event"] == "verification.failed"


def test_missing_evidence_is_unverifiable():
    result = VerificationContract().verify(request(proof={}))

    assert result.state is VerificationState.UNVERIFIABLE
    assert result.verified is False
    assert result.failure_reasons[0].code == "missing_evidence"


def test_model_truth_records_requested_selected_actual_and_fallback():
    contract = VerificationContract()
    execution = {
        "status": "completed",
        "output": "final answer",
        "proof": {
            "ok": True,
            "execution": {
                "connector": "openrouter",
                "health_state": "healthy",
                "model": "openai/gpt-4o",
                "fallback_used": True,
                "attempts": [
                    {"model": "anthropic/claude-fable-5", "ok": False, "error": "provider unavailable"},
                    {"model": "openai/gpt-4o", "ok": True},
                ],
            },
        },
    }
    verification_request = contract.request_from_execution(
        {"step_type": "judge", "runtime": "openrouter", "inputs": {}},
        execution,
        mission={"id": "mission-model"},
        seat_plan={
            "seat_assignments": [{"seat": "judge", "model": "claude-fable-5"}],
            "preferred_models": ["claude-fable-5", "gpt-4.1"],
        },
    )

    result = contract.verify(verification_request)
    truth = result.actual_result["model_truth"]
    assert result.state is VerificationState.VERIFIED
    assert truth == {
        "requested_model": "claude-fable-5",
        "selected_model": "anthropic/claude-fable-5",
        "actual_model": "openai/gpt-4o",
        "provider": "openrouter",
        "health_state": "healthy",
        "fallback": True,
        "fallback_reason": "anthropic/claude-fable-5: provider unavailable",
        "substitution_type": "fallback",
        "substitution_reason": "anthropic/claude-fable-5: provider unavailable",
    }


def test_model_verification_rejects_unclassified_selected_actual_mismatch():
    contract = VerificationContract()
    execution = {
        "status": "completed",
        "output": "answer",
        "proof": {
            "ok": True,
            "execution": {
                "connector": "openrouter",
                "requested_model": "claude-sonnet",
                "selected_model": "anthropic/claude-sonnet-5",
                "actual_model": "anthropic/claude-fable-5",
                "model": "anthropic/claude-fable-5",
                "fallback_used": False,
                "substitution_type": "none",
                "substitution_reason": "",
                "attempts": [{"model": "anthropic/claude-sonnet-5", "ok": True}],
            },
        },
    }

    request_data = contract.request_from_execution(
        {"step_type": "model_call", "runtime": "openrouter", "inputs": {}},
        execution,
        mission={"id": "mission-unclassified"},
        seat_plan={"seat_assignments": [{"seat": "planner", "model": "claude-sonnet"}]},
    )
    result = contract.verify(request_data)

    assert result.state is VerificationState.FAILED
    assert {reason.code for reason in result.failure_reasons} >= {
        "model_substitution_unclassified",
        "model_substitution_reason_missing",
    }


def test_filesystem_proof_verifies_real_content(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)
    step = {
        "step_id": "file-write",
        "step_type": "file_create",
        "runtime": "filesystem",
        "inputs": {"path": "proof.txt", "content": "verified content"},
    }

    result = dispatcher.dispatch(step, mission={"id": "mission-file"}, seat_plan={})

    assert result["status"] == "completed"
    assert result["verification"]["state"] == "VERIFIED"
    assert result["verification"]["expected_result"]["content"] == "verified content"
    assert len(result["proof"]["sha256"]) == 64


def test_memory_save_and_recall_require_persistent_proof(tmp_path):
    dispatcher = RuntimeDispatcher(root=tmp_path)
    save = dispatcher.dispatch(
        {"step_id": "save", "step_type": "memory_save", "runtime": "filesystem", "inputs": {"path": "memory/item.json", "content": {"fact": "evidence"}}},
        mission={"id": "mission-memory"},
        seat_plan={},
    )
    recall = dispatcher.dispatch(
        {"step_id": "recall", "step_type": "memory_recall", "runtime": "filesystem", "inputs": {"path": "memory/item.json", "expected_content": "evidence"}},
        mission={"id": "mission-memory"},
        seat_plan={},
    )

    assert save["verification"]["state"] == "VERIFIED"
    assert recall["verification"]["state"] == "VERIFIED"
    assert recall["output"]["content"] == {"fact": "evidence"}


def test_shell_proof_captures_command_exit_stdout_and_stderr(tmp_path):
    class Runner:
        def __call__(self, args, **kwargs):
            return subprocess.CompletedProcess(args, 0, "tracked\n", "")

    dispatcher = RuntimeDispatcher(root=tmp_path, command_runner=Runner())
    result = dispatcher.dispatch(
        {"step_id": "shell", "step_type": "shell_command", "runtime": "safe_shell", "inputs": {"command": "git status"}},
        mission={"id": "mission-shell"},
        seat_plan={},
    )

    assert result["verification"]["state"] == "VERIFIED"
    assert result["proof"]["command"] == "git status"
    assert result["proof"]["exit_code"] == 0
    assert result["proof"]["stdout"] == "tracked\n"
    assert "stderr" in result["proof"]


def test_output_without_proof_cannot_claim_completion():
    contract = VerificationContract()
    result = contract.verify(
        request(capability="model.generate", runtime="openrouter", proof={}, output={"text": "looks complete"})
    )

    assert result.state is VerificationState.UNVERIFIABLE
    assert result.verified is False
    assert result.to_dict()["state"] != "VERIFIED"


def test_design_evidence_verifies_only_with_passing_state_and_references():
    result = VerificationContract().verify(
        request(
            capability="design.visual.diff",
            runtime="browser_runtime",
            proof={
                "state": "PASSED",
                "evidence_references": [
                    "dashboard/visual-baselines/approved/desktop-idle.png",
                    "dashboard/visual-baselines/current/desktop-idle.png",
                ],
            },
            output={"state": "PASSED", "changed_pixels": 0},
        )
    )

    assert result.state is VerificationState.VERIFIED
    assert result.confidence == 1.0


def test_deterministic_design_failure_cannot_be_verified():
    result = VerificationContract().verify(
        request(
            capability="design.review",
            runtime="design_quality",
            proof={
                "state": "FAILED",
                "evidence_references": ["dashboard/visual-baselines/design-qa-report.json"],
                "deterministic_failures": ["accessibility"],
            },
            output={"state": "FAILED"},
        )
    )

    assert result.state is VerificationState.FAILED
    assert {reason.code for reason in result.failure_reasons} >= {
        "design_check_failed",
        "deterministic_design_failure",
    }
