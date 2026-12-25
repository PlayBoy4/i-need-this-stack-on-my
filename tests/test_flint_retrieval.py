from __future__ import annotations

import json

from fusiondesk.core import FlintRetrieval, MissionRuntime, RuntimeDispatcher


VERIFIED_EVIDENCE = [
    {
        "capability_used": "judge.verify",
        "verification_state": "VERIFIED",
        "source": "test",
    }
]


def store(
    retrieval: FlintRetrieval,
    *,
    record_id: str,
    content: str,
    subject: str,
    predicate: str,
    value: str,
    verification_state: str = "VERIFIED",
    source_kind: str = "runtime",
    evidence=None,
):
    return retrieval.store_record(
        record_id=record_id,
        record_type="decision",
        content=content,
        subject=subject,
        predicate=predicate,
        value=value,
        verification_state=verification_state,
        source_kind=source_kind,
        evidence=VERIFIED_EVIDENCE if evidence is None else evidence,
        source_path=retrieval.memory_root / "sources" / f"{record_id}.json",
        created_at="2026-07-15T00:00:00Z",
    )


def test_relevant_memories_rank_above_unrelated_memories_with_explanations(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    store(
        retrieval,
        record_id="database-decision",
        content="The engineering team selected PostgreSQL for durable mission state.",
        subject="FusionDesk database",
        predicate="selected technology",
        value="PostgreSQL",
    )
    store(
        retrieval,
        record_id="brand-decision",
        content="The campaign uses a monochrome logo and compact typography.",
        subject="Brand identity",
        predicate="selected palette",
        value="monochrome",
    )

    results = retrieval.retrieve("What database technology did FusionDesk select?", limit=2)

    assert [item["record_id"] for item in results] == ["database-decision", "brand-decision"]
    assert results[0]["relevance_score"] > results[1]["relevance_score"]
    assert all(isinstance(item["relevance_score"], float) for item in results)
    assert all(item["relevance_explanation"] for item in results)
    assert "database" in results[0]["matched_terms"]
    assert results[0]["source_path"].endswith("database-decision.json")


def test_unverified_model_text_cannot_become_trusted_semantic_memory(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    stored = store(
        retrieval,
        record_id="model-claim",
        content="A model claimed the production database is Neptune.",
        subject="FusionDesk database",
        predicate="selected technology",
        value="Neptune",
        verification_state="UNVERIFIABLE",
        source_kind="model",
    )

    assert stored["record"]["trusted"] is False
    assert "requires VERIFIED" in stored["record"]["trust_reason"]
    assert retrieval.retrieve("production database Neptune") == []
    untrusted = retrieval.retrieve("production database Neptune", include_untrusted=True)
    assert untrusted[0]["record_id"] == "model-claim"
    assert untrusted[0]["trusted"] is False


def test_verified_state_without_evidence_is_not_trusted(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    stored = store(
        retrieval,
        record_id="unsupported-model-claim",
        content="The model supplied an unsupported semantic claim.",
        subject="Claim",
        predicate="status",
        value="unsupported",
        source_kind="model",
        evidence=[],
    )

    assert stored["record"]["trusted"] is False
    assert "requires preserved verification evidence" in stored["record"]["trust_reason"]


def test_unverified_mission_result_is_indexed_as_untrusted_even_with_model_text(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    result = retrieval.index_mission(
        {
            "id": "failed-model-mission",
            "current_state": "FAILED",
            "final_answer": "A fluent model answer without verified completion.",
            "verified_response": "",
            "verification": {"state": "VERIFIED"},
            "evidence": VERIFIED_EVIDENCE,
            "memory_reference": tmp_path / "flint" / "memory" / "missions" / "failed.json",
            "runtime_steps": [{"step_type": "model_call"}],
        }
    )

    assert result["record"]["source_kind"] == "model"
    assert result["record"]["verification_state"] == "UNVERIFIABLE"
    assert result["record"]["trusted"] is False
    assert retrieval.retrieve("fluent model answer") == []


def test_conflicting_evidence_creates_separate_conflict_and_preserves_original(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    first = store(
        retrieval,
        record_id="runtime-decision-a",
        content="Deploy the API with the local Python runtime.",
        subject="FusionDesk API",
        predicate="deployment runtime",
        value="local Python",
    )
    original_path = retrieval.records_dir / "runtime-decision-a.json"
    original_bytes = original_path.read_bytes()
    original_evidence = json.loads(original_path.read_text())["evidence"]

    second = store(
        retrieval,
        record_id="runtime-decision-b",
        content="Deploy the API as a managed serverless function.",
        subject="FusionDesk API",
        predicate="deployment runtime",
        value="managed serverless",
    )

    assert first["conflicts"] == []
    assert len(second["conflicts"]) == 1
    conflict = second["conflicts"][0]
    assert conflict["record_type"] == "contradiction"
    assert conflict["resolution_state"] == "UNRESOLVED"
    assert conflict["record_ids"] == ["runtime-decision-a", "runtime-decision-b"]
    assert original_path.read_bytes() == original_bytes
    assert json.loads(original_path.read_text())["evidence"] == original_evidence
    recalled = retrieval.retrieve("FusionDesk API deployment runtime", limit=2)
    assert all(item["conflicts"] for item in recalled)


def test_runtime_dispatcher_returns_verified_scored_trusted_retrieval(tmp_path):
    retrieval = FlintRetrieval(tmp_path / "flint" / "memory")
    store(
        retrieval,
        record_id="mission-state-decision",
        content="Mission state uses atomic JSON checkpoints.",
        subject="Mission lifecycle",
        predicate="persistence",
        value="atomic JSON checkpoints",
    )
    dispatcher = RuntimeDispatcher(root=tmp_path, flint_retrieval=retrieval)
    step = {
        "step_id": "memory-search",
        "step_type": "memory_retrieve",
        "capability_id": "memory.retrieve",
        "runtime": "flint",
        "inputs": {"query": "mission state checkpoints", "limit": 3},
    }

    result = dispatcher.dispatch(step, mission={"id": "mission-test"}, seat_plan={})

    assert result["status"] == "completed"
    assert result["verification"]["state"] == "VERIFIED"
    assert result["proof"]["memory_retrieved"] is True
    assert result["proof"]["all_results_scored"] is True
    assert result["proof"]["all_results_trusted"] is True
    assert result["output"]["results"][0]["record_id"] == "mission-state-decision"


class FakeModelRouter:
    def __init__(self):
        self.calls = []

    def route(self, *, task, seat_plan, memory_context=None):
        self.calls.append({"task": task, "memory_context": memory_context})
        model = "anthropic/claude-fable-5" if seat_plan.get("strict_preferred_models") else "openai/gpt-4o-mini"
        return {
            "ok": True,
            "message": f"verified answer from {model}",
            "answer": f"verified answer from {model}",
            "execution": {
                "connector": "openrouter",
                "model": model,
                "attempts": [{"connector": "openrouter", "model": model, "ok": True}],
                "fallback_used": False,
            },
        }


def test_mission_runtime_retrieves_trusted_memory_before_planning_and_indexes_verified_result(tmp_path):
    memory_root = tmp_path / "flint" / "memory"
    retrieval = FlintRetrieval(memory_root)
    store(
        retrieval,
        record_id="prior-database-decision",
        content="FusionDesk selected PostgreSQL for mission history.",
        subject="FusionDesk database",
        predicate="selected technology",
        value="PostgreSQL",
    )
    router = FakeModelRouter()
    dispatcher = RuntimeDispatcher(root=tmp_path, model_router=router, flint_retrieval=retrieval)
    runtime = MissionRuntime(
        memory_dir=memory_root / "missions",
        model_router=router,
        runtime_dispatcher=dispatcher,
        flint_retrieval=retrieval,
    )

    mission = runtime.run_mission_from_executive_command_center(
        "Recommend a database for FusionDesk mission history"
    )

    assert mission["current_state"] == "COMPLETED"
    assert mission["retrieved_memory"]["results"][0]["record_id"] == "prior-database-decision"
    assert "PostgreSQL" in router.calls[0]["memory_context"]["recap"]
    assert mission["semantic_memory"]["trusted"] is True
    indexed = retrieval.retrieve("verified answer database mission history", limit=10)
    assert mission["semantic_memory"]["record_id"] in {item["record_id"] for item in indexed}


def test_repeated_workflow_reaches_model_after_restart(tmp_path):
    goal = "Recommend a database for FusionDesk mission history"
    for run in range(3):
        router = FakeModelRouter()
        runtime = MissionRuntime(
            memory_dir=tmp_path / "memory" / "missions",
            model_router=router,
            runtime_dispatcher=RuntimeDispatcher(root=tmp_path, model_router=router),
        )
        mission = runtime.run_mission_from_executive_command_center(goal)
        assert mission["current_state"] == "COMPLETED"
        memory = mission["retrieved_memory"]
        assert ("workflow_hint" in memory) == (run == 2)
        assert ("Historical workflow" in router.calls[0]["memory_context"]["recap"]) == (run == 2)
    assert memory["workflow_hint"]["capabilities"] == ["model.generate", "judge.verify"]
    assert len(set(memory["workflow_hint"]["record_ids"])) == 2
    assert "workflow_hint" not in runtime.flint_retrieval.context_for(goal + " for another client")


def test_file_workflow_repeats_with_fresh_artifacts(tmp_path):
    goal = "Create a FusionDesk execution proof file"
    router = FakeModelRouter()
    runtime = MissionRuntime(
        memory_dir=tmp_path / "flint" / "memory" / "missions",
        model_router=router,
        runtime_dispatcher=RuntimeDispatcher(root=tmp_path, model_router=router),
    )
    for _ in range(3):
        mission = runtime.run_mission_from_executive_command_center(goal)
        assert mission["current_state"] == "COMPLETED", mission["failures"]
        path = tmp_path / "dashboard/runtime/execution-proofs" / (mission["id"] + ".txt")
        assert path.read_text() == "FusionDesk execution proof."
    assert len(list(path.parent.glob("*.txt"))) == 3
    assert mission["retrieved_memory"]["workflow_hint"]["runs"] == 2


def test_workflow_abstains_on_failed_mixed_or_disagreeing_evidence(tmp_path):
    memory = FlintRetrieval(tmp_path)
    goal = "Review project history"

    def record(identifier, action="file.read", state="COMPLETED", verification="VERIFIED"):
        memory.index_mission({
            "id": identifier, "user_goal": goal, "current_state": state,
            "verified_response": "Done", "verification": {"state": "VERIFIED"},
            "evidence": [
                {"capability_used": action, "verification_state": verification, "args": "private-input"},
                *VERIFIED_EVIDENCE,
            ],
        })

    record("first")
    record("failed", state="FAILED")
    record("mixed", verification="FAILED")
    record("unsafe", action="read and do something else")
    assert "workflow_hint" not in memory.context_for(goal)
    record("second")
    context = memory.context_for(goal.upper(), limit=1)
    assert context["workflow_hint"]["runs"] == 2
    assert "private-input" not in context["recap"]
    record("different", action="browser.inspect")
    assert "workflow_hint" not in memory.context_for(goal)
