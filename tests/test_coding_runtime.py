from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from fusiondesk.core.capability_resolver import CapabilityResolver
from fusiondesk.core.coding_runtime import (
    MAX_CHANGED_LINES,
    CodingRuntime,
    ProposedPatch,
)
from fusiondesk.core.mission_lifecycle import MissionLifecycle, MissionState
from fusiondesk.core.mission_runtime import JUDGE_EVIDENCE_BUDGET_BYTES, JUDGE_MAXIMUM_OUTPUT_TOKENS, MissionRuntime
from fusiondesk.core.runtime_dispatcher import RuntimeDispatcher


def _create_runtime(tmp_path: Path, mission_id: str = "mission-test") -> tuple[CodingRuntime, dict]:
    runtime = CodingRuntime(root=tmp_path)
    created = runtime.execute(
        "coding.workspace.create",
        {"create_fixture": True, "fixture_path": "runtime/proof"},
        mission_id=mission_id,
    )
    return runtime, created


def _propose(runtime: CodingRuntime, mission_id: str = "mission-test") -> dict:
    return runtime.execute(
        "coding.patch.propose",
        {
            "files": {"runtime/proof/proof_module.py": 'def proof_message():\n    return "FusionDesk coding execution proof"\n'},
            "objective": "Fix the proof message.",
        },
        mission_id=mission_id,
    )


def test_workspace_creation_records_hashes_and_git_state(tmp_path: Path):
    _, result = _create_runtime(tmp_path)
    assert result["state"] == "COMPLETED"
    assert result["output"]["baseline_hashes"]
    assert "baseline_git_status" in result["output"]
    assert Path(result["output"]["evidence_directory"]).is_dir()


@pytest.mark.parametrize("path", ["../escape.py", "/tmp/escape.py"])
def test_repository_boundary_and_parent_traversal_rejected(tmp_path: Path, path: str):
    runtime = CodingRuntime(root=tmp_path)
    with pytest.raises((ValueError, PermissionError)):
        runtime.execute("coding.workspace.create", {"allowed_paths": [path]}, mission_id="m")


def test_symlink_escape_rejected(tmp_path: Path):
    outside = tmp_path.parent / f"outside-{tmp_path.name}"
    outside.mkdir(exist_ok=True)
    (tmp_path / "link").symlink_to(outside, target_is_directory=True)
    runtime = CodingRuntime(root=tmp_path)
    with pytest.raises(PermissionError):
        runtime.execute("coding.workspace.create", {"allowed_paths": ["link"]}, mission_id="m")


@pytest.mark.parametrize("path", [".env", ".git/config", "phone/claude-screen-to-phone/config.sh", "keys/id_rsa"])
def test_denied_files_rejected(tmp_path: Path, path: str):
    runtime = CodingRuntime(root=tmp_path)
    with pytest.raises(PermissionError):
        runtime.execute("coding.workspace.create", {"allowed_paths": [path]}, mission_id="m")


def test_pre_existing_dirty_file_detected(tmp_path: Path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    source = tmp_path / "source.py"
    source.write_text("value = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "source.py"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=tmp_path, check=True)
    source.write_text("value = 2\n", encoding="utf-8")
    runtime = CodingRuntime(root=tmp_path)
    result = runtime.execute("coding.workspace.create", {"allowed_paths": ["source.py"]}, mission_id="m")
    assert result["output"]["pre_existing_dirty"] == ["source.py"]
    proposal = runtime.execute("coding.patch.propose", {"files": {"source.py": "value = 3\n"}}, mission_id="m")
    assert proposal["output"]["request"]["approval_required"] is True


def test_patch_proposal_contract_and_model_truth(tmp_path: Path):
    runtime, _ = _create_runtime(tmp_path)
    result = _propose(runtime)
    patch = result["output"]["patch"]
    assert patch["unified_diff"].startswith("--- a/runtime/proof/proof_module.py")
    assert patch["risk_level"] == "LOW"
    assert patch["generated_by_model"] is False
    assert patch["model_truth"]["actual_model"] is None
    assert result["evidence"]["approval_required"] is False


def test_malformed_and_undeclared_patch_rejected(tmp_path: Path):
    runtime, created = _create_runtime(tmp_path)
    state = runtime._workspaces[created["output"]["workspace_id"]]
    malformed = ProposedPatch("p", "r", {"runtime/proof/proof_module.py": {"before": "x", "after": "y"}}, "not a diff", "", "LOW", "", False, {})
    with pytest.raises(ValueError):
        runtime._validate_patch(state, malformed)
    undeclared = ProposedPatch(
        "p",
        "r",
        {"runtime/proof/proof_module.py": {"before": "x", "after": "y"}},
        "--- a/runtime/proof/other.py\n+++ b/runtime/proof/other.py\n@@ -1 +1 @@\n-x\n+y\n",
        "",
        "LOW",
        "",
        False,
        {},
    )
    with pytest.raises(ValueError, match="paths"):
        runtime._validate_patch(state, undeclared)


def test_patch_size_limit_rejected(tmp_path: Path):
    runtime, _ = _create_runtime(tmp_path)
    oversized = "".join(f"line_{index}\n" for index in range(MAX_CHANGED_LINES + 5))
    with pytest.raises(ValueError, match="changed-line"):
        runtime.execute(
            "coding.patch.propose",
            {"files": {"runtime/proof/proof_module.py": oversized}},
            mission_id="mission-test",
        )


def test_controlled_apply_hashes_diff_and_rollback(tmp_path: Path):
    runtime, created = _create_runtime(tmp_path)
    proposal = _propose(runtime)
    patch_id = proposal["output"]["patch"]["patch_id"]
    applied = runtime.execute("coding.patch.apply", {"patch_id": patch_id}, mission_id="mission-test")
    assert applied["state"] == "COMPLETED"
    assert applied["output"]["applied"] is True
    assert applied["output"]["before_hashes"] != applied["output"]["after_hashes"]
    assert "FusionDesk coding execution proof" in applied["evidence"]["actual_diff"]
    diff = runtime.execute("coding.diff.inspect", {}, mission_id="mission-test")
    assert diff["evidence"]["declared_scope_only"] is True
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_text("preserve me\n", encoding="utf-8")
    rollback = runtime.execute("coding.rollback", {}, mission_id="mission-test")
    assert rollback["state"] == "COMPLETED"
    assert rollback["output"]["verification_state"] == "VERIFIED"
    assert rollback["output"]["restored_hashes"] == created["output"]["baseline_hashes"]
    assert unrelated.read_text(encoding="utf-8") == "preserve me\n"


class _FakeProcess:
    def __init__(self, stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0, timeout: bool = False):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.timeout = timeout
        self.pid = os.getpid()
        self.killed = False

    def communicate(self, timeout=None):
        if self.timeout and not self.killed:
            raise subprocess.TimeoutExpired("test", timeout)
        return self.stdout, self.stderr

    def kill(self):
        self.killed = True
        self.returncode = -9


def test_allowlisted_test_uses_argument_array_and_expected_exit(tmp_path: Path):
    calls = []

    def factory(args, **kwargs):
        calls.append((args, kwargs))
        return _FakeProcess(stdout=b"one failed", returncode=1)

    runtime = CodingRuntime(root=tmp_path, popen_factory=factory)
    runtime.execute("coding.workspace.create", {"create_fixture": True, "fixture_path": "runtime/proof"}, mission_id="m")
    result = runtime.execute(
        "test.run",
        {"command": ".venv/bin/python3 -m pytest runtime/proof/test_proof.py -q", "expected_exit_code": 1},
        mission_id="m",
    )
    assert result["state"] == "COMPLETED"
    assert calls[0][0] == [".venv/bin/python3", "-m", "pytest", "runtime/proof/test_proof.py", "-q"]
    assert "shell" not in calls[0][1]
    assert calls[0][1]["start_new_session"] is True
    assert calls[0][1]["env"]["PYTHONDONTWRITEBYTECODE"] == "1"


@pytest.mark.parametrize(
    "command",
    ["pytest tests -q", "git reset --hard", "sudo true", "git diff --check | cat", "python3 -c 'print(1)'"],
)
def test_disallowed_test_commands_rejected(tmp_path: Path, command: str):
    runtime, _ = _create_runtime(tmp_path)
    with pytest.raises(PermissionError):
        runtime.execute("test.run", {"command": command}, mission_id="mission-test")


def test_timeout_output_limit_and_secret_redaction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    process = _FakeProcess(stdout=(b"A" * 70_000) + b" API_KEY=secret-value", timeout=True)
    runtime = CodingRuntime(root=tmp_path, popen_factory=lambda *args, **kwargs: process)
    runtime.execute("coding.workspace.create", {"create_fixture": True, "fixture_path": "runtime/proof"}, mission_id="m")
    monkeypatch.setattr(os, "killpg", lambda *args: process.kill())
    result = runtime.execute(
        "test.run",
        {"command": ".venv/bin/python3 -m pytest runtime/proof/test_proof.py -q", "timeout_seconds": 1},
        mission_id="m",
    )
    assert result["state"] == "FAILED"
    assert result["evidence"]["timed_out"] is True
    assert result["evidence"]["stdout_truncated"] is True
    assert "secret-value" not in result["evidence"]["stdout"]
    assert not any("KEY" in key or "TOKEN" in key or "SECRET" in key for key in result["evidence"]["environment_keys"])


def test_dispatcher_verification_rejects_fabricated_coding_success(tmp_path: Path):
    dispatcher = RuntimeDispatcher(root=tmp_path)
    mission = {"id": "m", "user_goal": "coding proof"}
    created = dispatcher.dispatch(
        {"step_id": "s1", "step_type": "coding_operation", "runtime": "coding_runtime", "capability_id": "coding.workspace.create", "inputs": {"operation": "coding.workspace.create", "create_fixture": True, "fixture_path": "runtime/proof"}},
        mission=mission,
        seat_plan={},
    )
    assert created["verification"]["state"] == "VERIFIED"
    request = dispatcher.verification_contract.request_from_execution(
        {"step_type": "coding_operation", "capability_id": "coding.patch.apply", "inputs": {"operation": "coding.patch.apply"}},
        {"status": "completed", "output": {"applied": True}, "proof": {"runtime": "coding_runtime", "workspace_id": "w"}},
        mission=mission,
    )
    assert dispatcher.verification_contract.verify(request).state.value == "FAILED"


def test_interrupted_patch_recovery_fails_safely_and_persists(tmp_path: Path):
    lifecycle = MissionLifecycle(tmp_path / "missions")
    mission = lifecycle.initialize({"id": "m", "user_goal": "coding"})
    mission["runtime_steps"] = [
        {"step_id": "s", "step_type": "coding_operation", "status": "executing", "inputs": {"operation": "coding.patch.apply"}}
    ]
    mission["current_state"] = MissionState.EXECUTING.value
    lifecycle.persist(mission)
    recovered = lifecycle.recover(lifecycle.load("m"))
    assert recovered["current_state"] == MissionState.FAILED.value
    assert recovered["coding_recovery_classification"] == "requires_reconciliation"
    assert lifecycle.load("m")["next_action"].startswith("inspect actual hashes")


def test_capability_registry_consistency_for_coding_runtime(tmp_path: Path):
    dispatcher = RuntimeDispatcher(root=Path(__file__).resolve().parents[1])
    resolver = CapabilityResolver(root=Path(__file__).resolve().parents[1], runtime_dispatcher=dispatcher)
    catalog = resolver.catalog()
    for capability in CodingRuntime.OPERATIONS:
        assert catalog[capability]["adapter"] == "coding_operation"
        assert catalog[capability]["status"] in {"PARTIAL", "LIVE"}


def test_judge_payload_budget_preserves_failure_and_model_truth(tmp_path: Path):
    runtime = MissionRuntime(memory_dir=tmp_path / "missions", recover_on_startup=False)
    mission = {
        "id": "m",
        "user_goal": "bounded coding proof",
        "runtime_steps": [
            {
                "step_id": "s1",
                "step_type": "coding_operation",
                "capability_id": "test.run",
                "status": "failed",
                "error": "focused test failed",
                "verification": {"state": "FAILED", "failure_reasons": [{"code": "test_exit_mismatch"}]},
                "proof": {
                    "command": ".venv/bin/python3 -m pytest test.py -q",
                    "exit_code": 1,
                    "expected_exit_code": 0,
                    "actual_diff": "+" + ("x" * 30_000),
                    "requested_model": "anthropic/claude-fable-5",
                    "selected_model": "anthropic/claude-fable-5",
                    "actual_model": "anthropic/claude-fable-5",
                    "fallback": False,
                    "fallback_reason": "",
                },
                "output": {},
            }
        ],
    }
    context, metadata = runtime._bounded_judge_context(mission, {"answer": "draft" * 2_000})
    assert len(context.encode("utf-8")) <= JUDGE_EVIDENCE_BUDGET_BYTES
    assert metadata["evidence_payload_compressed"] is True
    assert metadata["maximum_output_tokens"] == JUDGE_MAXIMUM_OUTPUT_TOKENS <= 4096
    assert "focused test failed" in context
    assert "anthropic/claude-fable-5" in context
