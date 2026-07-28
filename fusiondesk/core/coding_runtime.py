"""Bounded repository coding and test execution for FusionDesk missions."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import difflib
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


MAX_PATCH_FILES = 5
MAX_CHANGED_LINES = 400
MAX_PATCH_BYTES = 100 * 1024
MAX_TEST_OUTPUT_BYTES = 64 * 1024
DENIED_NAMES = {".env", ".git", ".ssh", "credentials", "secrets"}
DENIED_PREFIXES = ("phone/claude-screen-to-phone",)
SECRET_PATTERN = re.compile(
    r"(?i)(bearer\s+)[A-Za-z0-9._-]+|"
    r"(sk-(?:or-)?[A-Za-z0-9_-]{8,})|"
    r"((?:api[_-]?key|token|secret|password)\s*[=:]\s*)[^\s]+"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _identifier(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass
class CodingWorkspace:
    workspace_id: str
    mission_id: str
    repository_root: str
    allowed_paths: list[str]
    denied_paths: list[str]
    baseline_hashes: dict[str, str | None]
    baseline_git_status: list[str]
    created_at: str
    state: str
    evidence_directory: str


@dataclass
class CodeChangeRequest:
    request_id: str
    workspace_id: str
    objective: str
    target_files: list[str]
    expected_behavior: str
    constraints: list[str]
    approval_required: bool
    validation_commands: list[str]


@dataclass
class ProposedPatch:
    patch_id: str
    request_id: str
    files: dict[str, dict[str, str]]
    unified_diff: str
    explanation: str
    risk_level: str
    expected_test_effect: str
    generated_by_model: bool
    model_truth: dict[str, Any]


@dataclass
class PatchApplicationResult:
    patch_id: str
    applied: bool
    files_changed: list[str]
    before_hashes: dict[str, str | None]
    after_hashes: dict[str, str | None]
    rejected_hunks: list[str]
    evidence: dict[str, Any]
    failure_reason: str | None


@dataclass
class TestRunRequest:
    test_id: str
    workspace_id: str
    command: str
    timeout_seconds: int
    expected_exit_code: int
    target_scope: list[str]


@dataclass
class TestRunResult:
    test_id: str
    command: str
    exit_code: int | None
    stdout: str
    stderr: str
    duration: float
    timed_out: bool
    evidence_hash: str
    verification_state: str


@dataclass
class RollbackResult:
    rollback_id: str
    restored_files: list[str]
    restored_hashes: dict[str, str | None]
    unresolved_files: list[str]
    verification_state: str
    failure_reason: str | None


@dataclass
class _WorkspaceState:
    workspace: CodingWorkspace
    before_images: dict[str, bytes | None]
    pre_existing_dirty: list[str]
    proposed_patches: dict[str, ProposedPatch] = field(default_factory=dict)
    applied_patch_ids: list[str] = field(default_factory=list)
    created_by_mission: set[str] = field(default_factory=set)


class CodingRuntime:
    """Own bounded coding operations without exposing an unrestricted shell."""

    OPERATIONS = {
        "coding.workspace.create",
        "coding.inspect",
        "coding.patch.propose",
        "coding.patch.apply",
        "coding.diff.inspect",
        "test.run",
        "coding.rollback",
        "coding.workspace.close",
    }

    def __init__(self, *, root: Path | str, popen_factory: Any = subprocess.Popen):
        self.root = Path(root).resolve()
        self.popen_factory = popen_factory
        self._workspaces: dict[str, _WorkspaceState] = {}
        self._mission_workspaces: dict[str, str] = {}
        self._verified_operations: set[str] = set()
        self._last_verified_at: str | None = None

    def status(self) -> dict[str, Any]:
        return {
            "state": "LIVE" if self._verified_operations else "READY_UNVERIFIED",
            "verified_operations": sorted(self._verified_operations),
            "last_verified_at": self._last_verified_at,
            "limits": {
                "maximum_files": MAX_PATCH_FILES,
                "maximum_changed_lines": MAX_CHANGED_LINES,
                "maximum_patch_bytes": MAX_PATCH_BYTES,
                "maximum_test_output_bytes": MAX_TEST_OUTPUT_BYTES,
            },
        }

    def execute(self, operation: str, inputs: Mapping[str, Any], *, mission_id: str) -> dict[str, Any]:
        if operation not in self.OPERATIONS:
            raise ValueError(f"Unsupported coding operation: {operation}")
        handlers = {
            "coding.workspace.create": self._workspace_create,
            "coding.inspect": self._inspect,
            "coding.patch.propose": self._patch_propose,
            "coding.patch.apply": self._patch_apply,
            "coding.diff.inspect": self._diff_inspect,
            "test.run": self._test_run,
            "coding.rollback": self._rollback,
            "coding.workspace.close": self._workspace_close,
        }
        result = handlers[operation](dict(inputs), mission_id=mission_id)
        if result.get("state") == "COMPLETED":
            self._verified_operations.add(operation)
            self._last_verified_at = utc_now()
        return result

    def _workspace_create(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        workspace_id = str(inputs.get("workspace_id") or _identifier("coding"))
        allowed_paths = [self._normalize_relative(item) for item in inputs.get("allowed_paths") or []]
        if inputs.get("create_fixture"):
            fixture = self._normalize_relative(
                inputs.get("fixture_path") or f"dashboard/runtime/coding-proof/{mission_id}"
            )
            allowed_paths = [fixture]
            fixture_root = self._resolve_path(fixture, allowed_paths=[fixture], allow_missing=True)
            fixture_root.mkdir(parents=True, exist_ok=True)
            module = fixture_root / "proof_module.py"
            test_file = fixture_root / "test_proof.py"
            module.write_text(
                'def proof_message():\n    return "FusionDesk coding proof is not fixed"\n',
                encoding="utf-8",
            )
            test_file.write_text(
                "from proof_module import proof_message\n\n\n"
                "def test_proof_message():\n"
                '    assert proof_message() == "FusionDesk coding execution proof"\n',
                encoding="utf-8",
            )
        if not allowed_paths:
            raise ValueError("coding.workspace.create requires at least one allowed path")
        files = self._scoped_files(allowed_paths)
        status = self._git_status()
        dirty_paths = self._dirty_paths(status)
        pre_existing = sorted(path for path in dirty_paths if self._path_in_scope(path, allowed_paths))
        before_images = {path: self._read_optional(path, allowed_paths) for path in files}
        baseline_hashes = {path: self._hash_bytes(content) if content is not None else None for path, content in before_images.items()}
        evidence_dir = self.root / "flint" / "memory" / "coding_evidence" / mission_id / workspace_id
        evidence_dir.mkdir(parents=True, exist_ok=True)
        workspace = CodingWorkspace(
            workspace_id=workspace_id,
            mission_id=mission_id,
            repository_root=str(self.root),
            allowed_paths=allowed_paths,
            denied_paths=[".git/**", ".env", "**/secrets/**", "**/.ssh/**", *DENIED_PREFIXES],
            baseline_hashes=baseline_hashes,
            baseline_git_status=status,
            created_at=utc_now(),
            state="OPEN",
            evidence_directory=str(evidence_dir),
        )
        state = _WorkspaceState(workspace=workspace, before_images=before_images, pre_existing_dirty=pre_existing)
        self._workspaces[workspace_id] = state
        self._mission_workspaces[mission_id] = workspace_id
        self._persist(state, "workspace-created", {
            "workspace": asdict(workspace),
            "pre_existing_dirty": pre_existing,
        })
        return self._result(
            "COMPLETED",
            asdict(workspace) | {"pre_existing_dirty": pre_existing},
            {
                "operation": "coding.workspace.create",
                "workspace_id": workspace_id,
                "baseline_hashes": baseline_hashes,
                "baseline_git_status": status,
                "pre_existing_dirty": pre_existing,
                "evidence_directory": str(evidence_dir),
            },
            [self._event(ExecutiveEvent.CODING_WORKSPACE_CREATED, workspace_id=workspace_id)],
        )

    def _inspect(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        paths = [self._normalize_relative(item) for item in inputs.get("paths") or state.workspace.allowed_paths]
        records = []
        for path in paths:
            resolved = self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=False)
            if resolved.is_dir():
                for file_path in sorted(item for item in resolved.rglob("*") if item.is_file()):
                    rel = file_path.relative_to(self.root).as_posix()
                    self._resolve_path(rel, allowed_paths=state.workspace.allowed_paths, allow_missing=False)
                    records.append(self._file_record(file_path))
            else:
                records.append(self._file_record(resolved))
        proof = {
            "operation": "coding.inspect",
            "workspace_id": state.workspace.workspace_id,
            "files": records,
            "path_count": len(records),
        }
        self._persist(state, "inspection", proof)
        return self._result(
            "COMPLETED",
            {"workspace_id": state.workspace.workspace_id, "files": records},
            proof,
            [self._event(ExecutiveEvent.CODING_INSPECTION_COMPLETED, workspace_id=state.workspace.workspace_id)],
        )

    def _patch_propose(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        requested = inputs.get("files") or {}
        if not isinstance(requested, Mapping) or not requested:
            raise ValueError("coding.patch.propose requires a files mapping of path to proposed content")
        files: dict[str, dict[str, str]] = {}
        diff_parts: list[str] = []
        for raw_path, proposed_content in requested.items():
            path = self._normalize_relative(raw_path)
            resolved = self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True)
            before = resolved.read_text(encoding="utf-8") if resolved.exists() else ""
            after = str(proposed_content)
            files[path] = {"before": before, "after": after}
            diff_parts.extend(
                difflib.unified_diff(
                    before.splitlines(keepends=True),
                    after.splitlines(keepends=True),
                    fromfile=f"a/{path}",
                    tofile=f"b/{path}",
                )
            )
        unified_diff = "".join(diff_parts)
        changed_lines = self._changed_line_count(unified_diff)
        risk, approval = self._risk(state, list(files), unified_diff, changed_lines)
        request = CodeChangeRequest(
            request_id=str(inputs.get("request_id") or _identifier("request")),
            workspace_id=state.workspace.workspace_id,
            objective=str(inputs.get("objective") or "Apply a bounded repository correction."),
            target_files=list(files),
            expected_behavior=str(inputs.get("expected_behavior") or "Required focused test passes."),
            constraints=list(inputs.get("constraints") or ["Fusion Laws", "approved paths only"]),
            approval_required=approval,
            validation_commands=list(inputs.get("validation_commands") or []),
        )
        patch = ProposedPatch(
            patch_id=str(inputs.get("patch_id") or _identifier("patch")),
            request_id=request.request_id,
            files=files,
            unified_diff=unified_diff,
            explanation=str(inputs.get("explanation") or "Smallest declared content change for the requested behavior."),
            risk_level=risk,
            expected_test_effect=str(inputs.get("expected_test_effect") or request.expected_behavior),
            generated_by_model=bool(inputs.get("generated_by_model")),
            model_truth=dict(inputs.get("model_truth") or {
                "requested_model": None,
                "selected_model": None,
                "actual_model": None,
                "fallback": False,
                "fallback_reason": "Patch was generated deterministically without a model.",
            }),
        )
        self._validate_patch(state, patch)
        state.proposed_patches[patch.patch_id] = patch
        payload = {"request": asdict(request), "patch": asdict(patch), "changed_lines": changed_lines}
        self._persist(state, "patch-proposed", payload)
        events = [self._event(ExecutiveEvent.CODING_PATCH_PROPOSED, patch_id=patch.patch_id, risk_level=risk)]
        if approval:
            events.append(self._event(ExecutiveEvent.CODING_APPROVAL_REQUIRED, patch_id=patch.patch_id, risk_level=risk))
        return self._result(
            "COMPLETED",
            payload,
            {
                "operation": "coding.patch.propose",
                "workspace_id": state.workspace.workspace_id,
                "patch_id": patch.patch_id,
                "target_files": list(files),
                "unified_diff": unified_diff,
                "changed_lines": changed_lines,
                "patch_bytes": len(unified_diff.encode("utf-8")),
                "approval_required": approval,
                "risk_level": risk,
                "evidence_persisted": True,
            },
            events,
        )

    def _patch_apply(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        patch_id = str(inputs.get("patch_id") or "")
        patch = state.proposed_patches.get(patch_id)
        if not patch:
            raise ValueError("coding.patch.apply requires a known proposed patch_id")
        self._validate_patch(state, patch)
        changed_lines = self._changed_line_count(patch.unified_diff)
        risk, approval = self._risk(state, list(patch.files), patch.unified_diff, changed_lines)
        if approval and not bool(inputs.get("approved")):
            return self._result(
                "WAITING_FOR_APPROVAL",
                {"patch_id": patch_id, "risk_level": risk},
                {"operation": "coding.patch.apply", "approval_required": True, "risk_level": risk},
                [self._event(ExecutiveEvent.CODING_APPROVAL_REQUIRED, patch_id=patch_id, risk_level=risk)],
                failure_reason="Explicit approval is required before applying this patch.",
            )
        before_hashes: dict[str, str | None] = {}
        after_hashes: dict[str, str | None] = {}
        changed: list[str] = []
        events = [self._event(ExecutiveEvent.CODING_PATCH_STARTED, patch_id=patch_id)]
        try:
            for path, image in patch.files.items():
                resolved = self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True)
                current = resolved.read_text(encoding="utf-8") if resolved.exists() else ""
                if current != image["before"]:
                    raise RuntimeError(f"Current content does not match the approved before-image: {path}")
                before_hashes[path] = self._hash_bytes(current.encode("utf-8")) if resolved.exists() else None
                if path not in state.before_images:
                    state.before_images[path] = resolved.read_bytes() if resolved.exists() else None
                    state.workspace.baseline_hashes[path] = before_hashes[path]
                if not resolved.exists():
                    state.created_by_mission.add(path)
                    resolved.parent.mkdir(parents=True, exist_ok=True)
                resolved.write_text(image["after"], encoding="utf-8")
                readback = resolved.read_text(encoding="utf-8")
                if readback != image["after"]:
                    raise RuntimeError(f"Read-back mismatch after applying patch: {path}")
                after_hashes[path] = self._hash_bytes(resolved.read_bytes())
                changed.append(path)
            actual = self._actual_diff(state, list(patch.files))
            unexpected = self._unexpected_scope_changes(state, set(patch.files))
            if unexpected:
                raise RuntimeError(f"Undeclared files changed during patch application: {', '.join(unexpected)}")
            if self._diff_paths(actual) != set(patch.files):
                raise RuntimeError("Actual diff does not match the declared patch file scope.")
            state.applied_patch_ids.append(patch_id)
            evidence = {
                "operation": "coding.patch.apply",
                "workspace_id": state.workspace.workspace_id,
                "patch_id": patch_id,
                "before_hashes": before_hashes,
                "after_hashes": after_hashes,
                "actual_diff": actual,
                "declared_diff": patch.unified_diff,
                "unexpected_files": unexpected,
                "readback_verified": True,
                "evidence_persisted": True,
                "rollback_available": True,
            }
            self._persist(state, "patch-applied", evidence)
            result = PatchApplicationResult(patch_id, True, changed, before_hashes, after_hashes, [], evidence, None)
            events.append(self._event(ExecutiveEvent.CODING_PATCH_APPLIED, patch_id=patch_id, files_changed=changed))
            return self._result("COMPLETED", asdict(result), evidence, events)
        except Exception as exc:
            result = PatchApplicationResult(patch_id, False, changed, before_hashes, after_hashes, [str(exc)], {}, str(exc))
            events.append(self._event(ExecutiveEvent.CODING_PATCH_FAILED, patch_id=patch_id, reason=str(exc)))
            return self._result("FAILED", asdict(result), {"operation": "coding.patch.apply", "patch_id": patch_id}, events, failure_reason=str(exc))

    def _diff_inspect(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        paths = [self._normalize_relative(item) for item in inputs.get("paths") or state.workspace.baseline_hashes]
        diff = self._actual_diff(state, paths)
        unexpected = self._unexpected_scope_changes(state, set(paths))
        proof = {
            "operation": "coding.diff.inspect",
            "workspace_id": state.workspace.workspace_id,
            "actual_diff": diff,
            "diff_paths": sorted(self._diff_paths(diff)),
            "unexpected_files": unexpected,
            "declared_scope_only": not unexpected,
        }
        self._persist(state, "diff-inspected", proof)
        return self._result(
            "COMPLETED" if not unexpected else "FAILED",
            proof,
            proof,
            [self._event(ExecutiveEvent.CODING_DIFF_VERIFIED, workspace_id=state.workspace.workspace_id, verified=not unexpected)],
            failure_reason=None if not unexpected else "Unexpected files changed inside the mission scope.",
        )

    def _test_run(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        request = TestRunRequest(
            test_id=str(inputs.get("test_id") or _identifier("test")),
            workspace_id=state.workspace.workspace_id,
            command=str(inputs.get("command") or ""),
            timeout_seconds=max(1, min(int(inputs.get("timeout_seconds") or 30), 300)),
            expected_exit_code=int(inputs.get("expected_exit_code") or 0),
            target_scope=[self._normalize_relative(item) for item in inputs.get("target_scope") or state.workspace.allowed_paths],
        )
        args = self._validate_test_command(request, state)
        events = [self._event(ExecutiveEvent.TEST_STARTED, test_id=request.test_id, command=request.command)]
        started = time.perf_counter()
        timed_out = False
        process = self.popen_factory(
            args,
            cwd=str(self.root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            env=self._safe_environment(),
            start_new_session=True,
        )
        try:
            stdout_bytes, stderr_bytes = process.communicate(timeout=request.timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                process.kill()
            stdout_bytes, stderr_bytes = process.communicate()
        duration = round(time.perf_counter() - started, 3)
        stdout, stdout_truncated = self._bounded_output(stdout_bytes)
        stderr, stderr_truncated = self._bounded_output(stderr_bytes)
        exit_code = process.returncode
        verified = not timed_out and exit_code == request.expected_exit_code
        evidence_payload = json.dumps(
            {
                "command": request.command,
                "exit_code": exit_code,
                "stdout": stdout,
                "stderr": stderr,
                "timed_out": timed_out,
            },
            sort_keys=True,
        ).encode("utf-8")
        result = TestRunResult(
            test_id=request.test_id,
            command=request.command,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration=duration,
            timed_out=timed_out,
            evidence_hash=self._hash_bytes(evidence_payload),
            verification_state="VERIFIED" if verified else "FAILED",
        )
        proof = {
            "operation": "test.run",
            "runtime": "bounded_test",
            "workspace_id": state.workspace.workspace_id,
            "command": request.command,
            "arguments": args,
            "allowlist_accepted": True,
            "process_started": True,
            "exit_code": exit_code,
            "expected_exit_code": request.expected_exit_code,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": timed_out,
            "stdout_truncated": stdout_truncated,
            "stderr_truncated": stderr_truncated,
            "evidence_hash": result.evidence_hash,
            "evidence_persisted": True,
            "expected_outcome_satisfied": verified,
            "shell": False,
            "environment_keys": sorted(self._safe_environment()),
        }
        self._persist(state, f"test-{request.test_id}", {"request": asdict(request), "result": asdict(result), "proof": proof})
        events.append(self._event(ExecutiveEvent.TEST_COMPLETED if verified else ExecutiveEvent.TEST_FAILED, test_id=request.test_id, exit_code=exit_code))
        return self._result("COMPLETED" if verified else "FAILED", asdict(result), proof, events, failure_reason=None if verified else "Test outcome did not match the expected exit code.")

    def _rollback(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        rollback_id = str(inputs.get("rollback_id") or _identifier("rollback"))
        events = [self._event(ExecutiveEvent.CODING_ROLLBACK_STARTED, rollback_id=rollback_id)]
        restored: list[str] = []
        restored_hashes: dict[str, str | None] = {}
        unresolved: list[str] = []
        for path, before in state.before_images.items():
            try:
                resolved = self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True)
                baseline_hash = state.workspace.baseline_hashes.get(path)
                current_hash = self._hash_bytes(resolved.read_bytes()) if resolved.exists() else None
                if current_hash == baseline_hash:
                    restored_hashes[path] = current_hash
                    continue
                if before is None:
                    if path in state.created_by_mission and resolved.exists():
                        resolved.unlink()
                    elif resolved.exists():
                        raise RuntimeError("File was not created by this mission")
                    restored_hashes[path] = None
                else:
                    resolved.parent.mkdir(parents=True, exist_ok=True)
                    resolved.write_bytes(before)
                    restored_hashes[path] = self._hash_bytes(resolved.read_bytes())
                if restored_hashes[path] != baseline_hash:
                    raise RuntimeError("Restored hash does not match the mission baseline")
                restored.append(path)
            except Exception:
                unresolved.append(path)
        unrelated_preserved = self._unrelated_status_preserved(state)
        verified = not unresolved and unrelated_preserved
        failure = None if verified else "Rollback could not prove complete mission-only restoration."
        result = RollbackResult(
            rollback_id=rollback_id,
            restored_files=restored,
            restored_hashes=restored_hashes,
            unresolved_files=unresolved,
            verification_state="VERIFIED" if verified else "FAILED",
            failure_reason=failure,
        )
        proof = {
            "operation": "coding.rollback",
            "workspace_id": state.workspace.workspace_id,
            "restored_files": restored,
            "restored_hashes": restored_hashes,
            "baseline_hashes": state.workspace.baseline_hashes,
            "unresolved_files": unresolved,
            "unrelated_files_preserved": unrelated_preserved,
            "evidence_persisted": True,
        }
        self._persist(state, "rollback", {"result": asdict(result), "proof": proof})
        events.append(self._event(ExecutiveEvent.CODING_ROLLBACK_COMPLETED if verified else ExecutiveEvent.CODING_ROLLBACK_FAILED, rollback_id=rollback_id))
        return self._result("COMPLETED" if verified else "FAILED", asdict(result), proof, events, failure_reason=failure)

    def _workspace_close(self, inputs: dict[str, Any], *, mission_id: str) -> dict[str, Any]:
        state = self._state(inputs, mission_id)
        state.workspace.state = "CLOSED"
        self._persist(state, "workspace-closed", {"workspace": asdict(state.workspace)})
        return self._result(
            "COMPLETED",
            {"workspace_id": state.workspace.workspace_id, "state": "CLOSED"},
            {"operation": "coding.workspace.close", "workspace_id": state.workspace.workspace_id, "closed": True},
            [self._event(ExecutiveEvent.CODING_WORKSPACE_CLOSED, workspace_id=state.workspace.workspace_id)],
        )

    def recovery_classification(self, workspace_id: str) -> str:
        state = self._workspaces[workspace_id]
        current = {
            path: self._hash_bytes(self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=False).read_bytes())
            if self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True).exists()
            else None
            for path in state.workspace.baseline_hashes
        }
        if current == state.workspace.baseline_hashes:
            return "SAFE_TO_RESUME"
        if state.before_images:
            return "ROLLBACK_AVAILABLE"
        return "REQUIRES_RECONCILIATION"

    def _validate_patch(self, state: _WorkspaceState, patch: ProposedPatch) -> None:
        encoded = patch.unified_diff.encode("utf-8")
        if not patch.unified_diff or not patch.files:
            raise ValueError("Patch must contain a nonempty unified diff and declared files")
        if len(patch.files) > MAX_PATCH_FILES:
            raise ValueError(f"Patch exceeds the {MAX_PATCH_FILES}-file limit")
        if len(encoded) > MAX_PATCH_BYTES:
            raise ValueError(f"Patch exceeds the {MAX_PATCH_BYTES}-byte limit")
        if self._changed_line_count(patch.unified_diff) > MAX_CHANGED_LINES:
            raise ValueError(f"Patch exceeds the {MAX_CHANGED_LINES}-changed-line limit")
        if "GIT binary patch" in patch.unified_diff or "Binary files " in patch.unified_diff or "\x00" in patch.unified_diff:
            raise ValueError("Binary patches are not allowed")
        diff_paths = self._diff_paths(patch.unified_diff)
        if diff_paths != set(patch.files):
            raise ValueError("Unified diff paths do not match declared patch files")
        if patch.unified_diff.count("--- a/") != len(patch.files) or patch.unified_diff.count("+++ b/") != len(patch.files):
            raise ValueError("Malformed or incomplete unified diff headers")
        if "@@ " not in patch.unified_diff:
            raise ValueError("Malformed unified diff: no hunks")
        for path in patch.files:
            self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True)

    def _validate_test_command(self, request: TestRunRequest, state: _WorkspaceState) -> list[str]:
        if not request.command:
            raise ValueError("test.run requires a command")
        if re.search(r"[|;&><`]|\$\(|\n|\r", request.command):
            raise PermissionError("Shell control operators are not allowed")
        args = shlex.split(request.command)
        allowed = False
        if len(args) >= 5 and args[:3] == [".venv/bin/python3", "-m", "pytest"] and args[-1] == "-q":
            targets = args[3:-1]
            allowed = bool(targets) and all(self._command_path_allowed(item, state, request.target_scope) for item in targets)
        elif args == [".venv/bin/python3", "scripts/validate_fusiondesk_registry.py"]:
            allowed = True
        elif args == ["git", "diff", "--check"]:
            allowed = True
        elif len(args) >= 4 and args[:3] == ["python3", "-m", "py_compile"]:
            allowed = all(self._command_path_allowed(item, state, request.target_scope) for item in args[3:])
        if not allowed:
            raise PermissionError(f"Test command is not allowlisted: {request.command}")
        return args

    def _command_path_allowed(self, value: str, state: _WorkspaceState, target_scope: list[str]) -> bool:
        if value.startswith("-"):
            return False
        path_part = value.split("::", 1)[0]
        try:
            self._resolve_path(path_part, allowed_paths=target_scope or state.workspace.allowed_paths, allow_missing=False)
        except (ValueError, PermissionError, FileNotFoundError):
            return False
        return True

    def _resolve_path(self, value: str | Path, *, allowed_paths: list[str], allow_missing: bool) -> Path:
        relative = self._normalize_relative(value)
        self._deny_path(relative)
        candidate = self.root / relative
        resolved = candidate.resolve(strict=False)
        if resolved != self.root and self.root not in resolved.parents:
            raise PermissionError(f"Path escapes repository root: {relative}")
        if not self._path_in_scope(relative, allowed_paths):
            raise PermissionError(f"Path is outside the approved mission scope: {relative}")
        existing_parent = candidate if candidate.exists() else next((parent for parent in candidate.parents if parent.exists()), self.root)
        parent_real = existing_parent.resolve()
        if parent_real != self.root and self.root not in parent_real.parents:
            raise PermissionError(f"Symlink escape is not allowed: {relative}")
        if not allow_missing and not resolved.exists():
            raise FileNotFoundError(relative)
        return resolved

    @staticmethod
    def _normalize_relative(value: str | Path) -> str:
        raw = str(value or "").strip().replace("\\", "/")
        path = Path(raw)
        if not raw or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Path must be repository-relative without traversal: {raw}")
        return path.as_posix()

    @staticmethod
    def _deny_path(path: str) -> None:
        parts = Path(path).parts
        lowered = path.casefold()
        if any(part.casefold() in DENIED_NAMES for part in parts):
            raise PermissionError(f"Denied path: {path}")
        if any(lowered == prefix or lowered.startswith(prefix + "/") for prefix in DENIED_PREFIXES):
            raise PermissionError(f"Denied path: {path}")
        if any(token in lowered for token in ("credential", "private_key", "id_rsa", "id_ed25519")):
            raise PermissionError(f"Credential path is denied: {path}")

    @staticmethod
    def _path_in_scope(path: str, scopes: list[str]) -> bool:
        return any(path == scope or path.startswith(scope.rstrip("/") + "/") for scope in scopes)

    def _scoped_files(self, scopes: list[str]) -> list[str]:
        files: list[str] = []
        for scope in scopes:
            resolved = self._resolve_path(scope, allowed_paths=scopes, allow_missing=True)
            if resolved.is_file():
                files.append(scope)
            elif resolved.is_dir():
                files.extend(item.relative_to(self.root).as_posix() for item in resolved.rglob("*") if item.is_file())
        return sorted(dict.fromkeys(files))

    def _read_optional(self, path: str, allowed_paths: list[str]) -> bytes | None:
        resolved = self._resolve_path(path, allowed_paths=allowed_paths, allow_missing=True)
        return resolved.read_bytes() if resolved.exists() and resolved.is_file() else None

    def _file_record(self, path: Path) -> dict[str, Any]:
        data = path.read_bytes()
        return {
            "path": path.relative_to(self.root).as_posix(),
            "content": data.decode("utf-8", errors="replace"),
            "bytes": len(data),
            "sha256": self._hash_bytes(data),
        }

    def _actual_diff(self, state: _WorkspaceState, paths: list[str]) -> str:
        parts: list[str] = []
        for path in paths:
            before_bytes = state.before_images.get(path)
            before = before_bytes.decode("utf-8", errors="replace") if before_bytes is not None else ""
            resolved = self._resolve_path(path, allowed_paths=state.workspace.allowed_paths, allow_missing=True)
            after = resolved.read_text(encoding="utf-8") if resolved.exists() else ""
            parts.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}"))
        return "".join(parts)

    def _unexpected_scope_changes(self, state: _WorkspaceState, declared: set[str]) -> list[str]:
        current_files = set(self._scoped_files(state.workspace.allowed_paths))
        baseline_files = set(state.before_images)
        changed = set()
        for path in current_files | baseline_files:
            current = self._read_optional(path, state.workspace.allowed_paths)
            baseline = state.before_images.get(path)
            if current != baseline:
                changed.add(path)
        return sorted(changed - declared)

    @staticmethod
    def _diff_paths(diff: str) -> set[str]:
        paths = set()
        for line in diff.splitlines():
            if line.startswith("+++ b/"):
                paths.add(line[6:])
        return paths

    @staticmethod
    def _changed_line_count(diff: str) -> int:
        return sum(1 for line in diff.splitlines() if (line.startswith("+") or line.startswith("-")) and not line.startswith(("+++", "---")))

    def _risk(self, state: _WorkspaceState, files: list[str], diff: str, changed_lines: int) -> tuple[str, bool]:
        risky = any(path in state.pre_existing_dirty for path in files)
        risky = risky or any(Path(path).name in {"pyproject.toml", "requirements.txt", "package.json"} for path in files)
        risky = risky or any(Path(path).suffix in {".sh", ".zsh", ".bash"} for path in files)
        if len(files) > MAX_PATCH_FILES or changed_lines > MAX_CHANGED_LINES or len(diff.encode("utf-8")) > MAX_PATCH_BYTES:
            return "HIGH", True
        if risky or changed_lines > 100 or len(files) > 2:
            return "MEDIUM", True
        return "LOW", False

    def _git_status(self) -> list[str]:
        completed = subprocess.run(
            ["git", "status", "--short", "--untracked-files=all"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        return completed.stdout.splitlines()

    @staticmethod
    def _dirty_paths(status: list[str]) -> set[str]:
        paths = set()
        for line in status:
            value = line[3:].strip() if len(line) > 3 else ""
            if " -> " in value:
                value = value.split(" -> ", 1)[1]
            if value:
                paths.add(value)
        return paths

    def _unrelated_status_preserved(self, state: _WorkspaceState) -> bool:
        baseline = set(state.workspace.baseline_git_status)
        current = set(self._git_status())
        scopes = state.workspace.allowed_paths
        baseline_unrelated = {line for line in baseline if not self._path_in_scope(line[3:].strip(), scopes)}
        current_unrelated = {line for line in current if not self._path_in_scope(line[3:].strip(), scopes)}
        return baseline_unrelated == current_unrelated

    @staticmethod
    def _safe_environment() -> dict[str, str]:
        environment = {
            key: value
            for key, value in os.environ.items()
            if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "PYTHONPATH", "VIRTUAL_ENV"}
        }
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        return environment

    @staticmethod
    def _bounded_output(value: bytes | str) -> tuple[str, bool]:
        raw = value.encode("utf-8", errors="replace") if isinstance(value, str) else value
        truncated = len(raw) > MAX_TEST_OUTPUT_BYTES
        text = raw[:MAX_TEST_OUTPUT_BYTES].decode("utf-8", errors="replace")
        return SECRET_PATTERN.sub(lambda match: (match.group(1) or match.group(3) or "") + "[REDACTED]", text), truncated

    def _state(self, inputs: dict[str, Any], mission_id: str) -> _WorkspaceState:
        workspace_id = str(inputs.get("workspace_id") or self._mission_workspaces.get(mission_id) or "")
        if not workspace_id or workspace_id not in self._workspaces:
            raise ValueError("No open coding workspace exists for this mission")
        state = self._workspaces[workspace_id]
        if state.workspace.mission_id != mission_id:
            raise PermissionError("Coding workspace belongs to another mission")
        if state.workspace.state != "OPEN":
            raise RuntimeError("Coding workspace is closed")
        return state

    def _persist(self, state: _WorkspaceState, name: str, payload: Mapping[str, Any]) -> str:
        directory = Path(state.workspace.evidence_directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{int(time.time_ns())}-{name}.json"
        path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
        return str(path)

    @staticmethod
    def _hash_bytes(value: bytes) -> str:
        return hashlib.sha256(value).hexdigest()

    @staticmethod
    def _event(event_type: ExecutiveEvent | str, **details: Any) -> dict[str, Any]:
        event_type = ExecutiveProtocol.event_name(event_type)
        return {"event_type": event_type, "at": utc_now(), **details}

    @staticmethod
    def _result(
        state: str,
        output: Mapping[str, Any],
        evidence: Mapping[str, Any],
        events: list[dict[str, Any]],
        *,
        failure_reason: str | None = None,
    ) -> dict[str, Any]:
        return {
            "state": state,
            "output": dict(output),
            "evidence": {**dict(evidence), "events": events},
            "failure_reason": failure_reason,
        }
