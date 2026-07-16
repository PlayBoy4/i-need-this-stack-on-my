import json
from pathlib import Path

from fusiondesk.core.capability_proofs import CapabilityProofProjection
from fusiondesk.core.executive_router import ExecutiveRouter
from fusiondesk.core.mission_lifecycle import MissionLifecycle
from fusiondesk.core.mission_requirements import validate_compilation, validate_execution
from fusiondesk.core.reality_context import capability_access_report
from fusiondesk.core.runtime_dispatcher import RuntimeDispatcher


def sourced_requirements():
    command = ExecutiveRouter().interpret(
        "Research the official Python pathlib documentation using current, sourced public information. Return facts with source provenance."
    )
    return command.mission_requirements


def step(capability_id, *, status="completed", verified=True, output=None):
    return {
        "step_id": f"step-{capability_id}",
        "capability_id": capability_id,
        "status": status,
        "output": output or {},
        "verification": {"state": "VERIFIED" if verified else "FAILED", "verified_at": "2026-07-16T00:00:00Z"},
    }


def valid_research_output():
    return {
        "sources": [
            {
                "source_id": "source-1",
                "title": "pathlib",
                "url": "https://docs.python.org/3/library/pathlib.html",
                "domain": "docs.python.org",
                "retrieved_at": "2026-07-16T00:00:00Z",
                "content_hash": "a" * 64,
                "content_excerpt": "Pathlib offers classes representing filesystem paths.",
                "freshness_status": "CURRENT",
            }
        ],
        "findings": [
            {
                "classification": "FACT",
                "claim": "Pathlib provides filesystem path classes.",
                "supporting_source_ids": ["source-1"],
            }
        ],
    }


def test_sourced_research_contract_is_persistable_and_requires_public_evidence():
    requirements = sourced_requirements()
    assert requirements["provenance_required"] is True
    assert requirements["freshness_requirement"] == "CURRENT"
    assert "research.search" in requirements["required_capabilities"]
    assert "retrieved_source_content" in requirements["required_evidence_types"]


def test_sourced_research_cannot_compile_to_model_only_steps():
    result = validate_compilation(sourced_requirements(), [step("model.generate"), step("judge.verify")])
    assert result["ok"] is False
    assert "REQUIRED_CAPABILITY_NOT_COMPILED" in {item["code"] for item in result["failures"]}


def test_model_substitution_is_reported_explicitly():
    result = validate_compilation(sourced_requirements(), [step("model.generate"), step("judge.verify")])
    assert "PROHIBITED_SUBSTITUTION_ATTEMPTED" in {item["code"] for item in result["failures"]}


def test_required_research_capability_is_present_in_compiled_steps():
    result = validate_compilation(
        sourced_requirements(),
        [step("research.search"), step("model.generate"), step("judge.verify")],
    )
    assert result["ok"] is True


def test_search_snippet_cannot_satisfy_fact_evidence():
    output = valid_research_output()
    output["sources"][0]["content_excerpt"] = ""
    output["sources"][0]["discovery_snippet"] = "Search snippet only"
    result = validate_execution(sourced_requirements(), [step("research.search", output=output), step("model.generate"), step("judge.verify")])
    assert result["ok"] is False
    assert "REQUIRED_PROVENANCE_MISSING" in {item["code"] for item in result["failures"]}


def test_model_knowledge_cannot_replace_fresh_research_evidence():
    result = validate_execution(sourced_requirements(), [step("model.generate"), step("judge.verify")])
    assert "REQUIRED_SOURCE_RETRIEVAL_FAILED" in {item["code"] for item in result["failures"]}


def test_judge_verified_state_cannot_override_missing_research():
    result = validate_execution(sourced_requirements(), [step("model.generate"), step("judge.verify", verified=True)])
    assert result["state"] == "FAILED"


def test_unavailable_research_provider_does_not_fabricate_completion():
    result = validate_execution(sourced_requirements(), [step("research.search", status="failed", verified=False), step("judge.verify")])
    assert result["ok"] is False
    assert result["executed_capabilities"] == ["judge.verify", "memory.retrieve", "memory.save"]


def test_successful_sourced_research_verifies():
    result = validate_execution(
        sourced_requirements(),
        [step("research.search", output=valid_research_output()), step("model.generate"), step("judge.verify")],
    )
    assert result["state"] == "VERIFIED"


def test_repository_inspection_requires_repository_evidence():
    requirements = ExecutiveRouter().interpret("Inspect the FusionDesk repository").mission_requirements
    result = validate_execution(requirements, [step("model.generate"), step("judge.verify")])
    assert "REQUIRED_EVIDENCE_MISSING" in {item["code"] for item in result["failures"]}


def test_browser_requirement_needs_browser_runtime_evidence():
    requirements = {"required_capabilities": ["browser.navigate"], "required_evidence_types": ["browser_runtime_evidence"]}
    assert validate_execution(requirements, [step("model.generate")])["state"] == "FAILED"


def test_coding_requirement_needs_patch_and_test_evidence():
    requirements = {
        "required_capabilities": ["coding.patch.apply", "test.run"],
        "required_evidence_types": ["coding_patch_evidence", "test_execution_evidence"],
    }
    assert validate_execution(requirements, [step("coding.patch.apply")])["state"] == "FAILED"


def test_required_capability_must_actually_execute():
    requirements = {"required_capabilities": ["repository.inspect"], "required_evidence_types": []}
    result = validate_execution(requirements, [step("repository.inspect", status="failed", verified=False)])
    assert "REQUIRED_CAPABILITY_NOT_EXECUTED" in {item["code"] for item in result["failures"]}


def write_proof_mission(root: Path, capability_id: str, connector_id: str):
    target = root / "flint" / "memory" / "missions"
    target.mkdir(parents=True)
    (target / "proof.json").write_text(json.dumps({
        "id": "proof-mission",
        "execution": {"runtime_steps": [{
            **step(capability_id),
            "capability_contract": {"connector_id": connector_id, "runtime": "runtime"},
        }]},
    }))


def test_durable_local_proof_survives_projection_restart(tmp_path):
    write_proof_mission(tmp_path, "browser.navigate", "browser_automation")
    proof = CapabilityProofProjection(root=tmp_path).load()["proofs"]["browser_automation:browser.navigate"]
    assert proof["current_reachability_classification"] == "LIVE_AND_REACHABLE"


def test_provider_proof_is_stale_without_current_health(tmp_path):
    write_proof_mission(tmp_path, "research.search", "openrouter_web_search")
    proof = CapabilityProofProjection(root=tmp_path).load()["proofs"]["openrouter_web_search:research.search"]
    assert proof["current_reachability_classification"] == "STALE_PROOF"


def test_public_states_are_normalized():
    report = capability_access_report(runtime_dispatcher=RuntimeDispatcher())
    states = {item["state"] for item in report["capabilities"]}
    assert "WIRED_BUT_MISSING_CONFIGURATION" not in states
    assert "WIRED_BUT_MISSING_CREDENTIAL" not in states


def test_duplicate_ids_receive_connector_qualified_keys():
    report = capability_access_report(runtime_dispatcher=RuntimeDispatcher())
    test_rows = [item for item in report["capabilities"] if item["capability_id"] == "test.run"]
    assert len({item["capability_key"] for item in test_rows}) == len(test_rows)
    assert all(":" in item["capability_key"] for item in test_rows)


def test_legacy_mission_without_requirements_remains_readable(tmp_path):
    lifecycle = MissionLifecycle(tmp_path)
    (tmp_path / "legacy.json").write_text(json.dumps({"id": "legacy", "status": "complete"}))
    assert lifecycle.load("legacy")["status"] == "complete"
