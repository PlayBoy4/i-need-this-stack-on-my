"""Deterministic mission requirements and completion gates.

This module translates an already-classified executive intent into requirements
that runtime compilation and verification must satisfy.  It never executes a
capability and it never allows model or Judge output to replace required tool
evidence.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


REQUIREMENT_FAILURE_CODES = {
    "REQUIRED_CAPABILITY_NOT_COMPILED",
    "REQUIRED_CAPABILITY_NOT_EXECUTED",
    "REQUIRED_PROVENANCE_MISSING",
    "REQUIRED_FRESHNESS_MISSING",
    "REQUIRED_SOURCE_RETRIEVAL_FAILED",
    "PROHIBITED_SUBSTITUTION_ATTEMPTED",
    "REQUIRED_EVIDENCE_MISSING",
}


STEP_PROVIDES = {
    "research.search": {"research.search", "research.extract"},
    "research.fetch_url": {"research.fetch_url", "research.extract"},
    "model.generate": {"model.generate", "research.synthesize"},
    "repository.analyze": {"repository.analyze", "file.search", "file.read"},
}


@dataclass(frozen=True)
class MissionRequirements:
    requested_outcome: str
    required_capabilities: Sequence[str]
    required_evidence_types: Sequence[str]
    freshness_requirement: str | None
    provenance_required: bool
    verification_requirements: Sequence[str]
    prohibited_substitutions: Sequence[str]
    success_criteria: Sequence[str]

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in (
            "required_capabilities",
            "required_evidence_types",
            "verification_requirements",
            "prohibited_substitutions",
            "success_criteria",
        ):
            payload[key] = list(payload[key])
        return payload

    @classmethod
    def from_intent(
        cls,
        *,
        raw_input: str,
        intent_type: str,
        requested_outcome: str,
        required_capabilities: Sequence[str],
        success_criteria: Sequence[str],
    ) -> "MissionRequirements":
        text = str(raw_input or "").casefold()
        declared = list(dict.fromkeys(str(item) for item in required_capabilities if str(item).strip()))
        capabilities = [item for item in declared if item in {"judge.verify", "memory.save", "memory.retrieve"}]
        evidence = ["verification_contract_acceptance", "flint_persistence"]
        verification = ["all mandatory capabilities executed", "all mandatory evidence accepted"]
        substitutions: list[str] = []
        freshness: str | None = None
        provenance = False

        sourced_research = (
            intent_type == "research"
            or any(term in text for term in ("sourced", "source provenance", "public information", "public sources", "official documentation"))
            or ("current" in text and any(term in text for term in ("research", "search", "web", "public", "news", "documentation")))
        )
        explicit_url = bool(re.search(r"https://[^\s)]+", text))
        if sourced_research:
            capabilities = [
                item for item in capabilities if item not in {"research.search", "research.fetch_url"}
            ]
            capabilities.insert(0, "research.fetch_url" if explicit_url else "research.search")
            for item in ("research.extract", "research.synthesize", "judge.verify", "memory.save"):
                if item not in capabilities:
                    capabilities.append(item)
            evidence.extend(
                (
                    "retrieved_source_content",
                    "source_provenance",
                    "source_freshness",
                    "evidence_backed_finding",
                )
            )
            freshness = "CURRENT"
            provenance = True
            substitutions.extend(
                (
                    "model.generate without retrieved public-source evidence",
                    "Judge approval without retrieved public-source evidence",
                    "cached Flint memory without fresh public-source evidence",
                )
            )
            verification.append("FACT findings link to retrieved source IDs and content hashes")

        if "repository.inspect" in capabilities:
            evidence.append("repository_inspection")
            substitutions.append("model description without repository or filesystem evidence")
        elif intent_type == "inspect" and any(term in text for term in ("repository", "registry", "codebase", "git")):
            capabilities.insert(0, "repository.inspect")
            evidence.append("repository_inspection")
            substitutions.append("model description without repository or filesystem evidence")
        repository_analysis_requested = (
            "repository.analyze" in declared
            and any(term in text for term in ("repository", "codebase"))
        )
        if repository_analysis_requested:
            insert_at = 1 if "repository.inspect" in capabilities else 0
            capabilities.insert(insert_at, "repository.analyze")
            if "model.generate" in declared:
                capabilities.append("model.generate")
            evidence.append("repository_source_evidence")
            substitutions.append("repository summary without verified source-code chunks")
        browser_declared = [item for item in declared if item.startswith("browser.")]
        if browser_declared:
            capabilities.extend(item for item in browser_declared if item not in capabilities)
            evidence.append("browser_runtime_evidence")
            substitutions.append("model description without BrowserRuntime evidence")
        coding_declared = [item for item in declared if item.startswith("coding.") or item == "test.run"]
        coding_requested = intent_type == "build" or bool(
            re.search(r"\b(?:implement|build|fix|develop|code)\b", text)
            or re.search(r"\badd\s+(?:a\s+)?feature\b", text)
        )
        if coding_declared and coding_requested:
            if intent_type == "build":
                capabilities = list(declared)
                evidence.append("repository_source_evidence")
                substitutions.append(
                    "implementation plan without verified repository source-code chunks"
                )
            else:
                capabilities.extend(item for item in coding_declared if item not in capabilities)
            evidence.extend(("coding_patch_evidence", "test_execution_evidence"))
            substitutions.append("model-generated patch description without CodingRuntime patch and test evidence")

        return cls(
            requested_outcome=requested_outcome,
            required_capabilities=tuple(dict.fromkeys(capabilities)),
            required_evidence_types=tuple(dict.fromkeys(evidence)),
            freshness_requirement=freshness,
            provenance_required=provenance,
            verification_requirements=tuple(dict.fromkeys(verification)),
            prohibited_substitutions=tuple(dict.fromkeys(substitutions)),
            success_criteria=tuple(success_criteria),
        )


def validate_compilation(requirements: Mapping[str, Any], steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    compiled = _provided_capabilities(steps)
    compiled.update({"memory.retrieve", "memory.save"})
    required = {str(item) for item in requirements.get("required_capabilities") or []}
    missing = sorted(required - compiled)
    failures = [
        _failure(
            "REQUIRED_CAPABILITY_NOT_COMPILED",
            f"Required capability {capability_id} is absent from compiled runtime steps.",
            capability_id=capability_id,
            reason="Mission compilation omitted a mandatory capability selected by Executive intent.",
        )
        for capability_id in missing
    ]
    research_required = bool(required & {"research.search", "research.fetch_url"})
    has_research = bool(compiled & {"research.search", "research.fetch_url"})
    has_model = "model.generate" in compiled
    if research_required and has_model and not has_research:
        failures.append(
            _failure(
                "PROHIBITED_SUBSTITUTION_ATTEMPTED",
                "Model generation cannot substitute for required public-source retrieval.",
                capability_id="model.generate",
                reason="Sourced research requires a research runtime step before synthesis.",
            )
        )
    return _result(failures, compiled_capabilities=sorted(compiled), missing_capabilities=missing)


def validate_execution(requirements: Mapping[str, Any], steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    completed_steps = [step for step in steps if str(step.get("status")) in {"complete", "completed"}]
    executed = _provided_capabilities(completed_steps)
    executed.update({"memory.retrieve", "memory.save"})
    required = {str(item) for item in requirements.get("required_capabilities") or []}
    failures = [
        _failure(
            "REQUIRED_CAPABILITY_NOT_EXECUTED",
            f"Required capability {capability_id} did not complete.",
            capability_id=capability_id,
            reason="No completed verified runtime step provides this capability.",
        )
        for capability_id in sorted(required - executed)
    ]

    research_required = bool(required & {"research.search", "research.fetch_url"})
    research_steps = [
        step for step in completed_steps if str(step.get("capability_id")) in {"research.search", "research.fetch_url"}
    ]
    if research_required:
        if not research_steps:
            failures.append(
                _failure(
                    "REQUIRED_SOURCE_RETRIEVAL_FAILED",
                    "No public source retrieval completed.",
                    reason="A sourced-research mission cannot complete without a research runtime result.",
                )
            )
        else:
            failures.extend(_validate_research_evidence(research_steps))

    evidence_types = set(requirements.get("required_evidence_types") or [])
    if "repository_inspection" in evidence_types and not _has_verified_capability(completed_steps, "repository.inspect"):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "Repository inspection evidence is missing.", evidence_type="repository_inspection"))
    if "repository_source_evidence" in evidence_types and not _has_verified_capability(
        completed_steps, "repository.analyze"
    ):
        failures.append(
            _failure(
                "REQUIRED_EVIDENCE_MISSING",
                "Verified repository source chunks are missing.",
                evidence_type="repository_source_evidence",
            )
        )
    if "browser_runtime_evidence" in evidence_types and not any(
        str(step.get("capability_id") or "").startswith("browser.") and _verified(step) for step in completed_steps
    ):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "BrowserRuntime evidence is missing.", evidence_type="browser_runtime_evidence"))
    if "coding_patch_evidence" in evidence_types and not _has_verified_capability(completed_steps, "coding.patch.apply"):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "Coding patch evidence is missing.", evidence_type="coding_patch_evidence"))
    if "test_execution_evidence" in evidence_types and not _has_verified_capability(completed_steps, "test.run"):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "Coding test evidence is missing.", evidence_type="test_execution_evidence"))
    return _result(failures, executed_capabilities=sorted(executed))


def _validate_research_evidence(steps: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    sources: list[Mapping[str, Any]] = []
    findings: list[Mapping[str, Any]] = []
    for step in steps:
        output = step.get("output") or {}
        if isinstance(output, Mapping) and isinstance(output.get("output"), Mapping):
            output = output["output"]
        if isinstance(output, Mapping):
            sources.extend(item for item in output.get("sources") or [] if isinstance(item, Mapping))
            findings.extend(item for item in output.get("findings") or [] if isinstance(item, Mapping))
    if not sources:
        return [_failure("REQUIRED_SOURCE_RETRIEVAL_FAILED", "Research returned no safely retrieved sources.")]
    required_fields = ("source_id", "url", "domain", "retrieved_at", "content_hash", "content_excerpt", "freshness_status")
    if any(not all(source.get(field) for field in required_fields) for source in sources):
        failures.append(_failure("REQUIRED_PROVENANCE_MISSING", "A retrieved source lacks URL, domain, hash, timestamp, content, or freshness provenance."))
    if any(str(source.get("freshness_status") or "").upper() in {"", "UNKNOWN"} for source in sources):
        failures.append(_failure("REQUIRED_FRESHNESS_MISSING", "A retrieved source has no determinate freshness state."))
    source_ids = {str(source.get("source_id")) for source in sources if source.get("content_excerpt") and source.get("content_hash")}
    facts = [item for item in findings if str(item.get("classification")) == "FACT"]
    if not facts or any(not set(item.get("supporting_source_ids") or []).intersection(source_ids) for item in facts):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "No FACT is linked to retrieved supporting source content.", evidence_type="evidence_backed_finding"))
    if any(not _verified(step) for step in steps):
        failures.append(_failure("REQUIRED_EVIDENCE_MISSING", "Verification Contract did not accept the research evidence.", evidence_type="verification_contract_acceptance"))
    return failures


def _provided_capabilities(steps: Sequence[Mapping[str, Any]]) -> set[str]:
    provided: set[str] = set()
    for step in steps:
        if step.get("step_type") == "capability_unavailable":
            continue
        capability_id = str(step.get("capability_id") or step.get("requested_capability_id") or "")
        if capability_id:
            provided.add(capability_id)
            provided.update(STEP_PROVIDES.get(capability_id, set()))
    return provided


def _has_verified_capability(steps: Sequence[Mapping[str, Any]], capability_id: str) -> bool:
    return any(capability_id in STEP_PROVIDES.get(str(step.get("capability_id")), {str(step.get("capability_id"))}) and _verified(step) for step in steps)


def _verified(step: Mapping[str, Any]) -> bool:
    return str((step.get("verification") or {}).get("state")) == "VERIFIED"


def _failure(code: str, message: str, **metadata: Any) -> dict[str, Any]:
    return {"code": code, "message": message, **metadata}


def _result(failures: Sequence[Mapping[str, Any]], **metadata: Any) -> dict[str, Any]:
    return {
        "ok": not failures,
        "state": "VERIFIED" if not failures else "FAILED",
        "confidence": 1.0 if not failures else 0.0,
        "validated_at": utc_now(),
        "failures": [dict(item) for item in failures],
        **metadata,
    }


__all__ = [
    "MissionRequirements",
    "REQUIREMENT_FAILURE_CODES",
    "validate_compilation",
    "validate_execution",
]
