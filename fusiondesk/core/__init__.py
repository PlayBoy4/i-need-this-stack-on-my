"""Core registry and connector interfaces for FusionDesk AI."""

from .bugready import BugReadyAgent
from .browser_runtime import (
    BrowserAction,
    BrowserActionResult,
    BrowserActionState,
    BrowserActionType,
    BrowserObservation,
    BrowserRuntime,
    BrowserSession,
)
from .capability_resolver import CapabilityResolver
from .component_contracts import COMPONENT_CONTRACTS, ComponentContract, validate_component_contracts
from .coding_runtime import (
    CodeChangeRequest,
    CodingRuntime,
    CodingWorkspace,
    PatchApplicationResult,
    ProposedPatch,
    RollbackResult,
    TestRunRequest,
    TestRunResult,
)
from .connectors import Connector, ConnectorRequest, ConnectorResponse
from .executive_command import (
    CommandIntent,
    CommandSource,
    ExecutiveCommand,
    ExecutiveResponse,
    ResponseStyle,
    RiskLevel,
)
from .executive_command_center import ExecutiveCommandCenter
from .executive_protocol import ExecutiveEvent, ExecutiveEventMetadata, ExecutiveProtocol
from .executive_planner import (
    CapabilityOfficeProjection,
    EngineeringOfficeProjection,
    ExecutiveOfficeProjection,
    ExecutivePlan,
    ExecutivePlanner,
    ExecutiveRecommendation,
    PlannerDecision,
    PlannerFailure,
    ResearchOfficeProjection,
)
from .executive_router import ExecutiveRouteDecision, ExecutiveRouter
from .executive_view import (
    CapabilityOfficeState,
    EngineeringOfficeState,
    ExecutiveState,
    ExecutiveView,
    ResearchOfficeState,
    VoiceCommandContract,
)
from .executive_event_stream import ExecutiveEventStream, SSEFrame
from .execution_plan import ExecutionPlan, ExecutionPlanValidation, ExecutionStage
from .execution_planner import ExecutionPlanner
from .accessibility_verifier import AccessibilityCheck, AccessibilityVerifier
from .design_quality import DesignQualityReview, DesignRubricResult
from .design_tokens import DesignTokenValidation, DesignTokenValidator, DesignValidationIssue
from .execution import ExecutionEngine
from .flint_retrieval import FlintRetrieval
from .internet_intelligence import (
    FindingClassification,
    FreshnessState,
    InternetIntelligence,
    OpenRouterWebSearchProvider,
    ProviderState,
    ResearchFinding,
    ResearchQuery,
    ResearchResult,
    ResearchSource,
    SearchCandidate,
    SearchProvider,
    SearchProviderError,
)
from .mission_runtime import MissionRuntime
from .mission_lifecycle import MissionLifecycle, MissionState
from .presence_engine import PresenceEngine, PresenceEvent, PresenceState
from .repair_policy import repair_level_for_action
from .registry import ConnectorCatalog, ModelCatalog, SkillRegistry
from .reality_context import RealityContextCollector, is_reality_context_command
from .runtime_dispatcher import RuntimeDispatcher
from .seats import SeatAssignmentEngine
from .verification_contract import (
    FailureReason,
    VerificationContract,
    VerificationEvidence,
    VerificationRequest,
    VerificationResult,
    VerificationState,
)
from .visual_baseline import BaselineApprovalRequired, VisualBaselineManager, VisualBaselineRecord

__all__ = [
    "BugReadyAgent",
    "BrowserAction",
    "BrowserActionResult",
    "BrowserActionState",
    "BrowserActionType",
    "BrowserObservation",
    "BrowserRuntime",
    "BrowserSession",
    "CapabilityResolver",
    "COMPONENT_CONTRACTS",
    "ComponentContract",
    "validate_component_contracts",
    "AccessibilityCheck",
    "AccessibilityVerifier",
    "CodeChangeRequest",
    "CodingRuntime",
    "CodingWorkspace",
    "Connector",
    "ConnectorCatalog",
    "ConnectorRequest",
    "ConnectorResponse",
    "CommandIntent",
    "CommandSource",
    "CapabilityOfficeState",
    "EngineeringOfficeState",
    "ExecutiveCommandCenter",
    "ExecutiveEvent",
    "ExecutiveEventMetadata",
    "ExecutiveProtocol",
    "ExecutiveCommand",
    "ExecutiveResponse",
    "ExecutiveRouteDecision",
    "ExecutiveRouter",
    "ExecutivePlan",
    "ExecutivePlanner",
    "ExecutiveRecommendation",
    "PlannerDecision",
    "PlannerFailure",
    "ResearchOfficeProjection",
    "CapabilityOfficeProjection",
    "EngineeringOfficeProjection",
    "ExecutiveOfficeProjection",
    "ExecutiveState",
    "ExecutiveView",
    "ExecutiveEventStream",
    "SSEFrame",
    "DesignQualityReview",
    "DesignRubricResult",
    "DesignTokenValidation",
    "DesignTokenValidator",
    "DesignValidationIssue",
    "ExecutionEngine",
    "ExecutionPlan",
    "ExecutionPlanner",
    "ExecutionPlanValidation",
    "ExecutionStage",
    "FailureReason",
    "FlintRetrieval",
    "FindingClassification",
    "FreshnessState",
    "InternetIntelligence",
    "OpenRouterWebSearchProvider",
    "PatchApplicationResult",
    "ProviderState",
    "ProposedPatch",
    "MissionRuntime",
    "MissionLifecycle",
    "MissionState",
    "ModelCatalog",
    "PresenceEngine",
    "PresenceEvent",
    "PresenceState",
    "RealityContextCollector",
    "ResearchOfficeState",
    "ResearchFinding",
    "ResearchQuery",
    "ResearchResult",
    "ResearchSource",
    "SearchCandidate",
    "SearchProvider",
    "SearchProviderError",
    "RuntimeDispatcher",
    "ResponseStyle",
    "RiskLevel",
    "RollbackResult",
    "SeatAssignmentEngine",
    "SkillRegistry",
    "TestRunRequest",
    "TestRunResult",
    "VerificationContract",
    "VerificationEvidence",
    "VerificationRequest",
    "VerificationResult",
    "VerificationState",
    "BaselineApprovalRequired",
    "VisualBaselineManager",
    "VisualBaselineRecord",
    "VoiceCommandContract",
    "is_reality_context_command",
    "repair_level_for_action",
]
