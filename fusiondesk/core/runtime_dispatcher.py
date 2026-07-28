"""Runtime dispatcher for FusionDesk mission steps.

This module owns real side effects for Phase 1 mission execution. It keeps the
surface deliberately small: workspace-scoped files, a strict shell allowlist,
browser open, OpenRouter model calls, judge arbitration, and memory proof.
"""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .browser_runtime import BrowserAction, BrowserActionType, BrowserRuntime
from .coding_runtime import CodingRuntime
from .flint_retrieval import FlintRetrieval
from .internet_intelligence import InternetIntelligence, ResearchQuery, ResearchResult, ResearchSource, utc_now as research_utc_now
from .repository_analysis import RepositoryAnalyzer
from .verification_contract import VerificationContract, VerificationState


ROOT = Path(__file__).resolve().parents[2]


class RuntimeDispatcher:
    """Dispatch structured workflow steps to approved runtimes."""

    CAPABILITY_RUNTIMES = {
        "file.search": "filesystem:directory_list",
        "file.read": "filesystem:file_read",
        "file.write": "filesystem:file_create",
        "file.patch": "filesystem:file_update",
        "process.run": "safe_shell:shell_command",
        "browser.open": "browser:browser_open",
        "browser.session.create": "browser_control:browser_action",
        "browser.navigate": "browser_control:browser_action",
        "browser.inspect": "browser_control:browser_action",
        "browser.extract_text": "browser_control:browser_action",
        "browser.click": "browser_control:browser_action",
        "browser.type": "browser_control:browser_action",
        "browser.scroll": "browser_control:browser_action",
        "browser.screenshot": "browser_control:browser_action",
        "browser.session.close": "browser_control:browser_action",
        "coding.workspace.create": "coding_runtime:coding_operation",
        "coding.inspect": "coding_runtime:coding_operation",
        "coding.patch.propose": "coding_runtime:coding_operation",
        "coding.patch.apply": "coding_runtime:coding_operation",
        "coding.diff.inspect": "coding_runtime:coding_operation",
        "test.run": "coding_runtime:coding_operation",
        "coding.rollback": "coding_runtime:coding_operation",
        "coding.workspace.close": "coding_runtime:coding_operation",
        "model.generate": "openrouter:model_call",
        "model.route": "openrouter:model_call",
        "model.compare": "openrouter:judge",
        "memory.save": "filesystem:memory_save",
        "memory.recall": "filesystem:memory_recall",
        "memory.retrieve": "flint:memory_retrieve",
        "research.search": "internet_intelligence:research_search",
        "research.fetch_url": "internet_intelligence:research_fetch_url",
        "research.extract": "internet_intelligence:research_extract",
        "research.synthesize": "internet_intelligence:research_synthesize",
        "repository.inspect": "safe_shell:shell_command",
        "repository.analyze": "repository_analysis:repository_scan",
        "local_api.get": "local_api:local_api_get",
        "judge.verify": "openrouter:judge",
    }

    def __init__(
        self,
        *,
        root: Path | str = ROOT,
        model_router: Any | None = None,
        command_runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        verification_contract: VerificationContract | None = None,
        flint_retrieval: FlintRetrieval | None = None,
        internet_intelligence: InternetIntelligence | None = None,
        browser_runtime: BrowserRuntime | None = None,
        coding_runtime: CodingRuntime | None = None,
        repository_analyzer: RepositoryAnalyzer | None = None,
    ):
        self.root = Path(root).resolve()
        self.model_router = model_router
        self.command_runner = command_runner or subprocess.run
        self.verification_contract = verification_contract or VerificationContract()
        self.flint_retrieval = flint_retrieval or FlintRetrieval(self.root / "flint" / "memory")
        self.internet_intelligence = internet_intelligence or InternetIntelligence()
        self.browser_runtime = browser_runtime or BrowserRuntime(root=self.root)
        self.coding_runtime = coding_runtime or CodingRuntime(root=self.root)
        self.repository_analyzer = repository_analyzer or RepositoryAnalyzer(self.root)

    def dispatch(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        dispatch_trace = self._dispatch_trace(step)
        result = {
            **step,
            "status": "running",
            "output": None,
            "error": None,
            "proof": {"dispatch_trace": dispatch_trace},
            "dispatch_trace": dispatch_trace,
        }
        capability_error = self._validate_capability_contract(step)
        if capability_error:
            result["status"] = "failed"
            result["error"] = capability_error
            result["proof"] = {
                "capability_id": step.get("capability_id"),
                "capability_status": (step.get("capability_contract") or {}).get("status"),
                "contract_valid": False,
                "dispatch_trace": dispatch_trace,
            }
            result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
            return self._finalize_verification(result, step, mission=mission, seat_plan=seat_plan)
        approval = self._approval_requirement(step, mission)
        if approval:
            result["status"] = "waiting_for_approval"
            result["error"] = approval["reason"]
            result["proof"] = {"approval_required": True, **approval, "dispatch_trace": dispatch_trace}
            result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
            return self._finalize_verification(result, step, mission=mission, seat_plan=seat_plan)

        step_type = str(step.get("step_type") or "")
        effective_seat_plan = self._seat_plan_for_step(step, seat_plan)
        if step_type == "capability_unavailable":
            inputs = dict(step.get("inputs") or {})
            result["status"] = "failed"
            result["error"] = str(inputs.get("failure_reason") or "Required capability is unavailable.")
            result["output"] = {
                "capability": inputs.get("capability"),
                "current_state": inputs.get("current_state"),
                "resolver_status": inputs.get("resolver_status"),
                "missing_environment_variables": inputs.get("missing_environment_variables") or [],
                "setup_location": inputs.get("setup_location"),
                "next_setup_action": inputs.get("next_setup_action"),
                "restart_required": bool(inputs.get("restart_required")),
            }
            result["proof"] = {
                "runtime": "unavailable",
                "reachable": False,
                **result["output"],
                "dispatch_trace": dispatch_trace,
            }
            result["proof"]["capability_id"] = step.get("capability_id")
            result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
            return self._finalize_verification(result, step, mission=mission, seat_plan=seat_plan)
        dispatch_trace["runtime_adapter_invoked"] = self._runtime_adapter_for_step(step)
        try:
            if step_type == "file_create":
                result.update(self._file_create(step))
            elif step_type == "file_read":
                result.update(self._file_read(step))
            elif step_type == "file_update":
                result.update(self._file_update(step))
            elif step_type == "directory_list":
                result.update(self._directory_list(step))
            elif step_type == "repository_scan":
                result.update(self._repository_scan(step))
            elif step_type == "browser_open":
                result.update(self._browser_open(step))
            elif step_type == "browser_action":
                result.update(self._browser_action(step, mission=mission))
            elif step_type == "coding_operation":
                result.update(self._coding_operation(step, mission=mission))
            elif step_type == "shell_command":
                result.update(self._shell_command(step))
            elif step_type == "model_call":
                result.update(self._model_call(step, mission=mission, seat_plan=effective_seat_plan))
            elif step_type == "judge":
                result.update(self._judge(step, mission=mission, seat_plan=effective_seat_plan))
            elif step_type == "memory_save":
                result.update(self._memory_save(step))
            elif step_type == "memory_recall":
                result.update(self._memory_recall(step))
            elif step_type == "memory_retrieve":
                result.update(self._memory_retrieve(step))
            elif step_type == "research_search":
                result.update(self._research(step, explicit_url=False))
            elif step_type == "research_fetch_url":
                result.update(self._research(step, explicit_url=True))
            elif step_type == "research_extract":
                result.update(self._research_extract(step))
            elif step_type == "research_synthesize":
                result.update(self._research_synthesize(step))
            elif step_type == "local_api_get":
                result.update(self._local_api_get(step))
            else:
                raise RuntimeError(f"Unsupported runtime step type: {step_type}")
            result["status"] = str(result.pop("_status", "completed"))
        except Exception as exc:
            result["status"] = "failed"
            result["error"] = str(exc)
        if step.get("capability_contract"):
            result.setdefault("proof", {}).update(
                {
                    "capability_id": step.get("capability_id"),
                    "capability_status": (step.get("capability_contract") or {}).get("status"),
                    "contract_valid": True,
                }
            )
        result.setdefault("proof", {})["dispatch_trace"] = dispatch_trace
        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return self._finalize_verification(result, step, mission=mission, seat_plan=effective_seat_plan)

    def _dispatch_trace(self, step: dict[str, Any]) -> dict[str, Any]:
        supplied = step.get("capability_selection_trace")
        if isinstance(supplied, dict):
            trace = {
                "requested_capability_or_intent": supplied.get("requested_capability_or_intent"),
                "requirement_id": supplied.get("requirement_id"),
                "requirement_name": supplied.get("requirement_name"),
                "decision_policy": supplied.get("decision_policy"),
                "candidate_capabilities": [
                    dict(candidate)
                    for candidate in supplied.get("candidate_capabilities") or []
                    if isinstance(candidate, dict)
                ],
                "selected_capability": supplied.get("selected_capability"),
                "selection_rationale": supplied.get("selection_rationale"),
                "runtime_adapter_invoked": None,
            }
            return trace

        capability_id = str(
            step.get("capability_id")
            or step.get("requested_capability_id")
            or self._capability_for_unbound_step(step)
        )
        contract = step.get("capability_contract") if isinstance(step.get("capability_contract"), dict) else {}
        return {
            "requested_capability_or_intent": capability_id,
            "requirement_id": None,
            "requirement_name": f"Direct runtime step {step.get('step_type') or 'unknown'}",
            "decision_policy": "direct_bound_step_no_resolver_candidates",
            "candidate_capabilities": [
                {
                    "capability_id": capability_id,
                    "order": 0,
                    "status": contract.get("status") or "DIRECT",
                    "runtime": contract.get("runtime") or step.get("runtime"),
                    "adapter": contract.get("adapter") or str(step.get("step_type") or ""),
                    "considered": True,
                    "executable": self._runtime_adapter_for_step(step) is not None,
                    "selected": True,
                    "selection_rationale": "Caller supplied a direct runtime step; no resolver candidate set was present.",
                    "rejection_reason": None,
                }
            ],
            "selected_capability": capability_id,
            "selection_rationale": "Caller supplied a direct runtime step; no resolver candidate set was present.",
            "runtime_adapter_invoked": None,
        }

    def _runtime_adapter_for_step(self, step: dict[str, Any]) -> str | None:
        capability_id = str(step.get("capability_id") or "")
        if capability_id and capability_id in self.CAPABILITY_RUNTIMES:
            return self.CAPABILITY_RUNTIMES[capability_id]
        step_type = str(step.get("step_type") or "")
        if step_type == "capability_unavailable":
            return None
        runtime = str(step.get("runtime") or "").strip()
        return f"{runtime}:{step_type}" if runtime and step_type else None

    @staticmethod
    def _capability_for_unbound_step(step: dict[str, Any]) -> str:
        step_type = str(step.get("step_type") or "")
        matches = [
            capability_id
            for capability_id, runtime_mapping in RuntimeDispatcher.CAPABILITY_RUNTIMES.items()
            if runtime_mapping.partition(":")[2] == step_type
        ]
        return matches[0] if len(matches) == 1 else f"runtime.{step_type or 'unknown'}"

    @staticmethod
    def _seat_plan_for_step(step: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        inputs = step.get("inputs") if isinstance(step.get("inputs"), dict) else {}
        explicit_plan = inputs.get("seat_plan") if isinstance(inputs.get("seat_plan"), dict) else None
        if explicit_plan is not None:
            return explicit_plan
        if str(step.get("step_type") or "") != "model_call":
            return seat_plan

        requested_seat = str(step.get("assigned_seat") or "").strip()
        requested_model = str(inputs.get("model") or "").strip()
        assignments = [item for item in seat_plan.get("seat_assignments") or [] if isinstance(item, dict)]
        selected = next(
            (
                item
                for item in assignments
                if (requested_model and str(item.get("model") or "") == requested_model)
                or (requested_seat and str(item.get("seat") or "") == requested_seat)
            ),
            None,
        )
        if selected is None:
            selected = next((item for item in assignments if item.get("seat") != "judge"), None)
        if selected is None:
            return seat_plan

        model = str(selected.get("model") or "").strip()
        return {
            **seat_plan,
            "requested_model": model or None,
            "seat_assignments": [dict(selected)],
            "preferred_models": [model] if model else [],
        }

    def _finalize_verification(
        self,
        result: dict[str, Any],
        step: dict[str, Any],
        *,
        mission: dict[str, Any],
        seat_plan: dict[str, Any],
    ) -> dict[str, Any]:
        request = self.verification_contract.request_from_execution(
            step,
            result,
            mission=mission,
            seat_plan=seat_plan,
        )
        verification = self.verification_contract.verify(request)
        payload = verification.to_dict()
        result["verification"] = payload
        result["verification_events"] = list(payload["events"])
        result.setdefault("proof", {})["verification"] = {
            "state": payload["state"],
            "confidence": payload["confidence"],
            "verified_at": payload["verified_at"],
            "failure_reasons": payload["failure_reasons"],
        }
        if result.get("status") == "completed" and verification.state is not VerificationState.VERIFIED:
            result["status"] = "failed"
            reasons = payload.get("failure_reasons") or []
            detail = reasons[0].get("message") if reasons else "Execution evidence did not verify."
            result["error"] = f"Verification {payload['state']}: {detail}"
        return result

    def sha256(self, path: Path | str) -> str:
        resolved = self._resolve_workspace_path(path)
        digest = hashlib.sha256()
        with resolved.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _file_create(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        content = str(inputs.get("content") or "")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        proof = self._file_proof(path)
        return {"output": {"path": str(path), "content": content}, "proof": proof}

    def _file_read(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"File does not exist: {path.relative_to(self.root)}")
        content = path.read_text(encoding="utf-8")
        return {"output": {"path": str(path), "content": content}, "proof": self._file_proof(path)}

    def _file_update(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"File does not exist: {path.relative_to(self.root)}")
        content = str(inputs.get("content") or "")
        before = self.sha256(path)
        path.write_text(content, encoding="utf-8")
        proof = self._file_proof(path)
        proof["previous_sha256"] = before
        return {"output": {"path": str(path), "content": content}, "proof": proof}

    def _directory_list(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path") or ".")
        if not path.exists() or not path.is_dir():
            raise NotADirectoryError(f"Directory does not exist: {path.relative_to(self.root)}")
        entries = sorted(item.name for item in path.iterdir())
        return {
            "output": {"path": str(path), "entries": entries},
            "proof": {"path": str(path), "exists": True, "entry_count": len(entries)},
        }

    def _repository_scan(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        scan = self.repository_analyzer.scan(str(inputs.get("path") or "."))
        chunks = scan.get("chunks") or []
        files = scan.get("files_read") or []
        proof = {
            "runtime": "repository_analysis",
            "scan_root": scan.get("scan_root"),
            "files_discovered": scan.get("files_discovered"),
            "files_read": len(files),
            "chunk_count": len(chunks),
            "content_bytes": sum(
                len(str(chunk.get("content") or "").encode("utf-8"))
                for chunk in chunks
            ),
            "manifest_sha256": scan.get("manifest_sha256"),
            "source_content_included": bool(chunks) and all(chunk.get("content") for chunk in chunks),
            "chunk_hashes_recorded": bool(chunks) and all(chunk.get("sha256") for chunk in chunks),
            "line_ranges_recorded": bool(chunks)
            and all(chunk.get("start_line") and chunk.get("end_line") for chunk in chunks),
            "sensitive_paths_excluded": True,
            "truncated": bool(scan.get("truncated")),
        }
        return {
            "output": scan,
            "proof": proof,
            "repository_events": list(scan.get("events") or []),
        }

    def _browser_open(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        url = str(inputs.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("browser_open requires an http or https URL.")
        return self._run_command(["open", url], timeout=int(step.get("timeout") or 10), runtime="browser")

    def _browser_action(self, step: dict[str, Any], *, mission: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        action = BrowserAction(
            action_id=str(inputs.get("action_id") or step.get("step_id") or f"browser-{time.time_ns()}"),
            session_id=str(inputs.get("session_id") or ""),
            action_type=BrowserActionType(str(inputs.get("action_type") or "INSPECT")),
            target=inputs.get("target"),
            value=inputs.get("value"),
            expected_result=inputs.get("expected_result"),
            approval_required=bool(inputs.get("approval_required")),
            timeout_seconds=float(step.get("timeout") or inputs.get("timeout_seconds") or 10),
        )
        action_result = self.browser_runtime.execute(action, mission_id=str(mission.get("id") or "runtime-direct"))
        payload = action_result.to_dict()
        state = str(payload.get("state") or "FAILED")
        proof = {
            "runtime": "browser_control",
            "browser_action_type": action.action_type.value,
            "browser_action_id": action.action_id,
            "browser_state": state,
            "before_observation": payload.get("before_observation"),
            "after_observation": payload.get("after_observation"),
            **dict(payload.get("evidence") or {}),
        }
        output = {
            "action_id": action.action_id,
            "action_type": action.action_type.value,
            "state": state,
            "before_observation": payload.get("before_observation"),
            "after_observation": payload.get("after_observation"),
            "evidence": payload.get("evidence") or {},
        }
        status = "completed" if state == "COMPLETED" else "waiting_for_approval" if state == "WAITING_FOR_APPROVAL" else "failed"
        if status == "waiting_for_approval":
            proof.update({
                "approval_required": True,
                "approval_type": "browser_protected_action",
                "reason": action_result.failure_reason,
            })
        return {
            "_status": status,
            "output": output,
            "proof": proof,
            "error": action_result.failure_reason or None,
            "browser_events": list((payload.get("evidence") or {}).get("events") or []),
        }

    def _shell_command(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        command = str(inputs.get("command") or "").strip()
        if not command:
            raise ValueError("shell_command requires command input.")
        args = shlex.split(command)
        if not self._shell_allowed(args):
            raise PermissionError(f"Shell command is not allowlisted: {command}")
        return self._run_command(args, timeout=int(step.get("timeout") or 15), runtime="safe_shell")

    def _coding_operation(self, step: dict[str, Any], *, mission: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        operation = str(inputs.get("operation") or step.get("capability_id") or "")
        execution = self.coding_runtime.execute(
            operation,
            inputs,
            mission_id=str(mission.get("id") or "runtime-direct"),
        )
        state = str(execution.get("state") or "FAILED")
        status = "completed" if state == "COMPLETED" else "waiting_for_approval" if state == "WAITING_FOR_APPROVAL" else "failed"
        proof = {
            "runtime": "coding_runtime" if operation != "test.run" else "bounded_test",
            "coding_operation": operation,
            **dict(execution.get("evidence") or {}),
        }
        return {
            "_status": status,
            "output": execution.get("output") or {},
            "proof": proof,
            "error": execution.get("failure_reason"),
            "coding_events": list((execution.get("evidence") or {}).get("events") or []),
        }

    def _model_call(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        if not self.model_router:
            raise RuntimeError("model_call failed: OpenRouter model runtime is not configured.")
        inputs = dict(step.get("inputs") or {})
        prompt = str(inputs.get("prompt") or mission.get("user_goal") or "").strip()
        execution = self.model_router.route(
            task=prompt,
            seat_plan=seat_plan,
            memory_context=inputs.get("memory_context") or {"recap": prompt},
        )
        if not execution.get("ok"):
            return {
                "_status": "failed",
                "output": "",
                "error": execution.get("message") or "model_call failed: model runtime returned ok=false.",
                "proof": {"execution": execution.get("execution", {}), "ok": False},
            }
        return {
            "output": execution.get("answer") or execution.get("message") or "",
            "proof": {"execution": execution.get("execution", {}), "ok": bool(execution.get("ok"))},
        }

    def _judge(self, step: dict[str, Any], *, mission: dict[str, Any], seat_plan: dict[str, Any]) -> dict[str, Any]:
        if not self.model_router:
            raise RuntimeError("judge failed: OpenRouter model runtime is not configured.")
        inputs = dict(step.get("inputs") or {})
        judge_plan = inputs.get("seat_plan") or seat_plan
        prompt = str(inputs.get("prompt") or f"Judge and finalize this mission: {mission.get('user_goal')}")
        execution = self.model_router.route(
            task=prompt,
            seat_plan=judge_plan,
            memory_context=inputs.get("memory_context") or {"recap": prompt},
        )
        if not execution.get("ok"):
            return {
                "_status": "failed",
                "output": "",
                "error": execution.get("message") or "judge failed: model runtime returned ok=false.",
                "proof": {
                    "execution": execution.get("execution", {}),
                    "ok": False,
                    "judge_evidence": dict(inputs.get("judge_evidence") or {}),
                },
            }
        return {
            "output": execution.get("answer") or execution.get("message") or "",
            "proof": {
                "execution": execution.get("execution", {}),
                "ok": bool(execution.get("ok")),
                "judge_evidence": dict(inputs.get("judge_evidence") or {}),
            },
        }

    def _memory_save(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = inputs.get("path")
        if not path:
            raise ValueError("memory_save requires path input.")
        resolved = self._resolve_workspace_path(path)
        if "content" in inputs:
            content = inputs.get("content")
            rendered = json.dumps(content, indent=2, sort_keys=True) + "\n" if not isinstance(content, str) else content
            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(rendered, encoding="utf-8")
        proof = self._file_proof(resolved) if resolved.exists() else {"path": str(resolved), "exists": False}
        if not proof.get("exists"):
            raise FileNotFoundError(f"Memory record does not exist: {resolved.relative_to(self.root)}")
        return {"output": {"path": str(resolved), "saved": True}, "proof": {**proof, "memory_saved": True}}

    def _memory_recall(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        path = self._resolve_workspace_path(inputs.get("path"))
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Memory record does not exist: {path.relative_to(self.root)}")
        text = path.read_text(encoding="utf-8")
        try:
            content: Any = json.loads(text)
        except json.JSONDecodeError:
            content = text
        return {
            "output": {"path": str(path), "content": content},
            "proof": {**self._file_proof(path), "memory_recalled": True},
        }

    def _memory_retrieve(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        query = str(inputs.get("query") or "").strip()
        if not query:
            raise ValueError("memory_retrieve requires query input.")
        limit = max(1, min(int(inputs.get("limit") or 5), 20))
        results = self.flint_retrieval.retrieve(query, limit=limit)
        return {
            "output": {"query": query, "results": results, "result_count": len(results)},
            "proof": {
                "runtime": "flint",
                "memory_retrieved": True,
                "query": query,
                "result_count": len(results),
                "record_ids": [item["record_id"] for item in results],
                "all_results_scored": all(
                    "relevance_score" in item and bool(item.get("relevance_explanation"))
                    for item in results
                ),
                "all_results_trusted": all(item.get("trusted") is True for item in results),
            },
        }

    def _research(self, step: dict[str, Any], *, explicit_url: bool) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        query_text = str(inputs.get("query") or inputs.get("url") or "").strip()
        if not query_text:
            raise ValueError("research execution requires query or url input.")
        if explicit_url and "https://" not in query_text.casefold():
            raise ValueError("research_fetch_url requires an explicit HTTPS URL.")
        query = ResearchQuery(
            query=query_text,
            objective=str(inputs.get("objective") or ""),
            freshness_requirement=str(inputs.get("freshness_requirement") or "CURRENT"),
            allowed_domains=tuple(inputs.get("allowed_domains") or ()),
            blocked_domains=tuple(inputs.get("blocked_domains") or ()),
            maximum_sources=int(inputs.get("maximum_sources") or 5),
            maximum_age_days=int(inputs.get("maximum_age_days") or 30),
            source_types=tuple(inputs.get("source_types") or ("HTML", "JSON", "TEXT", "XML")),
            timeout_seconds=float(inputs.get("timeout_seconds") or step.get("timeout") or 10),
        )
        research = self.internet_intelligence.research(query)
        return self._research_result(research)

    def _research_extract(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        query = ResearchQuery(query=str(inputs.get("url") or "https://source.invalid/"))
        source = self.internet_intelligence.extract_source(
            url=str(inputs.get("url") or "https://source.invalid/"),
            content=str(inputs.get("content") or ""),
            content_type=str(inputs.get("content_type") or "text/html"),
            query=query,
            title_hint=str(inputs.get("title") or ""),
            last_modified=inputs.get("published_at"),
        )
        findings, unknowns, contradictions, events = self.internet_intelligence.synthesize([source])
        research = ResearchResult(
            query=query.query,
            sources=(source,),
            findings=tuple(findings),
            unknowns=tuple(unknowns),
            contradictions=tuple(contradictions),
            retrieval_errors=(),
            completed_at=source.retrieved_at,
            status="COMPLETED",
            provider_used="local_extraction",
            events=tuple(events),
        )
        return self._research_result(research)

    def _research_synthesize(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        sources = [ResearchSource(**item) for item in inputs.get("sources") or []]
        findings, unknowns, contradictions, events = self.internet_intelligence.synthesize(
            sources,
            proposed_findings=inputs.get("findings") or [],
        )
        research = ResearchResult(
            query=str(inputs.get("query") or "structured source synthesis"),
            sources=tuple(sources),
            findings=tuple(findings),
            unknowns=tuple(unknowns),
            contradictions=tuple(contradictions),
            retrieval_errors=(),
            completed_at=str(inputs.get("completed_at") or research_utc_now()),
            status="COMPLETED" if sources else "FAILED",
            provider_used="verified_source_synthesis",
            events=tuple(events),
        )
        return self._research_result(research)

    @staticmethod
    def _research_result(research: ResearchResult) -> dict[str, Any]:
        payload = research.to_dict()
        sources = payload.get("sources") or []
        findings = payload.get("findings") or []
        source_ids = {str(source.get("source_id") or "") for source in sources}
        fact_supported = all(
            finding.get("classification") != "FACT"
            or (
                bool(finding.get("supporting_source_ids"))
                and set(finding.get("supporting_source_ids") or []).issubset(source_ids)
            )
            for finding in findings
        )
        return {
            "_status": "completed" if research.status == "COMPLETED" else "failed",
            "output": payload,
            "error": None
            if research.status == "COMPLETED"
            else next(
                (item.get("message") for item in payload.get("retrieval_errors") or [] if item.get("message")),
                f"Research ended in {research.status}.",
            ),
            "proof": {
                "runtime": "internet_intelligence",
                "read_only": True,
                "research_status": research.status,
                "provider_used": research.provider_used,
                "model_truth": dict(research.model_truth),
                "exact_search_query": research.query,
                "source_count": len(sources),
                "source_ids": sorted(source_ids),
                "content_hashes": [source.get("content_hash") for source in sources],
                "provenance_preserved": all(
                    source.get("source_id")
                    and source.get("url")
                    and source.get("domain")
                    and source.get("retrieved_at")
                    and source.get("content_hash")
                    and source.get("freshness_status")
                    for source in sources
                ),
                "fact_findings_supported": fact_supported,
            },
        }

    def _local_api_get(self, step: dict[str, Any]) -> dict[str, Any]:
        inputs = dict(step.get("inputs") or {})
        url = str(inputs.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise PermissionError("local_api_get only permits http://127.0.0.1 or http://localhost URLs.")
        try:
            with urllib.request.urlopen(url, timeout=int(step.get("timeout") or 5)) as response:
                raw = response.read(200_000).decode("utf-8", errors="replace")
                status = int(getattr(response, "status", 200))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Local API HTTP {exc.code}: {detail[:1000]}") from exc
        try:
            body: Any = json.loads(raw)
        except json.JSONDecodeError:
            body = raw
        return {
            "output": {"url": url, "status": status, "body": body},
            "proof": {"runtime": "local_api", "url": url, "status": status, "bytes": len(raw.encode("utf-8"))},
        }

    def _run_command(self, args: list[str], *, timeout: int, runtime: str) -> dict[str, Any]:
        started = time.perf_counter()
        proc = self.command_runner(
            args,
            cwd=str(self.root),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        proof = {
            "runtime": runtime,
            "command": " ".join(shlex.quote(arg) for arg in args),
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "elapsed_ms": elapsed_ms,
        }
        if proc.returncode != 0:
            raise RuntimeError(f"{runtime} command failed with exit code {proc.returncode}: {proc.stderr.strip()}")
        return {"output": {"stdout": proc.stdout, "stderr": proc.stderr, "exit_code": proc.returncode}, "proof": proof}

    def _resolve_workspace_path(self, value: Any) -> Path:
        if value is None or str(value).strip() == "":
            raise ValueError("A workspace-relative path is required.")
        raw = Path(str(value).strip()).expanduser()
        resolved = raw if raw.is_absolute() else self.root / raw
        resolved = resolved.resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise PermissionError(f"Path escapes FusionDesk workspace: {value}")
        return resolved

    def _approval_requirement(self, step: dict[str, Any], mission: dict[str, Any]) -> dict[str, Any] | None:
        if step.get("approval_granted") is True:
            return None
        if step.get("approval_required"):
            return {
                "reason": str(step.get("approval_reason") or "Step requires explicit human approval before execution."),
                "approval_type": str(step.get("approval_type") or "protected_action"),
            }

        step_type = str(step.get("step_type") or "")
        inputs = dict(step.get("inputs") or {})
        if step_type in {"file_create", "file_update", "memory_save"}:
            raw_path = Path(str(inputs.get("path") or "")).expanduser()
            candidate = raw_path if raw_path.is_absolute() else self.root / raw_path
            try:
                candidate.resolve().relative_to(self.root)
            except ValueError:
                return {
                    "reason": "Filesystem writes outside the approved FusionDesk workspace require explicit approval.",
                    "approval_type": "filesystem_write_outside_workspace",
                }
            if candidate.name == ".env" or candidate.name.startswith(".env."):
                return {
                    "reason": "Credential or environment configuration changes require explicit approval.",
                    "approval_type": "credential_change",
                }

        if step_type == "shell_command":
            command = str(inputs.get("command") or "").strip()
            args = shlex.split(command) if command else []
            protected = self._protected_shell_action(args)
            if protected:
                return {"reason": protected[1], "approval_type": protected[0]}

        goal = str(mission.get("user_goal") or "").casefold()
        if step_type in {"browser_open", "local_api_get"} and any(term in goal for term in ("publish", "post externally", "send campaign")):
            return {"reason": "External publishing requires explicit approval.", "approval_type": "external_publishing"}
        if any(term in goal for term in ("create cloud resource", "start cloud resource", "deploy paid", "launch pod")):
            return {"reason": "Cloud resource creation requires explicit approval.", "approval_type": "cloud_resource_creation"}
        if any(term in goal for term in ("buy ", "purchase ", "place trade", "execute trade", "send payment")):
            return {"reason": "Financial actions require explicit approval.", "approval_type": "financial_action"}
        return None

    def _validate_capability_contract(self, step: dict[str, Any]) -> str | None:
        contract = step.get("capability_contract")
        if contract is None:
            return None
        if step.get("step_type") == "capability_unavailable":
            return None
        capability_id = str(step.get("capability_id") or "")
        if not capability_id or capability_id != str(contract.get("capability_id") or ""):
            return "Runtime step capability does not match its resolver contract."
        if contract.get("status") not in {"LIVE", "PARTIAL"}:
            return f"Capability {capability_id} is not executable: {contract.get('status') or 'UNKNOWN'}."
        runtime_mapping = self.CAPABILITY_RUNTIMES.get(capability_id)
        if not runtime_mapping:
            return f"Capability {capability_id} has no RuntimeDispatcher adapter."
        _, _, expected_step_type = runtime_mapping.partition(":")
        if expected_step_type and expected_step_type != str(step.get("step_type") or ""):
            return (
                f"Capability {capability_id} requires adapter {expected_step_type}, "
                f"not {step.get('step_type') or 'unknown'}."
            )
        return None

    @staticmethod
    def _protected_shell_action(args: list[str]) -> tuple[str, str] | None:
        if not args:
            return None
        command = args[0]
        if command in {"pip", "pip3", "npm", "pnpm", "yarn", "brew", "apt", "apt-get"} and "install" in args:
            return "package_installation", "Package installation requires explicit approval."
        if command in {"python", "python3"} and len(args) >= 4 and args[1:3] == ["-m", "pip"] and "install" in args[3:]:
            return "package_installation", "Package installation requires explicit approval."
        if command in {"curl", "wget"}:
            return "package_installation", "Remote download or installer commands require explicit approval."
        if command in {"rm", "rmdir", "mv", "dd", "mkfs", "chmod", "chown", "sudo"}:
            return "destructive_shell", "Destructive or privilege-changing shell commands require explicit approval."
        if command == "git" and len(args) > 1 and args[1] in {"commit", "push", "reset", "clean", "checkout", "switch"}:
            return "git_write", "Git commit, push, reset, clean, checkout, or branch switching requires explicit approval."
        if command in {"aws", "gcloud", "az", "vercel", "netlify", "runpodctl"}:
            return "cloud_resource_creation", "Cloud or deployment commands require explicit approval."
        return None

    def _file_proof(self, path: Path) -> dict[str, Any]:
        return {
            "path": str(path),
            "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else 0,
            "sha256": self.sha256(path) if path.exists() and path.is_file() else None,
        }

    @staticmethod
    def _shell_allowed(args: list[str]) -> bool:
        if not args:
            return False
        if args[0] in {"pwd", "ls", "cat"}:
            return True
        if len(args) >= 2 and args[0] == "git" and args[1] in {"status", "log", "diff", "rev-parse"}:
            return True
        return False
