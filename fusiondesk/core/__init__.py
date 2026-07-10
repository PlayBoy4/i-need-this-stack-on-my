"""Core registry and connector interfaces for FusionDesk AI."""

from .bugready import BugReadyAgent
from .connectors import Connector, ConnectorRequest, ConnectorResponse
from .executive_command_center import ExecutiveCommandCenter
from .execution import ExecutionEngine
from .mission_runtime import MissionRuntime
from .repair_policy import repair_level_for_action
from .registry import ConnectorCatalog, ModelCatalog, SkillRegistry
from .seats import SeatAssignmentEngine

__all__ = [
    "BugReadyAgent",
    "Connector",
    "ConnectorCatalog",
    "ConnectorRequest",
    "ConnectorResponse",
    "ExecutiveCommandCenter",
    "ExecutionEngine",
    "MissionRuntime",
    "ModelCatalog",
    "SeatAssignmentEngine",
    "SkillRegistry",
    "repair_level_for_action",
]
