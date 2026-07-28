"""Registry-driven capability resolution for FusionDesk missions.

The resolver translates mission intent into capability requirements, joins the
connector registry with Reality Context reachability evidence, and returns only
truthful execution paths. It does not execute tools or infer that registration
means availability.
"""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .reality_context import capability_access_report


ROOT = Path(__file__).resolve().parents[2]
CONNECTOR_REGISTRY_PATH = ROOT / "fusiondesk" / "connectors" / "registry.json"

CAPABILITY_STATES = {
    "LIVE",
    "PARTIAL",
    "REGISTERED_ONLY",
    "MISSING_ADAPTER",
    "MISSING_CONFIGURATION",
    "MISSING_CREDENTIAL",
    "RATE_LIMITED",
    "AUTH_FAILED",
    "PROVIDER_ERROR",
    "EGRESS_BLOCKED",
    "DISABLED",
    "UNKNOWN",
}

EXECUTABLE_STATES = {"LIVE", "PARTIAL"}

STATE_MAP = {
    "LIVE_AND_REACHABLE": "LIVE",
    "IMPLEMENTED_AWAITING_PROOF": "PARTIAL",
    "DEGRADED": "PARTIAL",
    "STALE_PROOF": "PARTIAL",
    "MISSING_CONFIGURATION": "MISSING_CONFIGURATION",
    "WIRED_BUT_MISSING_CONFIGURATION": "MISSING_CONFIGURATION",
    "WIRED_BUT_MISSING_CREDENTIAL": "MISSING_CREDENTIAL",
    "REGISTERED_BUT_NOT_WIRED": "MISSING_ADAPTER",
    "PLACEHOLDER": "REGISTERED_ONLY",
    "DISABLED": "DISABLED",
    "RATE_LIMITED": "RATE_LIMITED",
    "AUTH_FAILED": "AUTH_FAILED",
    "PROVIDER_ERROR": "PROVIDER_ERROR",
    "EGRESS_BLOCKED": "EGRESS_BLOCKED",
}

# Fallbacks are intentionally narrow. Every entry must preserve the requested
# outcome; opening a browser is not a fallback for reading or researching it.
DECLARED_FALLBACKS = {
    "judge.verify": ["model.compare"],
    "model.compare": ["judge.verify"],
    "model.route": ["model.generate"],
    "repo.read": ["repository.inspect"],
}

STEP_CAPABILITIES = {
    "directory_list": "file.search",
    "file_read": "file.read",
    "file_create": "file.write",
    "file_update": "file.patch",
    "browser_open": "browser.open",
    "browser_action": "browser.inspect",
    "coding_operation": "coding.inspect",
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

VERIFICATION_METHODS = {
    "file.search": "directory existence and entry-count proof",
    "file.read": "workspace path, byte count, and SHA-256 proof",
    "file.write": "workspace path, byte count, and SHA-256 proof",
    "file.patch": "previous and resulting SHA-256 proof",
    "process.run": "exit code, stdout, stderr, and elapsed-time proof",
    "test.run": "test command exit code and persisted validation result",
    "coding.workspace.create": "approved scope, baseline hashes, Git state, and persisted workspace evidence",
    "coding.inspect": "repository-relative paths, content read-back, byte count, and SHA-256 evidence",
    "coding.patch.propose": "declared file scope, validated unified diff, limits, risk, and approval evidence",
    "coding.patch.apply": "before/after hashes, actual diff, read-back, undeclared-file check, and artifact persistence",
    "coding.diff.inspect": "actual diff paths remain inside the declared mission scope",
    "coding.rollback": "before-image restoration, baseline hashes, and unrelated-change preservation",
    "coding.workspace.close": "persisted closed workspace state",
    "repository.inspect": "read-only Git command exit code and output proof",
    "repository.analyze": "bounded source-file scan with paths, line ranges, content, SHA-256, and manifest proof",
    "browser.open": "browser process exit-code proof",
    "browser.session.create": "live Chrome process and CDP session proof",
    "browser.navigate": "requested URL, final URL, title, load, and timestamp proof",
    "browser.inspect": "visible content plus accessibility or DOM evidence",
    "browser.extract_text": "visible rendered text plus source URL evidence",
    "browser.click": "unique target plus before/after observable state proof",
    "browser.type": "editable target, observable value, and no-submission proof",
    "browser.scroll": "post-scroll rendered-page observation proof",
    "browser.screenshot": "nonempty PNG, SHA-256, URL, and timestamp proof",
    "browser.session.close": "closed process-local session proof",
    "model.generate": "provider response with actual model and attempt history",
    "model.route": "provider response with selected and actual model",
    "model.compare": "Judge response with actual model and fallback history",
    "judge.verify": "Judge response with actual model and fallback history",
    "memory.save": "persisted path, byte count, and SHA-256 proof",
    "memory.recall": "persisted path, content, and SHA-256 proof",
    "memory.retrieve": "trusted records with relevance scores, explanations, provenance, and conflict references",
    "research.search": "provider identity, exact query, retrieved sources, content hashes, provenance, and freshness",
    "research.fetch_url": "public HTTPS URL, source hash, retrieval timestamp, content type, and freshness",
    "research.extract": "source text, normalized metadata, content hash, and provenance",
    "research.synthesize": "FACT source references, inference downgrades, unknowns, and contradiction records",
    "local_api.get": "loopback URL, HTTP status, and response-byte proof",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class CapabilityResolver:
    """Resolve mission intent against registered, evidenced capabilities."""

    def __init__(
        self,
        *,
        root: Path | str = ROOT,
        registry_path: Path | str | None = None,
        runtime_dispatcher: Any | None = None,
        access_report_provider: Callable[..., dict[str, Any]] | None = None,
    ):
        self.root = Path(root).resolve()
        self.registry_path = Path(registry_path or CONNECTOR_REGISTRY_PATH)
        self.runtime_dispatcher = runtime_dispatcher
        self.access_report_provider = access_report_provider or capability_access_report

    def resolve(
        self,
        intent: str,
        *,
        reality_context: dict[str, Any] | None = None,
        required_capabilities: list[str] | None = None,
    ) -> dict[str, Any]:
        """Return selected paths and unavailable requirements for one mission."""

        mission_intent = str(intent or "").strip()
        if not mission_intent:
            raise ValueError("mission intent is required")

        generated_at = utc_now()
        events = [self._event(ExecutiveEvent.CAPABILITY_DISCOVERY_STARTED, "Capability discovery started.", intent=mission_intent)]
        registry = self._load_registry()
        access_report = self._access_report(reality_context)
        catalog = self._build_catalog(registry, access_report)
        requirements = self._explicit_requirements(required_capabilities) if required_capabilities is not None else self._infer_requirements(mission_intent)

        selected: list[dict[str, Any]] = []
        unavailable: list[dict[str, Any]] = []
        matched_ids: set[str] = set()
        for requirement in requirements:
            candidates = list(requirement["candidates"])
            matched = [catalog[capability_id] for capability_id in candidates if capability_id in catalog]
            for contract in matched:
                if contract["capability_id"] in matched_ids:
                    continue
                matched_ids.add(contract["capability_id"])
                events.append(
                    self._event(
                        ExecutiveEvent.CAPABILITY_MATCH_FOUND,
                        f"Matched {contract['capability_id']} for {requirement['name']}.",
                        capability_id=contract["capability_id"],
                        requirement_id=requirement["requirement_id"],
                        status=contract["status"],
                    )
                )

            chosen = next((contract for contract in matched if self._is_executable(contract)), None)
            selection_trace = self._selection_trace(
                requirement=requirement,
                candidates=candidates,
                catalog=catalog,
                selected_capability=chosen["capability_id"] if chosen else None,
            )
            if chosen:
                fallback_used = chosen["capability_id"] != candidates[0]
                path = {
                    "requirement_id": requirement["requirement_id"],
                    "requirement_name": requirement["name"],
                    "requested_capability": candidates[0],
                    "selected_capability": chosen["capability_id"],
                    "fallback_used": fallback_used,
                    "fallback_reason": self._fallback_reason(catalog.get(candidates[0])) if fallback_used else None,
                    "contract": chosen,
                    "selection_trace": selection_trace,
                }
                selected.append(path)
                if fallback_used:
                    events.append(
                        self._event(
                            ExecutiveEvent.CAPABILITY_FALLBACK_SELECTED,
                            f"Selected {chosen['capability_id']} as fallback for {candidates[0]}.",
                            capability_id=chosen["capability_id"],
                            requested_capability=candidates[0],
                            fallback_reason=path["fallback_reason"],
                        )
                    )
                events.append(
                    self._event(
                        ExecutiveEvent.CAPABILITY_SELECTED,
                        f"Selected {chosen['capability_id']} for execution.",
                        capability_id=chosen["capability_id"],
                        requirement_id=requirement["requirement_id"],
                        runtime=chosen["runtime"],
                        adapter=chosen["adapter"],
                    )
                )
                continue

            primary = catalog.get(candidates[0]) or self._unknown_contract(candidates[0], generated_at)
            missing = {
                "requirement_id": requirement["requirement_id"],
                "requirement_name": requirement["name"],
                "requested_capability": candidates[0],
                "candidates": matched or [primary],
                "reason": primary.get("failure_reason") or f"No executable registered path exists for {candidates[0]}.",
                "selection_trace": selection_trace,
            }
            unavailable.append(missing)
            events.append(
                self._event(
                    ExecutiveEvent.CAPABILITY_UNAVAILABLE,
                    missing["reason"],
                    capability_id=candidates[0],
                    requirement_id=requirement["requirement_id"],
                    status=primary["status"],
                )
            )

        execution_ready = not unavailable and bool(selected)
        if execution_ready:
            events.append(
                self._event(
                    ExecutiveEvent.CAPABILITY_EXECUTION_READY,
                    f"{len(selected)} capability path(s) are ready for execution.",
                    capability_count=len(selected),
                )
            )

        required_contracts = [path["contract"] for path in selected]
        required_contracts.extend(
            item["candidates"][0]
            for item in unavailable
            if item.get("candidates")
        )
        required_connectors = sorted(
            {
                str(contract["connector_id"])
                for contract in required_contracts
                if contract.get("connector_id") not in {None, "fusiondesk_runtime"}
            }
        )

        return {
            "intent": mission_intent,
            "generated_at": generated_at,
            "registry_path": str(self.registry_path),
            "required_capabilities": requirements,
            "available_paths": selected,
            "unavailable_capabilities": unavailable,
            "execution_ready": execution_ready,
            "approval_required": any(path["contract"]["approval_required"] for path in selected),
            "required_connectors": required_connectors,
            "events": events,
        }

    def catalog(self, *, reality_context: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
        """Return the normalized contract for every registered capability."""

        return self._build_catalog(self._load_registry(), self._access_report(reality_context))

    def bind_runtime_steps(
        self,
        steps: list[dict[str, Any]],
        resolution: dict[str, Any],
        *,
        reality_context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Attach selected capability contracts and validate every executable step."""

        contracts = {
            path["selected_capability"]: path["contract"]
            for path in resolution.get("available_paths") or []
        }
        selected_paths = {
            path["requested_capability"]: path
            for path in resolution.get("available_paths") or []
        }
        catalog = self._build_catalog(self._load_registry(), self._access_report(reality_context))
        bound: list[dict[str, Any]] = []
        for step in steps:
            if step.get("step_type") == "capability_unavailable":
                bound.append(step)
                continue
            requested_capability = self.capability_for_step(step)
            selected_path = selected_paths.get(requested_capability)
            capability_id = str((selected_path or {}).get("selected_capability") or requested_capability)
            contract = (selected_path or {}).get("contract") or contracts.get(capability_id) or catalog.get(capability_id)
            if contract is not None and self._is_executable(contract) and capability_id not in contracts:
                runtime_path = {
                    "requirement_id": f"runtime_{capability_id.replace('.', '_')}",
                    "requirement_name": f"Runtime step {step.get('step_type')}",
                    "requested_capability": capability_id,
                    "selected_capability": capability_id,
                    "fallback_used": False,
                    "fallback_reason": None,
                    "contract": contract,
                    "selection_trace": self._selection_trace(
                        requirement={
                            "requirement_id": f"runtime_{capability_id.replace('.', '_')}",
                            "name": f"Runtime step {step.get('step_type')}",
                        },
                        candidates=[capability_id],
                        catalog=catalog,
                        selected_capability=capability_id,
                    ),
                }
                resolution.setdefault("available_paths", []).append(runtime_path)
                resolution.setdefault("required_capabilities", []).append(
                    self._requirement(runtime_path["requirement_id"], runtime_path["requirement_name"], [capability_id])
                )
                resolution.setdefault("events", []).append(
                    self._event(
                        ExecutiveEvent.CAPABILITY_MATCH_FOUND,
                        f"Matched {capability_id} for compiled runtime step {step.get('step_id')}.",
                        capability_id=capability_id,
                        requirement_id=runtime_path["requirement_id"],
                        status=contract["status"],
                    )
                )
                resolution.setdefault("events", []).append(
                    self._event(
                        ExecutiveEvent.CAPABILITY_SELECTED,
                        f"Selected {capability_id} for compiled runtime step {step.get('step_id')}.",
                        capability_id=capability_id,
                        requirement_id=runtime_path["requirement_id"],
                        runtime=contract["runtime"],
                        adapter=contract["adapter"],
                    )
                )
                contracts[capability_id] = contract
            updated = {
                **step,
                "requested_capability_id": requested_capability,
                "capability_id": capability_id,
                "capability_contract": contract,
                "capability_selection_trace": (selected_path or {}).get("selection_trace")
                or self._selection_trace(
                    requirement={
                        "requirement_id": f"runtime_{capability_id.replace('.', '_')}",
                        "name": f"Runtime step {step.get('step_type')}",
                    },
                    candidates=[capability_id],
                    catalog=catalog,
                    selected_capability=capability_id if contract is not None and self._is_executable(contract) else None,
                ),
                "verification_method": (contract or {}).get("verification_method"),
                "verification_required": True,
            }
            if contract is None or not self._is_executable(contract):
                unknown = contract or self._unknown_contract(capability_id, utc_now())
                updated = self.unavailable_step(
                    step_id=str(step.get("step_id") or "step-unknown"),
                    contract=unknown,
                    requirement_name=f"runtime step {step.get('step_type')}",
                    selection_trace=updated["capability_selection_trace"],
                )
                resolution["execution_ready"] = False
            bound.append(updated)
        resolution["approval_required"] = any(
            path["contract"].get("approval_required") for path in resolution.get("available_paths") or []
        )
        return bound

    def unavailable_step(
        self,
        *,
        step_id: str,
        contract: dict[str, Any],
        requirement_name: str,
        selection_trace: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Compile an unavailable contract into the existing dispatcher failure shape."""

        return {
            "step_id": step_id,
            "step_type": "capability_unavailable",
            "assigned_seat": "planner",
            "runtime": contract.get("connector_id") or "unavailable",
            "capability_id": contract.get("capability_id"),
            "capability_contract": contract,
            "capability_selection_trace": selection_trace or {
                "requested_capability_or_intent": contract.get("capability_id"),
                "requirement_id": None,
                "requirement_name": requirement_name,
                "decision_policy": "declared_candidate_order_first_executable",
                "candidate_capabilities": [
                    {
                        "capability_id": contract.get("capability_id"),
                        "order": 0,
                        "status": contract.get("status") or "UNKNOWN",
                        "runtime": contract.get("runtime"),
                        "adapter": contract.get("adapter"),
                        "considered": True,
                        "executable": False,
                        "selected": False,
                        "selection_rationale": None,
                        "rejection_reason": contract.get("failure_reason")
                        or f"Capability state is {contract.get('status') or 'UNKNOWN'}.",
                    }
                ],
                "selected_capability": None,
                "selection_rationale": "No executable candidate was available.",
            },
            "inputs": {
                "capability": f"{contract.get('connector_id') or 'unregistered'}:{contract.get('capability_id')}",
                "current_state": contract.get("registry_state") or contract.get("status") or "UNKNOWN",
                "resolver_status": contract.get("status") or "UNKNOWN",
                "failure_reason": contract.get("failure_reason") or f"{requirement_name} is unavailable.",
                "missing_environment_variables": contract.get("missing_credentials") or [],
                "setup_location": contract.get("setup_location"),
                "next_setup_action": contract.get("next_setup_action"),
                "restart_required": bool(contract.get("restart_required")),
            },
            "timeout": 1,
            "approval_required": False,
            "status": "pending",
            "output": None,
            "error": None,
            "proof": {},
        }

    @staticmethod
    def capability_for_step(step: dict[str, Any]) -> str:
        step_type = str(step.get("step_type") or "")
        if step_type == "shell_command":
            command = str((step.get("inputs") or {}).get("command") or "").strip()
            return "repository.inspect" if command == "pwd" or command.startswith("git ") else "process.run"
        if step_type == "browser_action":
            return str((step.get("inputs") or {}).get("capability_id") or "browser.inspect")
        if step_type == "coding_operation":
            return str((step.get("inputs") or {}).get("operation") or "coding.inspect")
        return STEP_CAPABILITIES.get(step_type, f"runtime.{step_type or 'unknown'}")

    def _load_registry(self) -> dict[str, Any]:
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"connectors": [], "error": str(exc)}
        return data if isinstance(data, dict) else {"connectors": [], "error": "Connector registry must be an object."}

    def _access_report(self, reality_context: dict[str, Any] | None) -> dict[str, Any]:
        supplied = (reality_context or {}).get("capability_access") or {}
        if supplied.get("capabilities") is not None:
            return supplied
        try:
            return self.access_report_provider(root=self.root, runtime_dispatcher=self.runtime_dispatcher)
        except TypeError:
            return self.access_report_provider()
        except Exception as exc:
            return {"capabilities": [], "error": str(exc)}

    def _build_catalog(self, registry: dict[str, Any], access_report: dict[str, Any]) -> dict[str, dict[str, Any]]:
        evidence_rows: dict[tuple[str, str], dict[str, Any]] = {}
        for row in access_report.get("capabilities") or []:
            evidence_rows[(str(row.get("connector_id") or ""), str(row.get("capability_id") or ""))] = row

        catalog: dict[str, dict[str, Any]] = {}
        for connector in registry.get("connectors") or []:
            connector_id = str(connector.get("id") or "")
            for capability_id in connector.get("capabilities") or []:
                capability_id = str(capability_id)
                row = evidence_rows.get((connector_id, capability_id), {})
                contract = self._contract(capability_id, connector, row)
                existing = catalog.get(capability_id)
                if existing is None or self._state_rank(contract["status"]) > self._state_rank(existing["status"]):
                    catalog[capability_id] = contract

        for (connector_id, capability_id), row in evidence_rows.items():
            if capability_id in catalog:
                continue
            connector = {
                "id": connector_id or "fusiondesk_runtime",
                "name": "FusionDesk Runtime",
                "description": "Internal FusionDesk runtime capability.",
                "category": "internal_runtime",
                "required_config": [],
                "status": "active",
            }
            catalog[capability_id] = self._contract(capability_id, connector, row)
        return catalog

    def _contract(self, capability_id: str, connector: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        runtime_mapping = row.get("runtime") or dict(getattr(self.runtime_dispatcher, "CAPABILITY_RUNTIMES", {}) or {}).get(capability_id)
        runtime, adapter = self._split_runtime(runtime_mapping)
        registry_state = str(row.get("state") or "UNKNOWN")
        status = self._normalize_state(registry_state, connector, row, runtime_mapping)
        provider_state = str(row.get("provider_state") or "")
        if registry_state == "DEGRADED" and provider_state in {
            "RATE_LIMITED", "AUTH_FAILED", "PROVIDER_ERROR", "EGRESS_BLOCKED", "DISABLED"
        }:
            status = provider_state
        missing_credentials = list(row.get("missing_environment_variables") or [])
        return {
            "capability_id": capability_id,
            "capability_key": row.get("capability_key") or f"{connector.get('id') or 'unknown'}:{capability_id}",
            "name": self._humanize(capability_id),
            "description": f"{connector.get('description') or connector.get('name') or 'Registered capability'} Capability: {capability_id}.",
            "category": str(connector.get("category") or "unknown"),
            "status": status,
            "adapter": adapter,
            "runtime": runtime,
            "permissions": self._permissions(capability_id),
            "approval_required": bool(row.get("approval_required")),
            "verification_method": VERIFICATION_METHODS.get(capability_id, "normalized RuntimeDispatcher proof"),
            "fallback": list(DECLARED_FALLBACKS.get(capability_id, [])),
            "last_verified": row.get("last_verified_at"),
            "connector_id": str(connector.get("id") or "unknown"),
            "registered": True,
            "wired": bool(row.get("wired", runtime_mapping)),
            "configured": bool(row.get("configured", not missing_credentials)),
            "reachable": bool(row.get("reachable")),
            "registry_state": registry_state,
            "public_state": registry_state,
            "failure_reason": row.get("failure_reason"),
            "missing_credentials": missing_credentials,
            "setup_location": row.get("setup_location"),
            "next_setup_action": row.get("next_setup_action"),
            "restart_required": bool(row.get("restart_required")),
            "evidence": {
                "registry": str(self.registry_path),
                "runtime_mapping": runtime_mapping,
                "last_verified": row.get("last_verified_at"),
            },
        }

    def _normalize_state(
        self,
        registry_state: str,
        connector: dict[str, Any],
        row: dict[str, Any],
        runtime_mapping: str | None,
    ) -> str:
        if connector.get("enabled") is False or registry_state == "DISABLED":
            return "DISABLED"
        if registry_state in STATE_MAP:
            return STATE_MAP[registry_state]
        if row.get("reachable"):
            return "LIVE"
        if row.get("missing_environment_variables") and runtime_mapping:
            return "MISSING_CREDENTIAL"
        if not runtime_mapping:
            return "REGISTERED_ONLY" if str(connector.get("id") or "").startswith("social_") else "MISSING_ADAPTER"
        return "PARTIAL" if registry_state == "UNKNOWN" else "UNKNOWN"

    def _infer_requirements(self, intent: str) -> list[dict[str, Any]]:
        text = intent.casefold()
        requirements = [
            self._requirement("model_reasoning", "Model reasoning", ["model.generate"]),
            self._requirement("verification", "Judge verification", ["judge.verify", "model.compare"]),
            self._requirement("memory", "Flint memory persistence", ["memory.save"]),
            self._requirement("memory_retrieval", "Flint long-term retrieval", ["memory.retrieve"]),
        ]

        if self._contains(text, ("repository", "repo", "codebase", "git status", "git rev-parse")):
            requirements.append(self._requirement("repository_inspection", "Repository inspection", ["repository.inspect"]))
        repository_analysis_required = self._contains(
            text,
            (
                "analyze this repository",
                "analyse this repository",
                "summarize this repository",
                "summarise this repository",
                "repository analysis",
                "codebase analysis",
            ),
        )
        if repository_analysis_required:
            requirements.append(
                self._requirement("repository_analysis", "Repository source analysis", ["repository.analyze"])
            )
        if not repository_analysis_required and self._contains(
            text,
            ("audit this repository", "engineering recommendation", "read ", "summarize"),
        ):
            requirements.append(self._requirement("document_analysis", "Document analysis", ["file.read"]))
        if self._contains(text, ("list the files", "list files", "directory listing")):
            requirements.append(self._requirement("file_discovery", "File discovery", ["file.search"]))
        if re.search(r"create\s+a\s+file\s+called\s+", text):
            requirements.extend(
                [
                    self._requirement("artifact_write", "Artifact creation", ["file.write"]),
                    self._requirement("artifact_readback", "Artifact read-back verification", ["file.read"]),
                ]
            )
        public_research = self._contains(
            text,
            (
                "search web",
                "research trends",
                "current news",
                "current public information",
                "public information",
                "online sources",
                "find leads",
                "find clients",
                "businesses in",
            ),
        )
        explicit_public_url = bool(re.search(r"https://[^\s)]+", text))
        if public_research and explicit_public_url:
            requirements.extend(
                [
                    self._requirement("internet_retrieval", "Explicit public URL retrieval", ["research.fetch_url"]),
                    self._requirement("source_extraction", "Public source extraction", ["research.extract"]),
                    self._requirement("research_synthesis", "Evidence-backed research synthesis", ["research.synthesize"]),
                ]
            )
        elif public_research:
            requirements.extend(
                [
                    self._requirement("internet_research", "Public internet search", ["research.search", "web.search"]),
                    self._requirement("source_extraction", "Public source extraction", ["research.extract"]),
                    self._requirement("research_synthesis", "Evidence-backed research synthesis", ["research.synthesize"]),
                ]
            )
        if self._contains(text, ("read github repository", "search github", "github.com/")):
            requirements.append(self._requirement("remote_repository_read", "Remote repository read", ["repo.read"]))
        if self._contains(text, ("live market data", "live market analysis", "current ticker price", "market candles")):
            requirements.append(self._requirement("market_evidence", "Current market evidence", ["market.snapshot"]))
        if "plan" not in text and self._contains(text, ("generate video", "render video", "generate image", "run gpu job")):
            requirements.append(self._requirement("gpu_execution", "GPU execution", ["gpu.job_start"]))
        if self._contains(text, ("browser-control test page", "browser execution proof", "browser control runtime", "public browser read-only proof")):
            for capability_id in (
                "browser.session.create",
                "browser.navigate",
                "browser.inspect",
                "browser.extract_text",
                "browser.screenshot",
                "browser.click",
                "browser.type",
                "browser.session.close",
            ):
                requirements.append(self._requirement(capability_id.replace(".", "_"), self._humanize(capability_id), [capability_id]))
        elif self._contains(text, ("open http://", "open https://")):
            requirements.append(self._requirement("browser_open", "Browser open", ["browser.open"]))
        if self._contains(text, ("isolated coding proof workspace", "fusiondesk coding execution proof", "bounded coding runtime")):
            for capability_id in (
                "coding.workspace.create",
                "coding.inspect",
                "coding.patch.propose",
                "coding.patch.apply",
                "coding.diff.inspect",
                "test.run",
                "coding.rollback",
                "coding.workspace.close",
            ):
                requirements.append(self._requirement(capability_id.replace(".", "_"), self._humanize(capability_id), [capability_id]))
        if self._contains(text, ("local api", "api health", "get http://127.0.0.1", "get http://localhost")):
            requirements.append(self._requirement("local_api", "Local API read", ["local_api.get"]))
        return self._dedupe_requirements(requirements)

    def _explicit_requirements(self, capabilities: list[str] | None) -> list[dict[str, Any]]:
        requirements = []
        for capability_id in capabilities or []:
            capability_id = str(capability_id).strip()
            if not capability_id:
                continue
            candidates = [capability_id, *DECLARED_FALLBACKS.get(capability_id, [])]
            requirements.append(self._requirement(capability_id.replace(".", "_"), self._humanize(capability_id), candidates))
        return self._dedupe_requirements(requirements)

    @staticmethod
    def _requirement(requirement_id: str, name: str, candidates: list[str]) -> dict[str, Any]:
        return {"requirement_id": requirement_id, "name": name, "candidates": list(dict.fromkeys(candidates))}

    @staticmethod
    def _dedupe_requirements(requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        output = []
        for requirement in requirements:
            key = str(requirement["requirement_id"])
            if key in seen:
                continue
            seen.add(key)
            output.append(requirement)
        return output

    @staticmethod
    def _is_executable(contract: dict[str, Any]) -> bool:
        return contract.get("status") in EXECUTABLE_STATES and bool(contract.get("adapter"))

    @staticmethod
    def _fallback_reason(primary: dict[str, Any] | None) -> str:
        if not primary:
            return "Requested capability is not registered."
        return str(primary.get("failure_reason") or f"Requested capability state is {primary.get('status')}.")

    def _selection_trace(
        self,
        *,
        requirement: dict[str, Any],
        candidates: list[str],
        catalog: dict[str, dict[str, Any]],
        selected_capability: str | None,
    ) -> dict[str, Any]:
        """Describe the deterministic capability choice without implying model judgment."""

        selected_index = candidates.index(selected_capability) if selected_capability in candidates else None
        evaluated: list[dict[str, Any]] = []
        for index, capability_id in enumerate(candidates):
            contract = catalog.get(capability_id)
            executable = bool(contract and self._is_executable(contract))
            considered = selected_index is None or index <= selected_index
            selected = capability_id == selected_capability
            rejection_reason = None
            if not selected:
                if not considered:
                    rejection_reason = (
                        f"Shadowed by earlier executable candidate {selected_capability} "
                        "under declared candidate-order policy."
                    )
                elif contract is None:
                    rejection_reason = "Capability is not registered."
                elif not executable:
                    rejection_reason = str(
                        contract.get("failure_reason")
                        or f"Capability state is {contract.get('status') or 'UNKNOWN'}."
                    )
                else:
                    rejection_reason = "Executable candidate was not selected by the declared policy."
            evaluated.append(
                {
                    "capability_id": capability_id,
                    "order": index,
                    "status": (contract or {}).get("status") or "UNKNOWN",
                    "runtime": (contract or {}).get("runtime"),
                    "adapter": (contract or {}).get("adapter"),
                    "considered": considered,
                    "executable": executable,
                    "selected": selected,
                    "selection_rationale": (
                        "First executable capability in declared candidate order." if selected else None
                    ),
                    "rejection_reason": rejection_reason,
                }
            )
        return {
            "requested_capability_or_intent": candidates[0] if candidates else requirement.get("name"),
            "requirement_id": requirement.get("requirement_id"),
            "requirement_name": requirement.get("name"),
            "decision_policy": "declared_candidate_order_first_executable",
            "candidate_capabilities": evaluated,
            "selected_capability": selected_capability,
            "selection_rationale": (
                "Selected the first executable capability in declared candidate order."
                if selected_capability
                else "No executable candidate was available."
            ),
        }

    @staticmethod
    def _split_runtime(runtime_mapping: str | None) -> tuple[str | None, str | None]:
        if not runtime_mapping:
            return None, None
        runtime, separator, adapter = str(runtime_mapping).partition(":")
        return runtime or None, adapter if separator and adapter else runtime or None

    @staticmethod
    def _permissions(capability_id: str) -> list[str]:
        permissions = ["read"]
        if capability_id in {"file.write", "file.patch", "memory.save", "coding.patch.apply", "coding.rollback", "social.publish", "social.schedule"}:
            permissions = ["write"]
        if capability_id in {"process.run", "test.run", "gpu.job_start", "gpu.job_stop"}:
            permissions = ["execute"]
        if capability_id.startswith(("web.", "research.", "browser.", "market.", "repo.", "github.", "social.", "gpu.", "model.")):
            permissions.append("network")
        return list(dict.fromkeys(permissions))

    @staticmethod
    def _humanize(capability_id: str) -> str:
        return " ".join(part.capitalize() for part in capability_id.replace("_", " ").replace(".", " ").split())

    @staticmethod
    def _contains(text: str, phrases: tuple[str, ...]) -> bool:
        return any(phrase in text for phrase in phrases)

    @staticmethod
    def _state_rank(state: str) -> int:
        return {
            "LIVE": 8,
            "PARTIAL": 7,
            "RATE_LIMITED": 6,
            "AUTH_FAILED": 6,
            "PROVIDER_ERROR": 6,
            "EGRESS_BLOCKED": 6,
            "MISSING_CONFIGURATION": 6,
            "MISSING_CREDENTIAL": 5,
            "MISSING_ADAPTER": 4,
            "REGISTERED_ONLY": 3,
            "DISABLED": 2,
            "UNKNOWN": 1,
        }.get(state, 0)

    def _unknown_contract(self, capability_id: str, generated_at: str) -> dict[str, Any]:
        return {
            "capability_id": capability_id,
            "capability_key": f"unregistered:{capability_id}",
            "name": self._humanize(capability_id),
            "description": "No matching capability exists in the FusionDesk registry.",
            "category": "unknown",
            "status": "UNKNOWN",
            "adapter": None,
            "runtime": None,
            "permissions": [],
            "approval_required": False,
            "verification_method": "none",
            "fallback": list(DECLARED_FALLBACKS.get(capability_id, [])),
            "last_verified": None,
            "connector_id": None,
            "registered": False,
            "wired": False,
            "configured": False,
            "reachable": False,
            "registry_state": "UNKNOWN",
            "public_state": "UNKNOWN",
            "failure_reason": f"Capability {capability_id} is not registered.",
            "missing_credentials": [],
            "setup_location": None,
            "next_setup_action": "Register a truthful capability contract and verified adapter before use.",
            "restart_required": False,
            "evidence": {"registry": str(self.registry_path), "runtime_mapping": None, "last_verified": None, "checked_at": generated_at},
        }

    @staticmethod
    def _event(event_type: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        event_type = ExecutiveProtocol.event_name(event_type)
        event = {"at": utc_now(), "stage": event_type, "type": event_type, "message": message}
        event.update({key: value for key, value in metadata.items() if value is not None})
        return event


__all__ = ["CAPABILITY_STATES", "CapabilityResolver"]
