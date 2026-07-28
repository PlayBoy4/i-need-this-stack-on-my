from __future__ import annotations

import json
from pathlib import Path

from fusiondesk.core import CapabilityResolver, RuntimeDispatcher
from fusiondesk.core.capability_resolver import DECLARED_FALLBACKS


ROOT = Path(__file__).resolve().parents[1]


def access_row(
    capability_id: str,
    connector_id: str,
    *,
    state: str = "LIVE_AND_REACHABLE",
    runtime: str | None = None,
    approval_required: bool = False,
    missing: list[str] | None = None,
) -> dict:
    return {
        "capability_id": capability_id,
        "connector_id": connector_id,
        "registered": True,
        "wired": runtime is not None,
        "configured": not missing,
        "reachable": state == "LIVE_AND_REACHABLE",
        "approval_required": approval_required,
        "runtime": runtime,
        "state": state,
        "last_verified_at": "2026-07-15T00:00:00Z" if state == "LIVE_AND_REACHABLE" else None,
        "failure_reason": None if state == "LIVE_AND_REACHABLE" else f"{capability_id} is unavailable",
        "missing_environment_variables": missing or [],
        "setup_location": str(ROOT / ".env") if missing else None,
        "next_setup_action": "Configure and restart." if missing else None,
        "restart_required": bool(missing),
    }


def resolver_with_rows(rows: list[dict]) -> CapabilityResolver:
    dispatcher = RuntimeDispatcher(root=ROOT)
    return CapabilityResolver(
        root=ROOT,
        runtime_dispatcher=dispatcher,
        access_report_provider=lambda **_: {"capabilities": rows},
    )


def test_live_capability_selection_returns_complete_contract():
    resolver = resolver_with_rows(
        [access_row("file.read", "local_filesystem", runtime="filesystem:file_read")]
    )

    result = resolver.resolve("Read the document", required_capabilities=["file.read"])

    assert result["execution_ready"] is True
    assert result["unavailable_capabilities"] == []
    path = result["available_paths"][0]
    contract = path["contract"]
    assert path["selected_capability"] == "file.read"
    assert contract["status"] == "LIVE"
    assert contract["adapter"] == "file_read"
    assert contract["runtime"] == "filesystem"
    assert contract["last_verified"] == "2026-07-15T00:00:00Z"
    assert {
        "capability_id",
        "name",
        "description",
        "category",
        "status",
        "adapter",
        "runtime",
        "permissions",
        "approval_required",
        "verification_method",
        "fallback",
        "last_verified",
    } <= contract.keys()
    stages = {event["stage"] for event in result["events"]}
    assert {
        "capability.discovery.started",
        "capability.match.found",
        "capability.selected",
        "capability.execution.ready",
    } <= stages


def test_unavailable_capability_is_reported_without_selection():
    resolver = resolver_with_rows(
        [access_row("web.search", "agent_reach", state="REGISTERED_BUT_NOT_WIRED")]
    )

    result = resolver.resolve("Search current sources", required_capabilities=["web.search"])

    assert result["execution_ready"] is False
    assert result["available_paths"] == []
    unavailable = result["unavailable_capabilities"][0]
    assert unavailable["requested_capability"] == "web.search"
    assert unavailable["candidates"][0]["status"] == "MISSING_ADAPTER"
    assert any(event["stage"] == "capability.unavailable" for event in result["events"])


def test_missing_credential_state_preserves_setup_evidence():
    resolver = resolver_with_rows(
        [
            access_row(
                "model.generate",
                "openrouter",
                state="WIRED_BUT_MISSING_CREDENTIAL",
                runtime="openrouter:model_call",
                missing=["OPENROUTER_API_KEY"],
            )
        ]
    )

    result = resolver.resolve("Generate a response", required_capabilities=["model.generate"])
    contract = result["unavailable_capabilities"][0]["candidates"][0]

    assert contract["status"] == "MISSING_CREDENTIAL"
    assert contract["missing_credentials"] == ["OPENROUTER_API_KEY"]
    assert contract["setup_location"].endswith(".env")
    assert "OPENROUTER_API_KEY" not in json.dumps(contract.get("evidence"))


def test_approval_requirement_is_detected_from_capability_contract():
    resolver = resolver_with_rows(
        [
            access_row(
                "file.write",
                "local_filesystem",
                runtime="filesystem:file_create",
                approval_required=True,
            )
        ]
    )

    result = resolver.resolve("Create an artifact", required_capabilities=["file.write"])

    assert result["execution_ready"] is True
    assert result["approval_required"] is True
    assert result["available_paths"][0]["contract"]["approval_required"] is True


def test_declared_live_fallback_is_selected_with_reason_and_event():
    resolver = resolver_with_rows(
        [
            access_row("judge.verify", "fusiondesk_runtime", state="REGISTERED_BUT_NOT_WIRED"),
            access_row("model.compare", "openrouter", runtime="openrouter:judge"),
        ]
    )

    result = resolver.resolve("Verify the result", required_capabilities=["judge.verify"])
    path = result["available_paths"][0]

    assert path["requested_capability"] == "judge.verify"
    assert path["selected_capability"] == "model.compare"
    assert path["fallback_used"] is True
    assert path["fallback_reason"]
    assert any(event["stage"] == "capability.fallback.selected" for event in result["events"])
    bound = resolver.bind_runtime_steps(
        [
            {
                "step_id": "step-judge",
                "step_type": "judge",
                "runtime": "openrouter",
                "inputs": {},
            }
        ],
        result,
    )
    assert bound[0]["requested_capability_id"] == "judge.verify"
    assert bound[0]["capability_id"] == "model.compare"
    assert bound[0]["capability_contract"]["status"] == "LIVE"


def test_catalog_contains_every_connector_registry_capability():
    resolver = resolver_with_rows([])
    registry = json.loads((ROOT / "fusiondesk" / "connectors" / "registry.json").read_text())
    registered = {
        capability_id
        for connector in registry["connectors"]
        for capability_id in connector["capabilities"]
    }

    catalog = resolver.catalog()

    assert registered <= catalog.keys()
    assert catalog["web.search"]["status"] == "MISSING_ADAPTER"
    assert catalog["social.publish"]["status"] == "REGISTERED_ONLY"
    assert all(contract["status"] in {
        "LIVE",
        "PARTIAL",
        "REGISTERED_ONLY",
        "MISSING_ADAPTER",
        "MISSING_CONFIGURATION",
        "MISSING_CREDENTIAL",
        "DISABLED",
        "UNKNOWN",
    } for contract in catalog.values())


def test_unregistered_capability_is_never_selected_or_reported_live():
    resolver = resolver_with_rows([])

    result = resolver.resolve("Use imaginary capability", required_capabilities=["imaginary.execute"])
    contract = result["unavailable_capabilities"][0]["candidates"][0]

    assert result["available_paths"] == []
    assert result["execution_ready"] is False
    assert contract["registered"] is False
    assert contract["status"] == "UNKNOWN"
    assert contract["adapter"] is None


def test_bound_runtime_step_is_enforced_by_dispatcher(tmp_path):
    resolver = resolver_with_rows(
        [access_row("file.read", "local_filesystem", runtime="filesystem:file_read")]
    )
    resolution = resolver.resolve("Read a file", required_capabilities=["file.read"])
    steps = resolver.bind_runtime_steps(
        [
            {
                "step_id": "step-01",
                "step_type": "file_read",
                "assigned_seat": "researcher",
                "runtime": "filesystem",
                "inputs": {"path": "proof.txt"},
                "timeout": 5,
                "approval_required": False,
            }
        ],
        resolution,
    )
    (tmp_path / "proof.txt").write_text("verified")

    result = RuntimeDispatcher(root=tmp_path).dispatch(steps[0], mission={}, seat_plan={})

    assert result["status"] == "completed"
    assert result["proof"]["capability_id"] == "file.read"
    assert result["proof"]["contract_valid"] is True


def test_selection_trace_proves_file_read_was_never_considered():
    resolver = resolver_with_rows(
        [access_row("file.search", "local_filesystem", runtime="filesystem:directory_list")]
    )

    result = resolver.resolve("List files", required_capabilities=["file.search"])
    trace = result["available_paths"][0]["selection_trace"]

    assert trace["requested_capability_or_intent"] == "file.search"
    assert [item["capability_id"] for item in trace["candidate_capabilities"]] == ["file.search"]
    assert all(item["capability_id"] != "file.read" for item in trace["candidate_capabilities"])


def test_selection_trace_proves_file_read_was_selected_after_rejection(monkeypatch):
    monkeypatch.setitem(DECLARED_FALLBACKS, "file.write", ["file.read"])
    resolver = resolver_with_rows(
        [
            access_row("file.write", "local_filesystem", state="REGISTERED_BUT_NOT_WIRED"),
            access_row("file.read", "local_filesystem", runtime="filesystem:file_read"),
        ]
    )

    result = resolver.resolve("Inspect a file", required_capabilities=["file.write"])
    trace = result["available_paths"][0]["selection_trace"]
    candidates = trace["candidate_capabilities"]

    assert trace["selected_capability"] == "file.read"
    assert candidates[0]["capability_id"] == "file.write"
    assert candidates[0]["considered"] is True
    assert candidates[0]["selected"] is False
    assert candidates[0]["rejection_reason"]
    assert candidates[1]["capability_id"] == "file.read"
    assert candidates[1]["selected"] is True


def test_selection_trace_proves_file_read_was_shadowed_by_policy(monkeypatch):
    monkeypatch.setitem(DECLARED_FALLBACKS, "file.write", ["file.read"])
    resolver = resolver_with_rows(
        [
            access_row("file.write", "local_filesystem", runtime="filesystem:file_create"),
            access_row("file.read", "local_filesystem", runtime="filesystem:file_read"),
        ]
    )

    result = resolver.resolve("Create an artifact", required_capabilities=["file.write"])
    trace = result["available_paths"][0]["selection_trace"]
    file_read = trace["candidate_capabilities"][1]

    assert trace["selected_capability"] == "file.write"
    assert file_read["capability_id"] == "file.read"
    assert file_read["considered"] is False
    assert "Shadowed by earlier executable candidate file.write" in file_read["rejection_reason"]
