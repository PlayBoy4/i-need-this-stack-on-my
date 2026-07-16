from fusiondesk.core import PresenceEngine, PresenceEvent, PresenceState


def test_presence_engine_initial_state_is_renderer_neutral():
    engine = PresenceEngine()

    assert isinstance(engine.state, PresenceState)
    assert engine.state.state == "idle"
    assert engine.state.health_state == "unknown"
    assert engine.events == []


def test_transition_emits_presence_event_and_updates_state():
    engine = PresenceEngine()

    event = engine.transition(event_type="presence.test", source="mission", state="planning", message="Planning.")

    assert isinstance(event, PresenceEvent)
    assert event.previous_state == "idle"
    assert event.state == "planning"
    assert engine.state.state == "planning"
    assert engine.state.mission_state == "planning"
    assert engine.state.last_event_type == "presence.test"
    assert engine.snapshot()["events"][0]["event_type"] == "presence.test"


def test_mission_event_mapping_updates_mission_state():
    engine = PresenceEngine()

    engine.ingest_mission_event({"stage": "mission.created", "message": "Created."}, mission_id="mission-1")
    engine.ingest_mission_event({"stage": "judge.started", "message": "Judge started.", "step_id": "step-2"}, mission_id="mission-1")
    event = engine.ingest_mission_event({"stage": "mission.completed", "message": "Done."}, mission_id="mission-1")

    assert event.event_type == "mission.completed"
    assert event.state == "complete"
    assert engine.state.state == "complete"
    assert engine.state.mission_state == "complete"
    assert engine.state.mission_id == "mission-1"
    assert engine.state.active_step_id == "step-2"


def test_ingest_mission_maps_progress_events_in_order():
    engine = PresenceEngine()
    mission = {
        "id": "mission-2",
        "progress_events": [
            {"stage": "mission.created", "message": "Created."},
            {"stage": "workflow.generated", "message": "Workflow."},
            {"stage": "runtime.called", "message": "Runtime.", "step_id": "step-1", "runtime": "filesystem"},
            {"stage": "mission.completed", "message": "Complete."},
        ],
    }

    events = engine.ingest_mission(mission)

    assert [event.event_type for event in events] == ["mission.created", "workflow.generated", "runtime.called", "mission.completed"]
    assert events[2].step_id == "step-1"
    assert events[2].runtime == "filesystem"
    assert engine.state.state == "complete"


def test_health_state_mapping():
    engine = PresenceEngine()

    event = engine.ingest_health_state(
        {
            "ok": False,
            "message": "Model runtime unavailable.",
            "router_status": "Ready",
            "execution_engine_status": "Not Connected",
            "memory_health": {"session_store": "Connected"},
        }
    )

    assert event.event_type == "health.updated"
    assert event.source == "health"
    assert event.state == "degraded"
    assert event.severity == "warning"
    assert event.metadata["execution_engine_status"] == "Not Connected"
    assert engine.state.health_state == "degraded"


def test_voice_state_mapping():
    engine = PresenceEngine()

    listening = engine.ingest_voice_state("listening", message="Listening.")
    speaking = engine.ingest_voice_state("speaking", message="Speaking.")
    error = engine.ingest_voice_state("error", message="Mic blocked.", metadata={"browser_error": "not-allowed"})

    assert listening.state == "voice_listening"
    assert speaking.state == "voice_speaking"
    assert error.state == "voice_error"
    assert error.severity == "error"
    assert error.metadata["browser_error"] == "not-allowed"
    assert engine.state.voice_state == "voice_error"


def test_runtime_state_mapping():
    engine = PresenceEngine()

    running = engine.ingest_runtime_step(
        {
            "step_id": "step-1",
            "step_type": "file_create",
            "runtime": "filesystem",
            "status": "running",
            "proof": {"path": "demo.md"},
        },
        mission_id="mission-3",
    )
    failed = engine.ingest_runtime_step(
        {
            "step_id": "step-2",
            "step_type": "browser_open",
            "runtime": "browser",
            "status": "failed",
            "error": "no browser adapter",
        },
        mission_id="mission-3",
    )

    assert running.event_type == "runtime.running"
    assert running.state == "runtime_active"
    assert failed.event_type == "runtime.failed"
    assert failed.state == "runtime_failed"
    assert failed.severity == "error"
    assert engine.state.runtime_state == "runtime_failed"
    assert engine.state.active_runtime == "browser"


def test_waiting_for_approval_runtime_state():
    engine = PresenceEngine()

    event = engine.ingest_runtime_step(
        {
            "step_id": "step-approval",
            "step_type": "shell_command",
            "runtime": "safe_shell",
            "status": "waiting_for_approval",
            "approval_required": True,
        }
    )

    assert event.state == "waiting_for_approval"
    assert event.severity == "warning"
    assert event.metadata["approval_required"] is True


def test_failed_mission_event_sets_error_severity():
    engine = PresenceEngine()

    event = engine.ingest_mission_event({"stage": "mission.failed", "message": "Runtime failed."}, mission_id="mission-4")

    assert event.state == "failed"
    assert event.severity == "error"
    assert engine.state.state == "failed"
    assert engine.state.mission_state == "failed"


def test_design_events_are_real_presence_inputs():
    engine = PresenceEngine()

    started = engine.ingest_mission_event(
        {"stage": "design.baseline.capture.started", "message": "Capture started."},
        mission_id="design-baseline",
    )
    failed = engine.ingest_mission_event(
        {
            "stage": "design.review.failed",
            "message": "Deterministic accessibility failure.",
            "failed_gates": ["accessibility"],
        },
        mission_id="design-baseline",
    )

    assert started.state == "executing"
    assert failed.state == "failed"
    assert failed.severity == "error"
    assert failed.metadata["failed_gates"] == ["accessibility"]
