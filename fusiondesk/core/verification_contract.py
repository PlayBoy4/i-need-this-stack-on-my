"""Evidence-based completion contracts for FusionDesk runtime executions."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Mapping, Sequence


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class VerificationState(str, Enum):
    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    FAILED = "FAILED"
    UNVERIFIABLE = "UNVERIFIABLE"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"


@dataclass(frozen=True)
class FailureReason:
    code: str
    message: str
    evidence_key: str = ""
    requires_human_review: bool = False


@dataclass(frozen=True)
class VerificationEvidence:
    evidence_type: str
    source: str
    data: Mapping[str, Any]
    collected_at: str = field(default_factory=_utc_now)


@dataclass(frozen=True)
class VerificationRequest:
    mission_id: str
    capability_used: str
    runtime_used: str
    input_summary: Mapping[str, Any]
    expected_result: Mapping[str, Any]
    actual_result: Mapping[str, Any]
    evidence: Sequence[VerificationEvidence]
    verification_method: str
    approval_required: bool = False


@dataclass(frozen=True)
class VerificationResult:
    mission_id: str
    capability_used: str
    runtime_used: str
    input_summary: Mapping[str, Any]
    expected_result: Mapping[str, Any]
    actual_result: Mapping[str, Any]
    evidence: Sequence[VerificationEvidence]
    verification_method: str
    confidence: float
    verified_at: str
    state: VerificationState
    failure_reasons: Sequence[FailureReason] = ()
    events: Sequence[Mapping[str, Any]] = ()

    @property
    def verified(self) -> bool:
        return self.state is VerificationState.VERIFIED

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["state"] = self.state.value
        payload["evidence"] = list(payload["evidence"])
        payload["failure_reasons"] = list(payload["failure_reasons"])
        payload["events"] = list(payload["events"])
        return payload


class VerificationContract:
    """Validate execution claims against runtime evidence, never output alone."""

    def request_from_execution(
        self,
        step: Mapping[str, Any],
        execution: Mapping[str, Any],
        *,
        mission: Mapping[str, Any] | None = None,
        seat_plan: Mapping[str, Any] | None = None,
    ) -> VerificationRequest:
        mission_data = mission or {}
        proof = execution.get("proof") if isinstance(execution.get("proof"), Mapping) else {}
        raw_output = execution.get("output")
        output = dict(raw_output) if isinstance(raw_output, Mapping) else {"text": str(raw_output or "")}
        capability = str(
            step.get("capability_id")
            or self._capability_for_step(str(step.get("step_type") or step.get("type") or ""), step)
        )
        runtime = str(proof.get("runtime") or step.get("runtime") or "unknown")
        contract = step.get("capability_contract")
        contract_data = contract if isinstance(contract, Mapping) else {}
        verification_method = str(
            step.get("verification_method")
            or contract_data.get("verification_method")
            or self._method_for_capability(capability)
        )
        inputs = step.get("inputs") if isinstance(step.get("inputs"), Mapping) else {}
        expected = self._expected_result(capability, step, inputs)
        requested_model = self._requested_model(step, seat_plan or {})
        actual = {
            "status": execution.get("status"),
            "output": output,
            "error": execution.get("error"),
        }
        if capability in {"model.generate", "model.route", "model.compare", "judge.verify"}:
            actual["model_truth"] = self._model_truth(requested_model, output, proof)
        evidence_items = [
            VerificationEvidence(
                evidence_type="runtime_proof",
                source=runtime,
                data={"proof": dict(proof), "output": output},
            )
        ]
        reality_context = mission_data.get("reality_context")
        if isinstance(reality_context, Mapping):
            evidence_items.append(
                VerificationEvidence(
                    evidence_type="reality_context",
                    source=str(reality_context.get("collector") or "RealityContextCollector"),
                    data={
                        "reality_context": {
                            "context_collected_at": reality_context.get("context_collected_at"),
                            "collector": reality_context.get("collector"),
                            "collector_failures": list(reality_context.get("collector_failures") or []),
                        }
                    },
                )
            )
        return VerificationRequest(
            mission_id=str(mission_data.get("id") or step.get("mission_id") or "runtime-direct"),
            capability_used=capability,
            runtime_used=runtime,
            input_summary=self._input_summary(inputs),
            expected_result=expected,
            actual_result=actual,
            evidence=tuple(evidence_items),
            verification_method=verification_method,
            approval_required=bool(step.get("approval_required") or contract_data.get("approval_required")),
        )

    def verify(self, request: VerificationRequest) -> VerificationResult:
        started_at = _utc_now()
        events: list[dict[str, Any]] = [
            self._event(ExecutiveEvent.VERIFICATION_STARTED, request, started_at),
        ]
        evidence_data = self._evidence_data(request.evidence)
        if evidence_data:
            events.append(
                self._event(
                    ExecutiveEvent.VERIFICATION_EVIDENCE_COLLECTED,
                    request,
                    _utc_now(),
                    evidence_count=len(request.evidence),
                )
            )

        status = str(request.actual_result.get("status") or "")
        if status == "waiting_for_approval" or (
            request.approval_required and status not in {"completed", "failed"}
        ):
            state = VerificationState.REQUIRES_HUMAN_REVIEW
            reasons = [
                FailureReason(
                    "approval_required",
                    "Execution requires explicit human approval.",
                    "approval_required",
                    True,
                )
            ]
            confidence = 1.0
        elif status == "failed":
            state = VerificationState.FAILED
            reasons = [
                FailureReason(
                    "execution_failed",
                    str(request.actual_result.get("error") or "Runtime execution failed."),
                    "actual_result.status",
                )
            ]
            confidence = 1.0
        elif not evidence_data or not evidence_data.get("proof"):
            state = VerificationState.UNVERIFIABLE
            reasons = [
                FailureReason(
                    "missing_evidence",
                    "No runtime proof was supplied for the completion claim.",
                    "evidence",
                )
            ]
            confidence = 0.0
        else:
            state, reasons, confidence = self._verify_capability(request, evidence_data)

        verified_at = _utc_now()
        event_name = {
            VerificationState.VERIFIED: ExecutiveEvent.VERIFICATION_PASSED,
            VerificationState.REQUIRES_HUMAN_REVIEW: ExecutiveEvent.VERIFICATION_REQUIRES_REVIEW,
            VerificationState.PARTIALLY_VERIFIED: ExecutiveEvent.VERIFICATION_REQUIRES_REVIEW,
            VerificationState.FAILED: ExecutiveEvent.VERIFICATION_FAILED,
            VerificationState.UNVERIFIABLE: ExecutiveEvent.VERIFICATION_FAILED,
        }[state]
        events.append(self._event(event_name, request, verified_at, state=state.value))
        return VerificationResult(
            mission_id=request.mission_id,
            capability_used=request.capability_used,
            runtime_used=request.runtime_used,
            input_summary=request.input_summary,
            expected_result=request.expected_result,
            actual_result=request.actual_result,
            evidence=request.evidence,
            verification_method=request.verification_method,
            confidence=confidence,
            verified_at=verified_at,
            state=state,
            failure_reasons=tuple(reasons),
            events=tuple(events),
        )

    def _verify_capability(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        capability = request.capability_used
        if capability.startswith("file."):
            return self._verify_filesystem(request, evidence)
        if capability in {"process.run", "repository.inspect"}:
            return self._verify_shell(request, evidence)
        if capability == "repository.analyze":
            return self._verify_repository_analysis(evidence)
        if capability in {"model.generate", "model.route", "model.compare", "judge.verify"}:
            return self._verify_model(request, evidence)
        if capability in {"memory.save", "memory.recall", "memory.retrieve"}:
            return self._verify_memory(request, evidence)
        if capability.startswith("research."):
            return self._verify_research(request, evidence)
        if capability == "browser.open":
            return self._verify_browser(evidence)
        if capability.startswith("browser."):
            return self._verify_browser_control(request, evidence)
        if capability.startswith("coding."):
            return self._verify_coding(request, evidence)
        if capability == "test.run":
            return self._verify_test(evidence)
        if capability == "local_api.get":
            return self._verify_local_api(evidence)
        if capability.startswith("design."):
            return self._verify_design(evidence)
        return (
            VerificationState.UNVERIFIABLE,
            [
                FailureReason(
                    "missing_verifier",
                    f"No verifier is registered for capability {capability!r}.",
                    "capability_used",
                )
            ],
            0.0,
        )

    def _verify_filesystem(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        failures: list[FailureReason] = []
        if not proof.get("path"):
            failures.append(FailureReason("missing_path", "Filesystem proof has no path.", "proof.path"))
        if proof.get("exists") is not True:
            failures.append(FailureReason("file_missing", "Verified filesystem path does not exist.", "proof.exists"))
        expected_content = request.expected_result.get("content")
        if expected_content is not None and output.get("content") != expected_content:
            failures.append(
                FailureReason("content_mismatch", "Filesystem content does not match the expected result.", "output.content")
            )
        expected_checksum = request.expected_result.get("sha256")
        if expected_checksum and proof.get("sha256") != expected_checksum:
            failures.append(
                FailureReason("checksum_mismatch", "Filesystem checksum does not match the expected value.", "proof.sha256")
            )
        if request.capability_used == "file.search" and "entry_count" not in proof:
            failures.append(
                FailureReason("missing_listing_proof", "Directory listing did not record an entry count.", "proof.entry_count")
            )
        return self._strict_result(failures)

    def _verify_coding(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        failures: list[FailureReason] = []
        capability = request.capability_used
        if not proof.get("workspace_id"):
            failures.append(FailureReason("coding_workspace_missing", "Coding workspace ID was not recorded.", "proof.workspace_id"))
        if capability == "coding.workspace.create":
            if not proof.get("baseline_hashes") or "baseline_git_status" not in proof:
                failures.append(FailureReason("coding_baseline_missing", "Baseline hashes and Git status are required.", "proof"))
        elif capability == "coding.inspect":
            if not isinstance(proof.get("files"), list) or not proof.get("files"):
                failures.append(FailureReason("coding_inspection_missing", "Inspected file evidence is required.", "proof.files"))
        elif capability == "coding.patch.propose":
            if not proof.get("unified_diff") or not proof.get("target_files"):
                failures.append(FailureReason("patch_proposal_missing", "Declared files and unified diff are required.", "proof"))
        elif capability == "coding.patch.apply":
            for key in ("before_hashes", "after_hashes", "actual_diff"):
                if not proof.get(key):
                    failures.append(FailureReason("patch_evidence_missing", f"Patch proof field {key!r} is required.", f"proof.{key}"))
            if proof.get("unexpected_files"):
                failures.append(FailureReason("undeclared_change", "Patch changed undeclared files.", "proof.unexpected_files"))
            if proof.get("readback_verified") is not True or proof.get("evidence_persisted") is not True:
                failures.append(FailureReason("patch_readback_unproven", "Patch read-back and persisted evidence are required.", "proof"))
        elif capability == "coding.diff.inspect":
            if proof.get("declared_scope_only") is not True:
                failures.append(FailureReason("diff_scope_mismatch", "Actual diff exceeds declared mission scope.", "proof"))
        elif capability == "coding.rollback":
            if proof.get("unresolved_files") or proof.get("unrelated_files_preserved") is not True:
                failures.append(FailureReason("rollback_incomplete", "Rollback did not prove mission-only restoration.", "proof"))
            if proof.get("restored_hashes") != proof.get("baseline_hashes"):
                failures.append(FailureReason("rollback_hash_mismatch", "Restored hashes do not match baseline hashes.", "proof.restored_hashes"))
        elif capability == "coding.workspace.close" and proof.get("closed") is not True:
            failures.append(FailureReason("workspace_not_closed", "Coding workspace close was not proven.", "proof.closed"))
        return self._strict_result(failures)

    def _verify_test(self, evidence: Mapping[str, Any]) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        failures: list[FailureReason] = []
        required = ("command", "exit_code", "expected_exit_code", "stdout", "stderr", "timed_out", "evidence_hash")
        for key in required:
            if key not in proof:
                failures.append(FailureReason("test_evidence_missing", f"Test proof field {key!r} is required.", f"proof.{key}"))
        if proof.get("allowlist_accepted") is not True or proof.get("process_started") is not True:
            failures.append(FailureReason("test_runtime_unproven", "Allowlist acceptance and process start are required.", "proof"))
        if proof.get("timed_out") is not False:
            failures.append(FailureReason("test_timeout", "Test command timed out.", "proof.timed_out"))
        if proof.get("exit_code") != proof.get("expected_exit_code") or proof.get("expected_outcome_satisfied") is not True:
            failures.append(FailureReason("test_exit_mismatch", "Test exit code did not match the expected outcome.", "proof.exit_code"))
        if proof.get("shell") is not False or proof.get("evidence_persisted") is not True:
            failures.append(FailureReason("unsafe_test_runtime", "Tests require argument-array execution and persisted evidence.", "proof"))
        return self._strict_result(failures)

    def _verify_shell(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        failures: list[FailureReason] = []
        if not proof.get("command"):
            failures.append(FailureReason("command_not_recorded", "Executed command was not recorded.", "proof.command"))
        if proof.get("exit_code") != 0:
            failures.append(FailureReason("nonzero_exit", "Shell command did not exit successfully.", "proof.exit_code"))
        if "stdout" not in proof or "stderr" not in proof:
            failures.append(
                FailureReason("output_not_captured", "Shell stdout and stderr were not both captured.", "proof")
            )
        if request.capability_used == "repository.inspect":
            if request.runtime_used != "safe_shell":
                failures.append(
                    FailureReason("unsafe_repository_runtime", "Repository inspection did not use safe_shell.", "runtime_used")
                )
            if not request.input_summary.get("command"):
                failures.append(
                    FailureReason("inspection_source_missing", "Repository inspection source was not recorded.", "input_summary.command")
                )
        return self._strict_result(failures)

    def _verify_repository_analysis(
        self,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        chunks = output.get("chunks") if isinstance(output, Mapping) else []
        files = output.get("files_read") if isinstance(output, Mapping) else []
        failures: list[FailureReason] = []
        if proof.get("runtime") != "repository_analysis":
            failures.append(
                FailureReason(
                    "repository_runtime_invalid",
                    "Repository analysis did not use the bounded repository runtime.",
                    "proof.runtime",
                )
            )
        if not files or proof.get("files_read") != len(files):
            failures.append(
                FailureReason(
                    "repository_files_missing",
                    "Repository analysis did not record source file evidence.",
                    "output.files_read",
                )
            )
        if not chunks or proof.get("chunk_count") != len(chunks):
            failures.append(
                FailureReason(
                    "repository_chunks_missing",
                    "Repository analysis did not produce source chunks.",
                    "output.chunks",
                )
            )
        if proof.get("source_content_included") is not True:
            failures.append(
                FailureReason(
                    "repository_content_missing",
                    "Repository chunk content was not included in evidence.",
                    "proof.source_content_included",
                )
            )
        if proof.get("sensitive_paths_excluded") is not True:
            failures.append(
                FailureReason(
                    "repository_exclusion_unproven",
                    "Sensitive repository paths were not proven excluded.",
                    "proof.sensitive_paths_excluded",
                )
            )
        for chunk in chunks or []:
            content = str(chunk.get("content") or "")
            path = str(chunk.get("path") or "")
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if not path or not content:
                failures.append(
                    FailureReason(
                        "repository_chunk_incomplete",
                        "A repository chunk lacks path or source content.",
                        "output.chunks",
                    )
                )
                continue
            if digest != chunk.get("sha256"):
                failures.append(
                    FailureReason(
                        "repository_chunk_hash_mismatch",
                        f"Repository chunk hash does not match content for {path}.",
                        "output.chunks.sha256",
                    )
                )
            if not chunk.get("start_line") or not chunk.get("end_line"):
                failures.append(
                    FailureReason(
                        "repository_line_range_missing",
                        f"Repository chunk line range is missing for {path}.",
                        "output.chunks",
                    )
                )
            lowered = path.casefold()
            if lowered == ".env" or lowered.startswith(".env.") or "phone/claude-screen-to-phone" in lowered:
                failures.append(
                    FailureReason(
                        "repository_sensitive_path_included",
                        f"Sensitive or excluded path entered repository evidence: {path}.",
                        "output.chunks.path",
                    )
                )
        manifest = str(proof.get("manifest_sha256") or "")
        if len(manifest) != 64:
            failures.append(
                FailureReason(
                    "repository_manifest_missing",
                    "Repository evidence manifest SHA-256 is missing.",
                    "proof.manifest_sha256",
                )
            )
        return self._strict_result(failures)

    def _verify_model(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        truth = request.actual_result.get("model_truth")
        truth_data = truth if isinstance(truth, Mapping) else {}
        failures: list[FailureReason] = []
        partial: list[FailureReason] = []
        for key in (
            "requested_model",
            "selected_model",
            "actual_model",
            "provider",
            "health_state",
            "fallback",
            "fallback_reason",
            "substitution_type",
            "substitution_reason",
        ):
            if key not in truth_data:
                failures.append(FailureReason("model_truth_missing", f"Model truth field {key!r} is missing.", f"model_truth.{key}"))
        if not truth_data.get("selected_model") or not truth_data.get("actual_model"):
            failures.append(
                FailureReason("model_identity_missing", "Selected and actual model identities are required.", "model_truth")
            )
        if not truth_data.get("provider"):
            failures.append(
                FailureReason("model_provider_missing", "Model provider/connector identity is required.", "model_truth.provider")
            )
        if not output.get("text"):
            failures.append(FailureReason("model_response_missing", "Model produced no response text.", "output.text"))
        if proof.get("ok") is not True:
            failures.append(FailureReason("model_execution_failed", "Model runtime did not report success.", "proof.ok"))
        if truth_data.get("fallback") and not truth_data.get("fallback_reason"):
            partial.append(
                FailureReason("fallback_reason_missing", "A model fallback occurred without a recorded reason.", "model_truth.fallback_reason")
            )
        selected = truth_data.get("selected_model")
        actual = truth_data.get("actual_model")
        if selected and actual and selected != actual:
            if truth_data.get("substitution_type") not in {
                "fallback",
                "retry",
                "manual_override",
                "unavailable_model",
                "policy_restriction",
                "provider_normalization",
                "alias_resolution",
            }:
                failures.append(
                    FailureReason(
                        "model_substitution_unclassified",
                        "Actual model differs from selected model without an allowed substitution classification.",
                        "model_truth.substitution_type",
                    )
                )
            if not truth_data.get("substitution_reason"):
                failures.append(
                    FailureReason(
                        "model_substitution_reason_missing",
                        "Actual model differs from selected model without an exact reason.",
                        "model_truth.substitution_reason",
                    )
                )
        if request.capability_used in {"model.compare", "judge.verify"} and not output.get("text"):
            failures.append(FailureReason("judge_result_missing", "Judge produced no verification result.", "output.text"))
        if failures:
            return VerificationState.FAILED, failures + partial, 0.0
        if partial:
            return VerificationState.PARTIALLY_VERIFIED, partial, 0.75
        return VerificationState.VERIFIED, [], 1.0

    def _verify_memory(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        failures: list[FailureReason] = []
        marker = {
            "memory.save": "memory_saved",
            "memory.recall": "memory_recalled",
            "memory.retrieve": "memory_retrieved",
        }[request.capability_used]
        if proof.get(marker) is not True:
            failures.append(FailureReason("memory_operation_unproven", f"{marker} proof is missing.", f"proof.{marker}"))
        if request.capability_used != "memory.retrieve" and (proof.get("exists") is not True or not proof.get("path")):
            failures.append(FailureReason("memory_path_unproven", "Memory path existence was not proven.", "proof.path"))
        if request.capability_used == "memory.recall":
            if "content" not in output:
                failures.append(FailureReason("memory_recall_empty", "Memory recall returned no content evidence.", "output.content"))
            expected_content = request.expected_result.get("content")
            if expected_content is not None and expected_content not in str(output.get("content") or ""):
                failures.append(
                    FailureReason("memory_recall_mismatch", "Recalled memory does not contain expected evidence.", "output.content")
                )
        if request.capability_used == "memory.retrieve":
            results = output.get("results")
            if not isinstance(results, list):
                failures.append(FailureReason("memory_results_missing", "Retrieval results were not recorded.", "output.results"))
            elif any(
                not isinstance(item, Mapping)
                or "relevance_score" not in item
                or not item.get("relevance_explanation")
                for item in results
            ):
                failures.append(
                    FailureReason("memory_relevance_unproven", "A retrieval result lacks score or explanation.", "output.results")
                )
            if proof.get("all_results_scored") is not True:
                failures.append(
                    FailureReason("memory_relevance_unproven", "Runtime did not prove all results were scored.", "proof.all_results_scored")
                )
            if proof.get("all_results_trusted") is not True:
                failures.append(
                    FailureReason("untrusted_memory_returned", "Trusted retrieval returned untrusted memory.", "proof.all_results_trusted")
                )
        return self._strict_result(failures)

    def _verify_browser(
        self,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        failures = []
        if not proof.get("command"):
            failures.append(FailureReason("browser_command_missing", "Browser command was not recorded.", "proof.command"))
        if proof.get("exit_code") != 0:
            failures.append(FailureReason("browser_open_failed", "Browser runtime did not exit successfully.", "proof.exit_code"))
        return self._strict_result(failures)

    def _verify_browser_control(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        failures: list[FailureReason] = []
        action_type = str(proof.get("browser_action_type") or "")
        before = proof.get("before_observation") if isinstance(proof.get("before_observation"), Mapping) else {}
        after = proof.get("after_observation") if isinstance(proof.get("after_observation"), Mapping) else {}
        if proof.get("browser_state") != "COMPLETED":
            failures.append(FailureReason("browser_action_incomplete", "Browser action did not complete.", "proof.browser_state"))
        if not proof.get("browser_action_id"):
            failures.append(FailureReason("browser_action_id_missing", "Browser action ID was not recorded.", "proof.browser_action_id"))
        if action_type == "SESSION_CREATE":
            session = proof.get("session") if isinstance(proof.get("session"), Mapping) else {}
            if not session.get("session_id") or proof.get("process_alive") is not True:
                failures.append(FailureReason("browser_session_unproven", "Active browser session evidence is missing.", "proof.session"))
        elif action_type == "NAVIGATE":
            if not proof.get("requested_url") or not proof.get("final_url") or proof.get("load_success") is not True:
                failures.append(FailureReason("navigation_unproven", "Requested URL, final URL, and successful load evidence are required.", "proof"))
            if not after.get("title") or not after.get("observed_at"):
                failures.append(FailureReason("navigation_observation_missing", "Navigation lacks title or observation timestamp.", "proof.after_observation"))
        elif action_type in {"INSPECT", "EXTRACT_TEXT"}:
            if not after.get("url") or not str(after.get("visible_text") or "").strip():
                failures.append(FailureReason("inspection_content_missing", "Rendered visible page content is required.", "proof.after_observation"))
            if not after.get("accessibility_snapshot") and not after.get("interactable_elements"):
                failures.append(FailureReason("inspection_structure_missing", "Accessibility or interactable DOM evidence is required.", "proof.after_observation"))
        elif action_type == "CLICK":
            if not proof.get("resolved_target"):
                failures.append(FailureReason("click_target_missing", "Click target was not proven before execution.", "proof.resolved_target"))
            if proof.get("observable_change") is not True or before.get("content_hash") == after.get("content_hash"):
                failures.append(FailureReason("click_change_missing", "Click produced no verified observable state change.", "proof.observable_change"))
        elif action_type == "TYPE":
            if not proof.get("resolved_target") or proof.get("field_value_verified") is not True:
                failures.append(FailureReason("typed_value_unproven", "Editable target and observable typed value are required.", "proof.field_value_verified"))
            if proof.get("submission_occurred") is not False:
                failures.append(FailureReason("implicit_submission", "Typing must not submit a form without approved evidence.", "proof.submission_occurred"))
        elif action_type == "SCREENSHOT":
            path = Path(str(proof.get("screenshot_path") or ""))
            if not path.is_file() or path.stat().st_size <= 0:
                failures.append(FailureReason("screenshot_missing", "Screenshot file is missing or empty.", "proof.screenshot_path"))
            elif not proof.get("screenshot_sha256") or len(str(proof.get("screenshot_sha256"))) != 64:
                failures.append(FailureReason("screenshot_hash_missing", "Screenshot hash was not recorded.", "proof.screenshot_sha256"))
            if not proof.get("associated_url") or not proof.get("observed_at"):
                failures.append(FailureReason("screenshot_context_missing", "Screenshot URL and timestamp are required.", "proof"))
        elif action_type == "SESSION_CLOSE":
            if proof.get("closed") is not True or not proof.get("session_id"):
                failures.append(FailureReason("session_close_unproven", "Closed session evidence is required.", "proof.closed"))
        elif action_type in {"SCROLL", "WAIT"}:
            if not after.get("url"):
                failures.append(FailureReason("browser_observation_missing", "Post-action browser observation is required.", "proof.after_observation"))
        else:
            failures.append(FailureReason("browser_action_unknown", f"Unknown browser action type {action_type!r}.", "proof.browser_action_type"))
        return self._strict_result(failures)

    def _verify_research(
        self,
        request: VerificationRequest,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        failures: list[FailureReason] = []
        if proof.get("read_only") is not True:
            failures.append(FailureReason("research_not_read_only", "Research runtime did not prove read-only execution.", "proof.read_only"))
        if proof.get("research_status") != "COMPLETED":
            failures.append(FailureReason("research_incomplete", "Research did not complete successfully.", "proof.research_status"))
        if not proof.get("exact_search_query"):
            failures.append(FailureReason("research_query_missing", "The exact research query was not preserved.", "proof.exact_search_query"))
        sources = output.get("sources")
        if not isinstance(sources, list) or not sources:
            failures.append(FailureReason("research_sources_missing", "No retrieved sources support the research result.", "output.sources"))
            sources = []
        required_source_fields = {
            "source_id",
            "title",
            "url",
            "domain",
            "retrieved_at",
            "source_type",
            "content_excerpt",
            "content_hash",
            "freshness_status",
            "trust_tier",
            "retrieval_method",
        }
        for index, source in enumerate(sources):
            if not isinstance(source, Mapping) or not required_source_fields.issubset(source) or not source.get("content_excerpt"):
                failures.append(
                    FailureReason("source_provenance_missing", "A research source lacks required provenance.", f"output.sources.{index}")
                )
        if proof.get("provenance_preserved") is not True:
            failures.append(FailureReason("source_provenance_unproven", "Runtime did not prove source provenance.", "proof.provenance_preserved"))
        if proof.get("fact_findings_supported") is not True:
            failures.append(FailureReason("unsupported_fact", "At least one FACT lacks retrieved source evidence.", "proof.fact_findings_supported"))
        source_ids = {str(source.get("source_id")) for source in sources if isinstance(source, Mapping)}
        findings = output.get("findings") or []
        if not findings:
            failures.append(FailureReason("research_findings_missing", "No evidence-backed research finding was produced.", "output.findings"))
        source_content = {
            str(source.get("source_id")): str(source.get("content_excerpt") or "")
            for source in sources
            if isinstance(source, Mapping)
        }
        for index, finding in enumerate(findings):
            if not isinstance(finding, Mapping):
                failures.append(FailureReason("finding_malformed", "Research finding is malformed.", f"output.findings.{index}"))
                continue
            classification = finding.get("classification")
            if classification not in {"FACT", "INFERENCE", "UNKNOWN"}:
                failures.append(FailureReason("finding_classification_invalid", "Research classification is invalid.", f"output.findings.{index}.classification"))
            supporting = set(finding.get("supporting_source_ids") or [])
            if classification == "FACT" and (not supporting or not supporting.issubset(source_ids)):
                failures.append(FailureReason("unsupported_fact", "FACT finding lacks valid supporting source IDs.", f"output.findings.{index}"))
            if classification == "FACT" and any(not source_content.get(str(source_id)) for source_id in supporting):
                failures.append(FailureReason("supporting_content_missing", "FACT points to a source without retrieved supporting content.", f"output.findings.{index}"))
        if not any(isinstance(item, Mapping) and item.get("classification") == "FACT" for item in findings):
            failures.append(FailureReason("research_fact_missing", "Sourced research requires at least one verified FACT.", "output.findings"))
        return self._strict_result(failures)

    def _verify_local_api(
        self,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        status = proof.get("status")
        failures = []
        if not proof.get("url"):
            failures.append(FailureReason("api_url_missing", "API request URL was not recorded.", "proof.url"))
        if not isinstance(status, int) or not 200 <= status < 300:
            failures.append(FailureReason("api_status_failed", "API response status was not successful.", "proof.status"))
        return self._strict_result(failures)

    def _verify_design(
        self,
        evidence: Mapping[str, Any],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        proof = evidence["proof"]
        output = evidence.get("output", {})
        failures: list[FailureReason] = []
        state = str(output.get("state") or proof.get("state") or "")
        if state != "PASSED":
            failures.append(FailureReason("design_check_failed", f"Design evidence state is {state or 'missing'}.", "output.state"))
        if not proof.get("evidence_references"):
            failures.append(FailureReason("design_evidence_missing", "Design verification requires durable evidence references.", "proof.evidence_references"))
        if proof.get("deterministic_failures"):
            failures.append(FailureReason("deterministic_design_failure", "Deterministic design failures cannot be overridden.", "proof.deterministic_failures"))
        return self._strict_result(failures)

    @staticmethod
    def _strict_result(
        failures: list[FailureReason],
    ) -> tuple[VerificationState, list[FailureReason], float]:
        if failures:
            return VerificationState.FAILED, failures, 0.0
        return VerificationState.VERIFIED, [], 1.0

    @staticmethod
    def _evidence_data(evidence: Sequence[VerificationEvidence]) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        for item in evidence:
            merged.update(dict(item.data))
        return merged

    @staticmethod
    def _input_summary(inputs: Mapping[str, Any]) -> dict[str, Any]:
        summary: dict[str, Any] = {}
        for key in ("path", "command", "url", "method", "model", "content_from_step", "query", "limit"):
            if key in inputs:
                value = inputs[key]
                if key == "command" and isinstance(value, Sequence) and not isinstance(value, str):
                    value = " ".join(str(part) for part in value)
                summary[key] = value
        if "content" in inputs:
            summary["content_bytes"] = len(str(inputs["content"]).encode("utf-8"))
        if "prompt" in inputs:
            summary["prompt_bytes"] = len(str(inputs["prompt"]).encode("utf-8"))
        return summary

    @staticmethod
    def _expected_result(
        capability: str,
        step: Mapping[str, Any],
        inputs: Mapping[str, Any],
    ) -> dict[str, Any]:
        expected = step.get("expected_result")
        if isinstance(expected, Mapping):
            return dict(expected)
        result: dict[str, Any] = {"status": "completed"}
        if capability.startswith("file."):
            result.update({"path": inputs.get("path"), "exists": True})
            if capability in {"file.write", "file.patch"} and "content" in inputs:
                result["content"] = inputs["content"]
        elif capability in {"process.run", "repository.inspect", "browser.open"}:
            result.update({"executed": True, "exit_code": 0, "output_captured": True})
        elif capability == "repository.analyze":
            result.update({"source_files": True, "source_chunks": True, "content_hashes": True})
        elif capability in {"model.generate", "model.route", "model.compare", "judge.verify"}:
            result.update({"response_exists": True, "model_truth": True})
            if capability in {"model.compare", "judge.verify"}:
                result["judge_result"] = True
        elif capability == "memory.save":
            result.update({"saved": True, "path": inputs.get("path")})
        elif capability == "memory.recall":
            result.update({"recalled": True, "path": inputs.get("path")})
            if "expected_content" in inputs:
                result["content"] = inputs["expected_content"]
        elif capability == "memory.retrieve":
            result.update({"retrieved": True, "query": inputs.get("query"), "scored": True, "trusted_only": True})
        elif capability.startswith("research."):
            result.update({"read_only": True, "sources": True, "provenance": True, "fact_evidence": True})
        elif capability == "local_api.get":
            result.update({"status_range": "2xx", "url": inputs.get("url")})
        return result

    @staticmethod
    def _requested_model(step: Mapping[str, Any], seat_plan: Mapping[str, Any]) -> str | None:
        inputs = step.get("inputs") if isinstance(step.get("inputs"), Mapping) else {}
        if inputs.get("model"):
            return str(inputs["model"])
        step_type = str(step.get("type") or "")
        step_type = str(step.get("step_type") or step_type)
        role = "judge" if step_type == "judge" else "draft"
        assignment = seat_plan.get(role)
        if isinstance(assignment, Mapping):
            model = assignment.get("preferred_model") or assignment.get("seat")
            return str(model) if model else None
        assignments = seat_plan.get("seat_assignments")
        if isinstance(assignments, Sequence):
            for item in assignments:
                if not isinstance(item, Mapping):
                    continue
                is_match = item.get("seat") == "judge" if role == "judge" else item.get("seat") != "judge"
                if is_match and item.get("model"):
                    return str(item["model"])
        preferred = seat_plan.get("preferred_models")
        if isinstance(preferred, Sequence) and preferred:
            return str(preferred[0])
        return None

    @staticmethod
    def _model_truth(
        requested_model: str | None,
        output: Mapping[str, Any],
        proof: Mapping[str, Any],
    ) -> dict[str, Any]:
        execution = proof.get("execution") if isinstance(proof.get("execution"), Mapping) else {}
        attempts = execution.get("attempts") if isinstance(execution.get("attempts"), Sequence) else []
        selected_model = execution.get("selected_model")
        failed_attempts: list[str] = []
        for attempt in attempts:
            if not isinstance(attempt, Mapping):
                continue
            model = attempt.get("model")
            if selected_model is None and model:
                selected_model = str(model)
            if attempt.get("ok") is False:
                reason = attempt.get("error") or attempt.get("message") or "attempt failed"
                failed_attempts.append(f"{model or 'unknown'}: {reason}")
        actual_model = execution.get("actual_model") or execution.get("model") or output.get("model")
        fallback = bool(execution.get("fallback_used"))
        fallback_reason = str(execution.get("fallback_reason") or ("; ".join(failed_attempts) if fallback else ""))
        provider = execution.get("provider") or execution.get("connector")
        health_state = execution.get("health_state")
        substitution_type = execution.get("substitution_type")
        substitution_reason = execution.get("substitution_reason")
        if not substitution_type:
            if fallback:
                substitution_type = "fallback"
                substitution_reason = substitution_reason or fallback_reason
            elif requested_model and selected_model and requested_model != selected_model:
                substitution_type = "alias_resolution"
                substitution_reason = (
                    substitution_reason
                    or f"Registry alias {requested_model} resolved to provider model {selected_model}."
                )
            else:
                substitution_type = "none"
                substitution_reason = ""
        return {
            "requested_model": requested_model,
            "selected_model": selected_model or actual_model,
            "actual_model": actual_model,
            "provider": provider,
            "health_state": health_state,
            "fallback": fallback,
            "fallback_reason": fallback_reason,
            "substitution_type": substitution_type,
            "substitution_reason": substitution_reason or "",
        }

    @staticmethod
    def _capability_for_step(step_type: str, step: Mapping[str, Any]) -> str:
        mapping = {
            "directory_list": "file.search",
            "file_read": "file.read",
            "file_create": "file.write",
            "file_update": "file.patch",
            "browser_open": "browser.open",
            "browser_action": str((step.get("inputs") or {}).get("capability_id") or "browser.inspect"),
            "coding_operation": str((step.get("inputs") or {}).get("operation") or step.get("capability_id") or "coding.inspect"),
            "model_call": "model.generate",
            "judge": "judge.verify",
            "memory_save": "memory.save",
            "memory_recall": "memory.recall",
            "memory_retrieve": "memory.retrieve",
            "research_search": "research.search",
            "research_fetch_url": "research.fetch_url",
            "research_extract": "research.extract",
            "research_synthesize": "research.synthesize",
            "local_api_get": "local_api.get",
            "repository_scan": "repository.analyze",
        }
        if step_type == "shell_command":
            inputs = step.get("inputs") if isinstance(step.get("inputs"), Mapping) else {}
            command = inputs.get("command")
            command_text = " ".join(str(part) for part in command) if isinstance(command, Sequence) and not isinstance(command, str) else str(command or "")
            if any(token in command_text for token in ("git ", "rg ", "find ", "pwd", "ls ")):
                return "repository.inspect"
            return "process.run"
        return mapping.get(step_type, "unknown")

    @staticmethod
    def _method_for_capability(capability: str) -> str:
        methods = {
            "file.search": "directory listing with path and entry count proof",
            "file.read": "file existence and content proof",
            "file.write": "file existence, content, and optional checksum proof",
            "file.patch": "file existence, content, and checksum transition proof",
            "process.run": "command, exit code, stdout, and stderr proof",
            "repository.inspect": "inspected path or command with source-recorded result",
            "repository.analyze": "bounded source scan with file hashes, chunk hashes, line ranges, and content evidence",
            "browser.open": "browser command and successful exit proof",
            "browser.session.create": "live Chrome process and CDP session proof",
            "browser.navigate": "requested URL, final URL, title, load, and timestamp proof",
            "browser.inspect": "visible content plus accessibility or DOM evidence",
            "browser.extract_text": "visible rendered text plus source URL evidence",
            "browser.click": "unique target plus before/after observable state proof",
            "browser.type": "editable target, observable value, and no-submission proof",
            "browser.scroll": "post-scroll rendered-page observation proof",
            "browser.screenshot": "nonempty PNG, SHA-256, URL, and timestamp proof",
            "browser.session.close": "closed process-local session proof",
            "model.generate": "model truth, response, and runtime execution proof",
            "model.route": "model truth, response, and routing proof",
            "model.compare": "model truth, response, and Judge result",
            "judge.verify": "model truth, Judge response, and runtime proof",
            "memory.save": "memory path existence and save proof",
            "memory.recall": "memory path, recall, and expected evidence proof",
            "memory.retrieve": "trusted records with relevance scores, explanations, provenance, and conflict references",
            "research.search": "provider, exact query, source provenance, freshness, and evidence-backed findings",
            "research.fetch_url": "public HTTPS retrieval, source provenance, content hash, and freshness",
            "research.extract": "normalized source content, metadata, and content hash",
            "research.synthesize": "FACT source references, inference downgrades, unknowns, and contradictions",
            "local_api.get": "request URL and successful HTTP status proof",
            "design.tokens.validate": "token schema, CSS reference, raw-value, semantic-state, and contrast proof",
            "design.components.validate": "required component, role, state, keyboard, responsive, and evidence contract proof",
            "design.sse.concurrent": "concurrent persisted-event delivery, disconnect isolation, resume, and duplicate proof",
            "design.accessibility.audit": "landmark, label, focus, hierarchy, status, touch, overflow, motion, zoom, and contrast proof",
            "design.baseline.capture": "named viewport screenshot, hash, dimensions, state, and explicit approval proof",
            "design.visual.diff": "exact pixel dimensions, masks, changed pixels, and changed-region proof",
            "design.review": "DESIGN.md rubric and deterministic gate proof",
            "design.reduced_motion": "rendered reduced-motion and token proof",
            "design.responsive_viewport": "viewport dimensions, overflow, clipping, and overlap proof",
        }
        return methods.get(capability, "registered verification method required")

    @staticmethod
    def _event(
        name: ExecutiveEvent | str,
        request: VerificationRequest,
        at: str,
        **details: Any,
    ) -> dict[str, Any]:
        name = ExecutiveProtocol.event_name(name)
        return {
            "event": name,
            "at": at,
            "mission_id": request.mission_id,
            "capability_id": request.capability_used,
            "runtime": request.runtime_used,
            **details,
        }


__all__ = [
    "FailureReason",
    "VerificationContract",
    "VerificationEvidence",
    "VerificationRequest",
    "VerificationResult",
    "VerificationState",
]
