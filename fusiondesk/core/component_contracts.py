"""Native component contracts for the existing FusionDesk vanilla frontend."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX_PATH = ROOT / "dashboard" / "static" / "index.html"
DEFAULT_SCRIPT_PATH = ROOT / "dashboard" / "static" / "app.js"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ComponentContract:
    component_id: str
    purpose: str
    selector: str
    required_data: Sequence[str]
    permitted_states: Sequence[str]
    accessibility_role: str
    keyboard_behavior: str
    token_usage: Sequence[str]
    responsive_behavior: str
    evidence_requirements: Sequence[str]
    forbidden_fake_states: Sequence[str]
    primary: bool = False
    diagnostics: bool = False

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in (
            "required_data",
            "permitted_states",
            "token_usage",
            "evidence_requirements",
            "forbidden_fake_states",
        ):
            payload[key] = list(payload[key])
        return payload


COMPONENT_CONTRACTS = (
    ComponentContract(
        "command_surface",
        "Single Executive command entry.",
        "#executiveForm",
        ("command",),
        ("idle", "submitting", "failed"),
        "form",
        "Textarea and submit button are keyboard reachable; Enter behavior remains explicit.",
        ("colors", "spacing", "focus", "touch"),
        "Single column on mobile.",
        (ExecutiveEvent.COMMAND_RECEIVED,),
        ("fake_listening", "fake_executing"),
        primary=True,
    ),
    ComponentContract("mission_header", "Current mission truth.", ".executive-status-header", ("mission_state", "verification_state"), ("idle", "active", "waiting", "failed", "completed"), "region", "Readable in document order.", ("text", "semantic_states"), "Status cells wrap and stack.", ("mission record",), ("unverified_complete",)),
    ComponentContract("mission_timeline", "Persisted mission events.", "#missionStream", ("timeline",), ("empty", "recorded"), "feed", "Rows remain readable without pointer interaction.", ("spacing", "surfaces"), "Rows become one column.", ("persisted event ID",), ("synthetic_progress",)),
    ComponentContract("office_switcher", "Switch office context without changing execution path.", ".sidebar nav", ("office_id",), ("selected", "unselected"), "navigation", "Buttons support Tab and activation.", ("focus", "touch"), "Grid wraps on narrow widths.", ("user action",), ("parallel_command_path",)),
    ComponentContract("office_workspace", "Display office-specific evidence.", ".executive-office", ("office_data",), ("empty", "populated", "blocked"), "region", "Content follows heading order.", ("surfaces", "spacing"), "One column on mobile.", ("Executive View projection",), ("invented_office_activity",)),
    ComponentContract("recommendation", "Verified executive recommendation.", "#recommendationPanel", ("recommendation", "verification"), ("empty", "verified", "blocked"), "region", "Evidence links are keyboard reachable.", ("semantic_states", "text"), "Wrap long evidence.", ("verification state",), ("unverified_recommendation",)),
    ComponentContract("approval_prompt", "Human approval checkpoint.", "[data-component='approval-prompt']", ("mission_id", "risk", "action"), ("waiting", "approved", "rejected"), "alertdialog", "Focus enters prompt and actions are keyboard operable.", ("semantic_states", "focus", "touch"), "Actions stack on mobile.", ("approval event",), ("automatic_approval",)),
    ComponentContract("blocker_message", "Truthful execution blocker.", "[data-component='blocker-message']", ("failure_code", "message"), ("blocked", "failed"), "alert", "Announced without focus theft.", ("semantic_states", "text"), "Wrap long failure text.", ("failure event",), ("decorative_warning",)),
    ComponentContract("evidence_reference", "Reference persisted proof.", "[data-component='evidence-reference']", ("reference", "type"), ("available", "missing"), "note", "Links or paths are selectable and keyboard reachable.", ("text", "surfaces"), "Break long paths.", ("artifact path or evidence ID",), ("fabricated_reference",)),
    ComponentContract("status_indicator", "Text plus semantic status treatment.", "[data-component='status-indicator']", ("state", "label"), ("idle", "active", "verified", "waiting", "failure", "disconnected"), "status", "Status text is announced.", ("semantic_states",), "Never relies on color.", ("real state event",), ("color_only",)),
    ComponentContract("presence_surface", "Peripheral event-driven Fusion state.", ".presence-panel", ("presence_state", "events"), ("ready", "receiving", "understanding", "working", "waiting", "responding", "failed", "disconnected"), "complementary", "State text precedes an optional keyboard-readable evidence history.", ("motion", "reduced_motion", "semantic_states"), "Becomes concise mission context after the work surface on mobile.", ("Presence event or canonical command readiness event",), ("timer_only_activity", "fake_recording")),
    ComponentContract("flint_memory_item", "Saved or recalled memory evidence.", ".memory-item", ("record_id", "trust", "reference"), ("trusted", "untrusted", "conflict"), "article", "Record references are keyboard reachable.", ("surfaces", "text"), "Wrap paths and scores.", ("Flint record",), ("unverified_trusted_memory",)),
    ComponentContract("diagnostics_capability_row", "Low-level capability truth.", ".capability-card", ("capability_key", "state"), ("live", "stale", "degraded", "missing", "placeholder"), "article", "Details remain available by keyboard.", ("semantic_states", "surfaces"), "Rows stack on mobile.", ("capability access record",), ("generic_unknown_when_specific",), diagnostics=True),
)


class _ContractHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: list[str] = []
        self.classes: list[str] = []
        self.forms: list[str] = []
        self.nav_count = 0
        self.sections: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(str(values["id"]))
        if values.get("class"):
            self.classes.extend(str(values["class"]).split())
        if tag == "form":
            self.forms.append(str(values.get("id") or ""))
        if tag == "nav":
            self.nav_count += 1
        if tag == "section":
            self.sections.append(str(values.get("id") or ""))


def validate_component_contracts(
    *,
    html_path: Path | str = DEFAULT_INDEX_PATH,
    script_path: Path | str = DEFAULT_SCRIPT_PATH,
    contracts: Sequence[ComponentContract] = COMPONENT_CONTRACTS,
) -> dict[str, Any]:
    parser = _ContractHTMLParser()
    parser.feed(Path(html_path).read_text(encoding="utf-8"))
    script = Path(script_path).read_text(encoding="utf-8")
    failures: list[dict[str, Any]] = []
    required_ids = {
        contract.selector[1:]
        for contract in contracts
        if contract.selector.startswith("#") and "[data-component" not in contract.selector
    }
    for component_id in sorted(required_ids - set(parser.ids)):
        failures.append({"code": "REQUIRED_COMPONENT_MISSING", "component": component_id})
    if parser.forms.count("executiveForm") != 1:
        failures.append({"code": "COMMAND_SURFACE_COUNT_INVALID", "count": parser.forms.count("executiveForm")})
    competing = [form for form in parser.forms if form in {"chatForm", "missionForm"}]
    if competing:
        failures.append({"code": "PARALLEL_COMMAND_SURFACE", "forms": competing})
    if not all(contract.accessibility_role and contract.keyboard_behavior for contract in contracts):
        failures.append({"code": "COMPONENT_ACCESSIBILITY_CONTRACT_MISSING"})
    if any(contract.primary and contract.diagnostics for contract in contracts):
        failures.append({"code": "DIAGNOSTICS_MARKED_PRIMARY"})
    legacy_references = [
        marker for marker in (
            "chatForm",
            '$("prompt")',
            'fetch("/api/chat"',
            'fetch("/api/chat/stream"',
            "missionForm",
            "missionGoal",
        )
        if marker in script
    ]
    if legacy_references:
        failures.append({"code": "LEGACY_COMMAND_LISTENER_PRESENT", "references": legacy_references})
    executive_endpoint_count = script.count('api("/api/executive/commands"')
    if executive_endpoint_count != 1:
        failures.append({"code": "EXECUTIVE_COMMAND_ENDPOINT_COUNT_INVALID", "count": executive_endpoint_count})
    result = {
        "state": "PASSED" if not failures else "FAILED",
        "contracts": [contract.to_dict() for contract in contracts],
        "failures": failures,
        "command_surface_count": parser.forms.count("executiveForm"),
        "diagnostics_primary": any(contract.primary and contract.diagnostics for contract in contracts),
        "canonical_command_endpoint": "/api/executive/commands",
        "canonical_command_endpoint_count": executive_endpoint_count,
        "legacy_command_references": legacy_references,
        "validated_at": utc_now(),
        "events": [
            {
                "at": utc_now(),
                "stage": ExecutiveEvent.DESIGN_COMPONENT_VALIDATION_COMPLETED.value,
                "type": ExecutiveEvent.DESIGN_COMPONENT_VALIDATION_COMPLETED.value,
                "message": "Component-contract validation completed.",
                "state": "PASSED" if not failures else "FAILED",
            }
        ],
    }
    return result


__all__ = ["COMPONENT_CONTRACTS", "ComponentContract", "validate_component_contracts"]
