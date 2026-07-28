"""Durable state and checkpoint ownership for FusionDesk missions."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Mapping


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class MissionState(str, Enum):
    CREATED = "CREATED"
    PLANNING = "PLANNING"
    RESOLVING_CAPABILITIES = "RESOLVING_CAPABILITIES"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    PAUSED = "PAUSED"
    RECOVERING = "RECOVERING"


TERMINAL_STATES = {MissionState.COMPLETED, MissionState.CANCELLED}
INCOMPLETE_STATES = {
    MissionState.CREATED,
    MissionState.PLANNING,
    MissionState.RESOLVING_CAPABILITIES,
    MissionState.WAITING_FOR_APPROVAL,
    MissionState.EXECUTING,
    MissionState.VERIFYING,
    MissionState.PAUSED,
    MissionState.RECOVERING,
}

TRANSITIONS: dict[MissionState, set[MissionState]] = {
    MissionState.CREATED: {MissionState.PLANNING, MissionState.CANCELLED, MissionState.FAILED, MissionState.RECOVERING},
    MissionState.PLANNING: {
        MissionState.RESOLVING_CAPABILITIES,
        MissionState.CANCELLED,
        MissionState.FAILED,
        MissionState.RECOVERING,
    },
    MissionState.RESOLVING_CAPABILITIES: {
        MissionState.EXECUTING,
        MissionState.WAITING_FOR_APPROVAL,
        MissionState.CANCELLED,
        MissionState.FAILED,
        MissionState.RECOVERING,
    },
    MissionState.WAITING_FOR_APPROVAL: {
        MissionState.EXECUTING,
        MissionState.CANCELLED,
        MissionState.FAILED,
        MissionState.PAUSED,
        MissionState.RECOVERING,
    },
    MissionState.EXECUTING: {
        MissionState.WAITING_FOR_APPROVAL,
        MissionState.VERIFYING,
        MissionState.PAUSED,
        MissionState.CANCELLED,
        MissionState.FAILED,
        MissionState.RECOVERING,
    },
    MissionState.VERIFYING: {
        MissionState.COMPLETED,
        MissionState.FAILED,
        MissionState.PAUSED,
        MissionState.CANCELLED,
        MissionState.RECOVERING,
    },
    MissionState.PAUSED: {
        MissionState.EXECUTING,
        MissionState.CANCELLED,
        MissionState.FAILED,
        MissionState.RECOVERING,
    },
    MissionState.RECOVERING: {
        MissionState.EXECUTING,
        MissionState.WAITING_FOR_APPROVAL,
        MissionState.PAUSED,
        MissionState.CANCELLED,
        MissionState.FAILED,
    },
    MissionState.FAILED: {MissionState.RECOVERING, MissionState.CANCELLED},
    MissionState.COMPLETED: set(),
    MissionState.CANCELLED: set(),
}

LEGACY_STATUS = {
    MissionState.CREATED: "created",
    MissionState.PLANNING: "planning",
    MissionState.RESOLVING_CAPABILITIES: "resolving_capabilities",
    MissionState.WAITING_FOR_APPROVAL: "waiting_for_approval",
    MissionState.EXECUTING: "executing",
    MissionState.VERIFYING: "verifying",
    MissionState.COMPLETED: "complete",
    MissionState.FAILED: "needs_review",
    MissionState.CANCELLED: "cancelled",
    MissionState.PAUSED: "paused",
    MissionState.RECOVERING: "recovering",
}


class MissionLifecycle:
    """Persist state transitions and resume checkpoints in the canonical mission record."""

    RECOVERABLE_STEP_TYPES = {
        "directory_list",
        "file_read",
        "memory_recall",
        "memory_retrieve",
        "research_search",
        "research_fetch_url",
        "research_extract",
        "research_synthesize",
        "local_api_get",
        "shell_command",
        "model_call",
        "judge",
        "capability_unavailable",
    }

    def __init__(self, memory_dir: Path | str):
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def initialize(self, mission: dict[str, Any]) -> dict[str, Any]:
        mission_id = str(mission.get("id") or mission.get("mission_id") or "").strip()
        if not mission_id:
            raise ValueError("mission_id is required")
        created_at = str(mission.get("created_at") or utc_now())
        reference = str(self.path_for(mission_id))
        mission.update(
            {
                "mission_id": mission_id,
                "created_at": created_at,
                "updated_at": created_at,
                "user_request": str(mission.get("user_request") or mission.get("user_goal") or ""),
                "current_state": MissionState.CREATED.value,
                "previous_state": None,
                "next_action": "plan mission",
                "capabilities_required": list(mission.get("capabilities_required") or []),
                "capabilities_selected": list(mission.get("capabilities_selected") or []),
                "runtime_steps": list(mission.get("runtime_steps") or []),
                "approval_status": mission.get("approval_status")
                or {"state": "NOT_REQUIRED", "step_id": None, "requested_at": None, "decided_at": None},
                "verification_status": mission.get("verification_status")
                or {"state": "PENDING", "verified_at": None},
                "evidence": list(mission.get("evidence") or []),
                "failures": list(mission.get("failures") or []),
                "dependencies": mission.get("dependencies")
                or {"capability": [], "credential": [], "approval": [], "external_result": []},
                "resume_point": mission.get("resume_point")
                or {"step_index": 0, "step_id": None, "reason": "mission created"},
                "memory_reference": str(mission.get("memory_reference") or reference),
                "browser_session": dict(mission.get("browser_session") or {}),
                "completed_browser_actions": list(mission.get("completed_browser_actions") or []),
                "pending_browser_action": mission.get("pending_browser_action"),
                "browser_evidence_references": list(mission.get("browser_evidence_references") or []),
                "browser_recovery_classification": str(mission.get("browser_recovery_classification") or "not_applicable"),
                "coding_workspace": dict(mission.get("coding_workspace") or {}),
                "coding_baseline_hashes": dict(mission.get("coding_baseline_hashes") or {}),
                "coding_baseline_git_status": list(mission.get("coding_baseline_git_status") or []),
                "coding_proposed_patch": dict(mission.get("coding_proposed_patch") or {}),
                "coding_applied_changes": list(mission.get("coding_applied_changes") or []),
                "coding_completed_tests": list(mission.get("coding_completed_tests") or []),
                "coding_failed_tests": list(mission.get("coding_failed_tests") or []),
                "coding_rollback_available": bool(mission.get("coding_rollback_available")),
                "coding_recovery_classification": str(mission.get("coding_recovery_classification") or "not_applicable"),
                "lifecycle_version": 1,
            }
        )
        mission["status"] = LEGACY_STATUS[MissionState.CREATED]
        self._append_event(mission, ExecutiveEvent.MISSION_CREATED, "Durable mission record created.")
        self.persist(mission)
        return mission

    def transition(
        self,
        mission: dict[str, Any],
        state: MissionState | str,
        *,
        next_action: str,
        reason: str = "",
        force: bool = False,
    ) -> dict[str, Any]:
        target = MissionState(state)
        current = MissionState(str(mission.get("current_state") or MissionState.CREATED.value))
        if target == current:
            mission["next_action"] = next_action
            mission["updated_at"] = utc_now()
            self.persist(mission)
            return mission
        if not force and target not in TRANSITIONS[current]:
            raise ValueError(f"Invalid mission transition: {current.value} -> {target.value}")
        mission["previous_state"] = current.value
        mission["current_state"] = target.value
        mission["status"] = LEGACY_STATUS[target]
        mission["next_action"] = next_action
        mission["updated_at"] = utc_now()
        event_name = self._event_for_state(target)
        self._append_event(
            mission,
            ExecutiveEvent.MISSION_STATE_CHANGED,
            f"Mission state changed from {current.value} to {target.value}.",
            from_state=current.value,
            to_state=target.value,
            reason=reason or None,
        )
        if event_name:
            self._append_event(mission, event_name, reason or f"Mission entered {target.value}.")
        self.persist(mission)
        return mission

    def checkpoint_before_step(self, mission: dict[str, Any], step_index: int) -> dict[str, Any]:
        steps = mission.get("runtime_steps") or []
        step = steps[step_index]
        step["status"] = "executing"
        step["started_at"] = utc_now()
        step["execution_attempt"] = int(step.get("execution_attempt") or 0) + 1
        mission["resume_point"] = {
            "step_index": step_index,
            "step_id": step.get("step_id"),
            "reason": "runtime invocation checkpoint",
        }
        mission["next_action"] = f"complete runtime step {step.get('step_id')}"
        if step.get("step_type") == "browser_action":
            mission["pending_browser_action"] = {
                "step_id": step.get("step_id"),
                "action_id": (step.get("inputs") or {}).get("action_id") or step.get("step_id"),
                "action_type": (step.get("inputs") or {}).get("action_type"),
            }
        if step.get("step_type") == "coding_operation":
            operation = str((step.get("inputs") or {}).get("operation") or "")
            mission["pending_coding_operation"] = {"step_id": step.get("step_id"), "operation": operation}
            if operation == "coding.patch.apply":
                mission["coding_recovery_classification"] = "requires_reconciliation"
        mission["updated_at"] = utc_now()
        self.persist(mission)
        return step

    def checkpoint_after_step(
        self,
        mission: dict[str, Any],
        step_index: int,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        steps = mission.get("runtime_steps") or []
        steps[step_index] = result
        state = str((result.get("verification") or {}).get("state") or "UNVERIFIABLE")
        mission.setdefault("evidence", []).append(
            {
                "step_id": result.get("step_id"),
                "capability_used": (result.get("verification") or {}).get("capability_used"),
                "verification_state": state,
                "proof": result.get("proof"),
                "recorded_at": utc_now(),
            }
        )
        next_index = step_index + 1
        mission["resume_point"] = {
            "step_index": next_index,
            "step_id": steps[next_index].get("step_id") if next_index < len(steps) else None,
            "reason": "previous step checkpointed",
        }
        mission["updated_at"] = utc_now()
        if result.get("step_type") == "browser_action":
            output = result.get("output") if isinstance(result.get("output"), Mapping) else {}
            proof = result.get("proof") if isinstance(result.get("proof"), Mapping) else {}
            action_type = str(proof.get("browser_action_type") or "")
            if result.get("status") == "completed":
                action_id = str(proof.get("browser_action_id") or result.get("step_id") or "")
                if action_id and action_id not in mission["completed_browser_actions"]:
                    mission["completed_browser_actions"].append(action_id)
                mission["pending_browser_action"] = None
            session = proof.get("session") if isinstance(proof.get("session"), Mapping) else {}
            after = proof.get("after_observation") if isinstance(proof.get("after_observation"), Mapping) else {}
            if session:
                mission["browser_session"] = dict(session)
            if after:
                mission.setdefault("browser_session", {}).update(
                    {"current_url": after.get("url"), "title": after.get("title"), "updated_at": after.get("observed_at")}
                )
            if action_type == "SESSION_CLOSE" and result.get("status") == "completed":
                mission.setdefault("browser_session", {})["state"] = "CLOSED"
                mission["browser_recovery_classification"] = "not_applicable"
            elif mission.get("browser_session"):
                mission["browser_recovery_classification"] = "restart-required"
            screenshot = proof.get("screenshot_path")
            if screenshot and screenshot not in mission["browser_evidence_references"]:
                mission["browser_evidence_references"].append(screenshot)
        if result.get("step_type") == "coding_operation":
            proof = result.get("proof") if isinstance(result.get("proof"), Mapping) else {}
            output = result.get("output") if isinstance(result.get("output"), Mapping) else {}
            operation = str(proof.get("coding_operation") or proof.get("operation") or "")
            mission["pending_coding_operation"] = None
            if operation == "coding.workspace.create":
                mission["coding_workspace"] = {
                    "workspace_id": proof.get("workspace_id"),
                    "evidence_directory": proof.get("evidence_directory"),
                }
                mission["coding_baseline_hashes"] = dict(proof.get("baseline_hashes") or {})
                mission["coding_baseline_git_status"] = list(proof.get("baseline_git_status") or [])
            elif operation == "coding.patch.propose":
                mission["coding_proposed_patch"] = dict(output.get("patch") or {})
            elif operation == "coding.patch.apply" and result.get("status") == "completed":
                mission["coding_applied_changes"] = list(output.get("files_changed") or [])
                mission["coding_rollback_available"] = bool(proof.get("rollback_available"))
                mission["coding_recovery_classification"] = "rollback_available"
            elif operation == "test.run":
                target = "coding_completed_tests" if result.get("status") == "completed" else "coding_failed_tests"
                mission.setdefault(target, []).append(
                    {"step_id": result.get("step_id"), "command": proof.get("command"), "exit_code": proof.get("exit_code")}
                )
            elif operation == "coding.rollback" and result.get("status") == "completed":
                mission["coding_rollback_available"] = False
                mission["coding_recovery_classification"] = "safe_to_resume"
        if result.get("status") == "waiting_for_approval":
            mission["approval_status"] = {
                "state": "PENDING",
                "step_id": result.get("step_id"),
                "approval_type": (result.get("proof") or {}).get("approval_type"),
                "reason": result.get("error"),
                "requested_at": utc_now(),
                "decided_at": None,
            }
            mission.setdefault("dependencies", {}).setdefault("approval", [])
            if result.get("step_id") not in mission["dependencies"]["approval"]:
                mission["dependencies"]["approval"].append(result.get("step_id"))
            mission["resume_point"] = {
                "step_index": step_index,
                "step_id": result.get("step_id"),
                "reason": "waiting for approval",
            }
            self.transition(
                mission,
                MissionState.WAITING_FOR_APPROVAL,
                next_action=f"approve, reject, or cancel step {result.get('step_id')}",
                reason=result.get("error") or "Human approval required.",
            )
        else:
            self.persist(mission)
        return result

    def grant_approval(self, mission: dict[str, Any], *, approved_by: str) -> dict[str, Any]:
        if MissionState(str(mission.get("current_state"))) is not MissionState.WAITING_FOR_APPROVAL:
            raise ValueError("Mission is not waiting for approval.")
        approval = mission.get("approval_status") or {}
        step_id = approval.get("step_id")
        step = next((item for item in mission.get("runtime_steps") or [] if item.get("step_id") == step_id), None)
        if not step:
            raise ValueError("Approval resume step is missing from the mission record.")
        if approval.get("state") == "GRANTED":
            raise ValueError("Approval has already been granted.")
        approval.update(
            {
                "state": "GRANTED",
                "approved_by": str(approved_by or "").strip(),
                "decided_at": utc_now(),
            }
        )
        if not approval["approved_by"]:
            raise ValueError("approved_by is required")
        step["approval_granted"] = True
        step["status"] = "pending"
        step["output"] = None
        step["error"] = None
        step["proof"] = {}
        mission["approval_status"] = approval
        mission.setdefault("dependencies", {}).setdefault("approval", [])
        mission["dependencies"]["approval"] = [
            item for item in mission["dependencies"]["approval"] if item != step_id
        ]
        self.transition(
            mission,
            MissionState.EXECUTING,
            next_action=f"resume step {step_id}",
            reason=f"Approval granted by {approval['approved_by']}.",
        )
        self._append_event(mission, ExecutiveEvent.MISSION_RESUMED, f"Mission resumed from approval checkpoint {step_id}.")
        self.persist(mission)
        return mission

    def reject_approval(self, mission: dict[str, Any], *, rejected_by: str, reason: str) -> dict[str, Any]:
        if MissionState(str(mission.get("current_state"))) is not MissionState.WAITING_FOR_APPROVAL:
            raise ValueError("Mission is not waiting for approval.")
        actor = str(rejected_by or "").strip()
        if not actor:
            raise ValueError("rejected_by is required")
        mission["approval_status"] = {
            **(mission.get("approval_status") or {}),
            "state": "REJECTED",
            "rejected_by": actor,
            "reason": str(reason or "Approval rejected."),
            "decided_at": utc_now(),
        }
        return self.cancel(mission, reason=mission["approval_status"]["reason"], cancellation_type="user")

    def pause(self, mission: dict[str, Any], *, reason: str) -> dict[str, Any]:
        return self.transition(
            mission,
            MissionState.PAUSED,
            next_action="resume or cancel mission",
            reason=reason or "Mission paused.",
        )

    def cancel(
        self,
        mission: dict[str, Any],
        *,
        reason: str,
        cancellation_type: str = "user",
    ) -> dict[str, Any]:
        state = MissionState(str(mission.get("current_state")))
        if state in TERMINAL_STATES:
            raise ValueError(f"Cannot cancel mission in terminal state {state.value}.")
        failure = {
            "type": f"{cancellation_type}_cancellation",
            "reason": str(reason or "Mission cancelled."),
            "at": utc_now(),
        }
        mission.setdefault("failures", []).append(failure)
        return self.transition(
            mission,
            MissionState.CANCELLED,
            next_action="none",
            reason=failure["reason"],
        )

    def recover(self, mission: dict[str, Any]) -> dict[str, Any]:
        state = MissionState(str(mission.get("current_state") or MissionState.CREATED.value))
        origin_state = state
        if state is MissionState.RECOVERING and mission.get("previous_state"):
            try:
                origin_state = MissionState(str(mission["previous_state"]))
            except ValueError:
                origin_state = state
        if state not in INCOMPLETE_STATES and state is not MissionState.FAILED:
            return mission
        self.transition(
            mission,
            MissionState.RECOVERING,
            next_action="inspect durable checkpoint",
            reason=f"Detected incomplete mission in {state.value} after restart.",
            force=state is MissionState.RECOVERING,
        )
        steps = mission.get("runtime_steps") or []
        first_incomplete = self._first_incomplete_step(steps)
        if first_incomplete is None:
            if origin_state in {MissionState.CREATED, MissionState.PLANNING, MissionState.RESOLVING_CAPABILITIES}:
                mission["recovery_decision"] = "fail_safely"
                mission.setdefault("failures", []).append(
                    {
                        "type": "missing_runtime_checkpoint",
                        "reason": "Mission restarted before an executable runtime checkpoint was persisted.",
                        "at": utc_now(),
                    }
                )
                self.transition(
                    mission,
                    MissionState.FAILED,
                    next_action="review saved request and start a new planning decision",
                    reason="No executable checkpoint exists; automatic resume is unsafe.",
                )
                return mission
            mission["recovery_decision"] = "verify"
            mission["next_action"] = "resume verification"
            self._append_event(mission, ExecutiveEvent.MISSION_RECOVERED, "All runtime steps were already verified; resume verification.")
            self.persist(mission)
            return mission
        index, step = first_incomplete
        mission["resume_point"] = {
            "step_index": index,
            "step_id": step.get("step_id"),
            "reason": "restart recovery",
        }
        browser_session = mission.get("browser_session") if isinstance(mission.get("browser_session"), Mapping) else {}
        if browser_session.get("session_id") and browser_session.get("state") != "CLOSED":
            action_type = str(((step.get("inputs") or {}) if isinstance(step.get("inputs"), Mapping) else {}).get("action_type") or "")
            if step.get("status") == "executing" and action_type == "CLICK":
                mission["browser_recovery_classification"] = "failed"
                mission["recovery_decision"] = "fail_safely"
                self.transition(
                    mission,
                    MissionState.FAILED,
                    next_action="inspect click evidence and start a new browser session manually",
                    reason="Interrupted browser click is ambiguous and will never be replayed automatically.",
                )
                return mission
            mission["browser_recovery_classification"] = "restart-required"
            mission["recovery_decision"] = "restart-required"
            self.transition(
                mission,
                MissionState.PAUSED,
                next_action="start a new browser session and resume from a reviewed checkpoint",
                reason="Process-local browser session did not survive restart; automatic action replay is unsafe.",
            )
            return mission
        inputs = step.get("inputs") if isinstance(step.get("inputs"), Mapping) else {}
        coding_operation = str(inputs.get("operation") or "") if step.get("step_type") == "coding_operation" else ""
        if step.get("status") == "executing" and coding_operation == "coding.patch.apply":
            mission["coding_recovery_classification"] = (
                "rollback_available" if mission.get("coding_rollback_available") else "requires_reconciliation"
            )
            mission["recovery_decision"] = "fail_safely"
            self.transition(
                mission,
                MissionState.FAILED,
                next_action="inspect actual hashes and diff, then reconcile or roll back",
                reason="Interrupted patch application is never replayed automatically.",
            )
            return mission
        if step.get("status") == "waiting_for_approval" or (mission.get("approval_status") or {}).get("state") == "PENDING":
            mission["recovery_decision"] = "wait_for_approval"
            self.transition(
                mission,
                MissionState.WAITING_FOR_APPROVAL,
                next_action=f"approve, reject, or cancel step {step.get('step_id')}",
                reason="Recovered pending approval checkpoint.",
            )
            self._append_event(mission, ExecutiveEvent.MISSION_RECOVERED, "Recovered mission at approval checkpoint.")
            self.persist(mission)
            return mission
        safe_coding_operation = coding_operation in {
            "coding.inspect",
            "coding.diff.inspect",
            "test.run",
            "coding.workspace.close",
        }
        if step.get("status") == "executing" and step.get("step_type") not in self.RECOVERABLE_STEP_TYPES and not safe_coding_operation:
            mission["recovery_decision"] = "fail_safely"
            mission.setdefault("failures", []).append(
                {
                    "type": "ambiguous_interrupted_side_effect",
                    "step_id": step.get("step_id"),
                    "reason": "Interrupted side effect cannot be retried without evidence of its outcome.",
                    "at": utc_now(),
                }
            )
            self.transition(
                mission,
                MissionState.FAILED,
                next_action="inspect side effect evidence and decide manually",
                reason="Recovery failed safely to prevent duplicate execution.",
            )
            return mission
        step["status"] = "pending"
        mission["recovery_decision"] = "resume"
        mission["next_action"] = f"resume step {step.get('step_id')}"
        self._append_event(mission, ExecutiveEvent.MISSION_RECOVERED, f"Recovered resumable checkpoint {step.get('step_id')}.")
        self.persist(mission)
        return mission

    def recover_incomplete(self) -> list[dict[str, Any]]:
        recovered = []
        for mission in self.iter_missions():
            state_value = mission.get("current_state")
            if not state_value:
                continue
            try:
                state = MissionState(str(state_value))
            except ValueError:
                continue
            if state in INCOMPLETE_STATES:
                recovered.append(self.recover(mission))
        return recovered

    def refresh_control_state(self, mission: dict[str, Any]) -> MissionState:
        mission_id = str(mission.get("id") or mission.get("mission_id") or "")
        loaded = self.load(mission_id)
        if loaded:
            loaded_state = MissionState(str(loaded.get("current_state") or MissionState.CREATED.value))
            if loaded_state in {MissionState.CANCELLED, MissionState.PAUSED}:
                mission.clear()
                mission.update(loaded)
                return loaded_state
        return MissionState(str(mission.get("current_state") or MissionState.CREATED.value))

    def persist(self, mission: Mapping[str, Any]) -> str:
        mission_id = str(mission.get("mission_id") or mission.get("id") or "").strip()
        if not mission_id:
            raise ValueError("mission_id is required")
        target = Path(str(mission.get("memory_reference") or self.path_for(mission_id)))
        target = target.expanduser().resolve()
        root = self.memory_dir.expanduser().resolve()
        if target != root and root not in target.parents:
            raise PermissionError(f"Mission memory reference escapes configured Flint directory: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        rendered = json.dumps(dict(mission), indent=2, sort_keys=True) + "\n"
        with self._lock:
            fd, temporary = tempfile.mkstemp(prefix=f".{mission_id}-", suffix=".tmp", dir=str(target.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(rendered)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, target)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        return str(target)

    def load(self, mission_id: str) -> dict[str, Any] | None:
        target = self.path_for(mission_id)
        if target.exists():
            return self._read(target)
        for mission in self.iter_missions():
            if mission.get("id") == mission_id or mission.get("mission_id") == mission_id:
                return mission
        return None

    def iter_missions(self) -> Iterable[dict[str, Any]]:
        if not self.memory_dir.exists():
            return []
        rows = []
        for path in sorted(self.memory_dir.glob("*.json"), reverse=True):
            mission = self._read(path)
            if mission:
                mission.setdefault("memory_reference", str(path))
                rows.append(mission)
        return rows

    def path_for(self, mission_id: str) -> Path:
        safe_id = "".join(character for character in str(mission_id) if character.isalnum() or character in {"-", "_"})
        if not safe_id:
            raise ValueError("mission_id contains no safe filename characters")
        return self.memory_dir / f"{safe_id}.json"

    @staticmethod
    def _first_incomplete_step(steps: list[dict[str, Any]]) -> tuple[int, dict[str, Any]] | None:
        for index, step in enumerate(steps):
            verified = str((step.get("verification") or {}).get("state") or "") == "VERIFIED"
            if step.get("status") == "completed" and verified:
                continue
            return index, step
        return None

    @staticmethod
    def _event_for_state(state: MissionState) -> str | None:
        return {
            MissionState.WAITING_FOR_APPROVAL: ExecutiveEvent.MISSION_WAITING_APPROVAL,
            MissionState.COMPLETED: ExecutiveEvent.MISSION_COMPLETED,
            MissionState.FAILED: ExecutiveEvent.MISSION_FAILED,
            MissionState.CANCELLED: ExecutiveEvent.MISSION_CANCELLED,
        }.get(state)

    @staticmethod
    def _append_event(mission: dict[str, Any], stage: ExecutiveEvent | str, message: str, **metadata: Any) -> None:
        stage = ExecutiveProtocol.event_name(stage)
        event = {"at": utc_now(), "stage": stage, "type": stage, "message": message}
        event.update({key: value for key, value in metadata.items() if value is not None})
        mission.setdefault("progress_events", []).append(event)

    @staticmethod
    def _read(path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if isinstance(data, dict):
            data.setdefault("memory_reference", str(path))
            return data
        return None


__all__ = ["INCOMPLETE_STATES", "MissionLifecycle", "MissionState", "TERMINAL_STATES"]
