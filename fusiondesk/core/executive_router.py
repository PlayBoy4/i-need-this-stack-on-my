"""Decision-only router for FusionDesk executive command contracts."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import re
import uuid
from dataclasses import dataclass
from typing import Any, Sequence

from .executive_command import (
    CommandIntent,
    CommandSource,
    ExecutiveCommand,
    ResponseStyle,
    RiskLevel,
    utc_now,
)
from .mission_requirements import MissionRequirements


INTENT_CAPABILITIES = {
    "research": ("research.search", "research.extract", "research.synthesize", "judge.verify", "memory.retrieve", "memory.save"),
    "build": (
        "repository.analyze",
        "model.generate",
        "coding.workspace.create",
        "coding.patch.propose",
        "coding.patch.apply",
        "test.run",
        "judge.verify",
        "memory.retrieve",
        "memory.save",
    ),
    "inspect": (
        "repository.inspect",
        "repository.analyze",
        "model.generate",
        "judge.verify",
        "memory.retrieve",
        "memory.save",
    ),
    "analyze": ("file.read", "model.generate", "judge.verify", "memory.retrieve", "memory.save"),
    "execute": ("process.run", "judge.verify", "memory.save"),
    "create_ticket": ("repository.inspect", "model.generate", "judge.verify", "memory.retrieve", "memory.save"),
    "recommend": ("repository.inspect", "model.generate", "judge.verify", "memory.retrieve", "memory.save"),
    "monitor": ("local_api.get", "memory.retrieve", "memory.save"),
    "document": ("file.read", "model.generate", "file.write", "judge.verify", "memory.retrieve", "memory.save"),
    "automation": ("judge.verify", "memory.retrieve", "memory.save"),
}


@dataclass(frozen=True)
class ExecutiveRouteDecision:
    primary_route: str
    research_needed: bool
    capability_acquisition_needed: bool
    engineering_ticket_needed: bool
    direct_execution_possible: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_route": self.primary_route,
            "research_needed": self.research_needed,
            "capability_acquisition_needed": self.capability_acquisition_needed,
            "engineering_ticket_needed": self.engineering_ticket_needed,
            "direct_execution_possible": self.direct_execution_possible,
            "reason": self.reason,
        }


class ExecutiveRouter:
    """Interpret and route intentions without invoking any execution runtime."""

    def interpret(
        self,
        raw_input: str,
        *,
        source: str | CommandSource = CommandSource.TEXT,
        response_style: str | ResponseStyle = ResponseStyle.DETAILED,
    ) -> ExecutiveCommand:
        command_text = str(raw_input or "").strip()
        self._validate(command_text)
        source_value = self._enum_value(CommandSource, source, "source")
        response_value = self._enum_value(ResponseStyle, response_style, "response style")
        intent_type, confidence = self._intent_type(command_text)
        approval_required, risk_level = self._risk(command_text)
        command_id = f"exec-{uuid.uuid4().hex[:12]}"
        timestamp = utc_now()
        constraints = self._constraints(command_text)
        intent = CommandIntent(
            intent_type=intent_type,
            user_goal=command_text,
            required_capabilities=INTENT_CAPABILITIES[intent_type],
            constraints=constraints,
            success_criteria=self._success_criteria(intent_type),
        )
        mission_requirements = MissionRequirements.from_intent(
            raw_input=command_text,
            intent_type=intent_type,
            requested_outcome=self._requested_outcome(command_text),
            required_capabilities=intent.required_capabilities,
            success_criteria=intent.success_criteria,
        )
        events = (
            self._event(ExecutiveEvent.COMMAND_RECEIVED, "Executive command received.", command_id, source=source_value.value),
            self._event(
                ExecutiveEvent.COMMAND_INTERPRETED,
                f"Command interpreted as {intent_type} intent.",
                command_id,
                intent=intent_type,
                confidence=confidence,
            ),
        )
        return ExecutiveCommand(
            command_id=command_id,
            raw_input=command_text,
            source=source_value,
            timestamp=timestamp,
            intent=intent,
            confidence=confidence,
            requested_outcome=self._requested_outcome(command_text),
            approval_required=approval_required,
            risk_level=risk_level,
            expected_response_type=response_value,
            mission_requirements=mission_requirements.to_dict(),
            events=events,
        )

    def decide(self, command: ExecutiveCommand) -> ExecutiveRouteDecision:
        text = command.raw_input.casefold()
        intent_type = command.intent.intent_type
        research_needed = intent_type == "research" or self._contains(text, ("investigate", "current", "public source", "web"))
        capability_acquisition = self._contains(text, ("capability", "capabilities", "adapter", "connector", "integration", "acquire"))
        engineering_ticket = intent_type == "create_ticket" or self._contains(
            text, ("engineering ticket", "next capability to build", "recommend the next capability", "fix this bug")
        )
        direct_execution = not (research_needed or capability_acquisition or engineering_ticket) and not command.approval_required
        if engineering_ticket:
            primary_route = "engineering_ticket"
        elif capability_acquisition:
            primary_route = "capability_acquisition"
        elif research_needed:
            primary_route = "research"
        else:
            primary_route = "direct_execution"
        return ExecutiveRouteDecision(
            primary_route=primary_route,
            research_needed=research_needed,
            capability_acquisition_needed=capability_acquisition,
            engineering_ticket_needed=engineering_ticket,
            direct_execution_possible=direct_execution,
            reason=f"{intent_type} intent requires the {primary_route.replace('_', ' ')} mission route.",
        )

    def route(
        self,
        raw_input: str,
        *,
        source: str | CommandSource = CommandSource.TEXT,
        response_style: str | ResponseStyle = ResponseStyle.DETAILED,
    ) -> tuple[ExecutiveCommand, ExecutiveRouteDecision]:
        command = self.interpret(raw_input, source=source, response_style=response_style)
        return command, self.decide(command)

    @staticmethod
    def routed_event(command: ExecutiveCommand, decision: ExecutiveRouteDecision) -> dict[str, Any]:
        return ExecutiveRouter._event(
            ExecutiveEvent.COMMAND_ROUTED,
            f"Command routed to {decision.primary_route.replace('_', ' ')} through Mission Runtime.",
            command.command_id,
            route=decision.primary_route,
        )

    @staticmethod
    def _validate(command_text: str) -> None:
        if not command_text:
            raise ValueError("command is required")
        normalized = re.sub(r"[^a-z0-9]+", " ", command_text.casefold()).strip()
        if len(normalized) < 4 or normalized in {"help", "do it", "go", "continue", "something"}:
            raise ValueError("command is missing a specific requested outcome")

    @staticmethod
    def _intent_type(command_text: str) -> tuple[str, float]:
        text = command_text.casefold()
        patterns: Sequence[tuple[str, tuple[str, ...]]] = (
            ("create_ticket", ("create ticket", "open ticket", "engineering ticket")),
            (
                "inspect",
                (
                    "inspect",
                    "review repository",
                    "review registry",
                    "audit repository",
                    "summarize this repository",
                    "summarise this repository",
                    "summarize the repository",
                    "summarise the repository",
                    "analyze this repository",
                    "analyse this repository",
                    "analyze the repository",
                    "analyse the repository",
                ),
            ),
            ("document", ("create a resume", "cover letter", "application tracker", "import document")),
            ("automation", ("automate", "automation workflow", "scheduled workflow", "scheduler")),
            ("research", ("research", "investigate", "find out", "find ", "search", "online sources", "public sources")),
            ("build", ("build", "implement", "code", "develop", "fix", "add feature")),
            ("monitor", ("monitor", "watch", "track", "alert")),
            ("analyze", ("analyze", "analyse", "evaluate", "compare")),
            ("recommend", ("recommend", "advise", "suggest")),
            ("execute", ("execute", "run", "perform")),
        )
        for intent_type, keywords in patterns:
            if intent_type == "build":
                if re.search(r"\b(?:build|implement|code|develop|fix)\b", text) or re.search(
                    r"\badd\s+(?:a\s+)?feature\b", text
                ):
                    return intent_type, 0.95
                continue
            if ExecutiveRouter._contains(text, keywords):
                return intent_type, 0.95
        return "analyze", 0.6

    @staticmethod
    def _risk(command_text: str) -> tuple[bool, RiskLevel]:
        text = command_text.casefold()
        high_risk = (
            "delete", "publish", "deploy", "production", "send message", "trade", "payment",
            "transfer", "credential", "secret", "api key", "sudo", "install",
        )
        medium_risk = ("write file", "modify", "apply patch", "create account", "external action")
        if ExecutiveRouter._contains(text, high_risk):
            return True, RiskLevel.HIGH
        if ExecutiveRouter._contains(text, medium_risk):
            return True, RiskLevel.MEDIUM
        return False, RiskLevel.LOW

    @staticmethod
    def _constraints(command_text: str) -> tuple[str, ...]:
        text = command_text.strip()
        clauses = re.findall(r"(?:without|do not|don't|must|only)\s+[^.;]+", text, flags=re.IGNORECASE)
        return tuple(clause.strip() for clause in clauses) or ("Use only registered, reachable capabilities.",)

    @staticmethod
    def _success_criteria(intent_type: str) -> tuple[str, ...]:
        return (
            f"The {intent_type.replace('_', ' ')} outcome is produced.",
            "Every completion claim has verification evidence.",
            "The verified result and provenance are persisted to Flint.",
        )

    @staticmethod
    def _requested_outcome(command_text: str) -> str:
        return command_text.rstrip(".?!")

    @staticmethod
    def _contains(value: str, needles: Sequence[str]) -> bool:
        return any(needle in value for needle in needles)

    @staticmethod
    def _enum_value(enum_type, value, label):
        if isinstance(value, enum_type):
            return value
        try:
            return enum_type(str(value or "").strip().casefold())
        except ValueError as exc:
            allowed = ", ".join(item.value for item in enum_type)
            raise ValueError(f"unsupported {label}; expected one of: {allowed}") from exc

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, command_id: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {
            "at": utc_now(),
            "stage": stage,
            "type": stage,
            "message": message,
            "command_id": command_id,
            **metadata,
        }
