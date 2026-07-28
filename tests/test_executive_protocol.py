import ast
from pathlib import Path

import pytest

from fusiondesk.core.executive_event_stream import ExecutiveEventStream
from fusiondesk.core.executive_protocol import (
    PROTOCOL_VERSION,
    ExecutiveEvent,
    ExecutiveProtocol,
)


CORE = Path("fusiondesk/core")
PRODUCERS = {
    "accessibility_verifier.py",
    "browser_runtime.py",
    "capability_proofs.py",
    "capability_resolver.py",
    "coding_runtime.py",
    "component_contracts.py",
    "design_quality.py",
    "design_tokens.py",
    "executive_command_center.py",
    "executive_event_stream.py",
    "executive_planner.py",
    "executive_router.py",
    "flint_retrieval.py",
    "internet_intelligence.py",
    "mission_lifecycle.py",
    "mission_runtime.py",
    "presence_engine.py",
    "repository_analysis.py",
    "verification_contract.py",
    "visual_baseline.py",
}


def _enum_references(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "ExecutiveEvent"
    }


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return ""


def test_protocol_is_versioned_unique_and_complete():
    events = tuple(ExecutiveEvent)
    values = [event.value for event in events]

    assert PROTOCOL_VERSION == "1.1.0"
    assert len(events) == 145
    assert len(values) == len(set(values))
    assert set(ExecutiveProtocol.registry()) == set(events)


def test_every_event_has_immutable_metadata():
    for event in ExecutiveEvent:
        metadata = ExecutiveProtocol.metadata(event)
        assert metadata.event_name == event.value
        assert metadata.component
        assert metadata.description
        assert metadata.category
        with pytest.raises((AttributeError, TypeError)):
            metadata.description = "changed"

    with pytest.raises(TypeError):
        ExecutiveProtocol.registry()[ExecutiveEvent.MISSION_CREATED] = None


def test_every_protocol_event_is_referenced_by_runtime_source():
    references: set[str] = set()
    for path in CORE.glob("*.py"):
        if path.name != "executive_protocol.py":
            references.update(_enum_references(path))

    assert references == {event.name for event in ExecutiveEvent}


def test_event_producers_do_not_emit_hardcoded_protocol_literals():
    violations = []
    for name in sorted(PRODUCERS):
        path = CORE / name
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            call_name = _call_name(node)
            argument_index = {
                "_event": 0,
                "_append_event": 1,
                "_command_event": 1,
                "SSEFrame": 0,
            }.get(call_name)
            if argument_index is None or len(node.args) <= argument_index:
                continue
            argument = node.args[argument_index]
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str) and "." in argument.value:
                violations.append(f"{path}:{argument.lineno}:{argument.value}")

    assert violations == []


def test_sse_serialization_keeps_existing_client_protocol():
    timeline = [
        {
            "event_id": "mission:0:mission.created",
            "source_event": ExecutiveEvent.MISSION_CREATED.value,
        }
    ]
    stream = ExecutiveEventStream(
        lambda: {"executive": {"timeline": timeline, "mission_state": "COMPLETED"}}
    )

    frames = list(stream.frames())

    assert frames[0].event == "executive.event"
    assert b"event: executive.event" in frames[0].encode()
    assert frames[-1].event == "executive.snapshot"
    assert b"event: executive.snapshot" in frames[-1].encode()


def test_dashboard_concrete_event_mappings_are_registered():
    app = Path("dashboard/static/app.js").read_text(encoding="utf-8")
    dashboard_events = {
        "executive.event",
        "executive.snapshot",
        "execution.completed",
        "execution.started",
        "memory.indexed",
        "memory.recalled",
        "memory.saved",
        "mission.compilation.validated",
        "mission.completed",
        "response.ready",
        "runtime.called",
        "seat.assigned",
        "step.completed",
        "step.started",
        "workflow.generated",
    }

    for event_name in dashboard_events:
        assert event_name in app
        assert ExecutiveProtocol.event_name(event_name) == event_name
