"""
Executive Presence projection.

This module converts the detailed runtime PresenceState into the
canonical executive-facing presence vocabulary.

It never invents state.

It is a pure projection of runtime.
"""

from __future__ import annotations

from fusiondesk.core.presence_engine import PresenceState


EXECUTIVE_PRESENCE_MAP = {
    # idle
    "idle": "IDLE",

    # understanding
    "understanding": "UNDERSTANDING",
    "researching": "UNDERSTANDING",
    "context_ready": "UNDERSTANDING",
    "memory_active": "UNDERSTANDING",

    # planning
    "thinking": "PLANNING",
    "planning": "PLANNING",
    "model_selected": "PLANNING",

    # delegation
    "assigned": "DELEGATING",

    # execution
    "mission_active": "EXECUTING",
    "executing": "EXECUTING",
    "runtime_active": "EXECUTING",

    # verification
    "judging": "VERIFYING",
    "judged": "VERIFYING",
    "verifying": "VERIFYING",
    "verified": "VERIFYING",

    # speaking
    "responding": "SPEAKING",

    # waiting
    "waiting_for_review": "WAITING",
    "waiting_for_approval": "WAITING",
    "degraded": "WAITING",

    # completion
    "complete": "COMPLETE",

    # failure
    "failed": "ERROR",
}


def executive_state(state: PresenceState) -> str:
    """
    Return the canonical executive presence state.

    This is a pure runtime projection.
    It never fabricates activity.
    """
    return EXECUTIVE_PRESENCE_MAP.get(state.state, "EXECUTING")


def executive_snapshot(state: PresenceState) -> dict:
    """
    Executive-facing presence snapshot.

    Keeps the runtime state available while exposing the simplified
    executive vocabulary.
    """
    return {
        "executive_state": executive_state(state),
        "runtime_state": state.state,
        "severity": state.severity,
        "mission_state": state.mission_state,
        "voice_state": state.voice_state,
        "runtime": state.runtime_state,
        "updated_at": state.updated_at,
    }
