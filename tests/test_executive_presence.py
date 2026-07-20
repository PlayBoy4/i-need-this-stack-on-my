from fusiondesk.core.executive_presence import executive_state
from fusiondesk.core.presence_engine import PresenceState


def test_researching_maps_to_understanding():
    state = PresenceState(state="researching")
    assert executive_state(state) == "UNDERSTANDING"


def test_thinking_maps_to_planning():
    state = PresenceState(state="thinking")
    assert executive_state(state) == "PLANNING"


def test_assigned_maps_to_delegating():
    state = PresenceState(state="assigned")
    assert executive_state(state) == "DELEGATING"


def test_executing_maps_to_executing():
    state = PresenceState(state="executing")
    assert executive_state(state) == "EXECUTING"


def test_responding_maps_to_speaking():
    state = PresenceState(state="responding")
    assert executive_state(state) == "SPEAKING"


def test_complete_maps_to_complete():
    state = PresenceState(state="complete")
    assert executive_state(state) == "COMPLETE"


def test_failed_maps_to_error():
    state = PresenceState(state="failed")
    assert executive_state(state) == "ERROR"

