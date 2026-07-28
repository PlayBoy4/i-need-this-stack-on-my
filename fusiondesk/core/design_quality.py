"""Deterministic FusionDesk design-quality review contract."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DESIGN_PATH = ROOT / "DESIGN.md"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class DesignRubricResult:
    category: str
    state: str
    message: str
    evidence_references: Sequence[str]
    deterministic: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "state": self.state,
            "message": self.message,
            "evidence_references": list(self.evidence_references),
            "deterministic": self.deterministic,
        }


class DesignQualityReview:
    CATEGORIES = (
        "user_work_central",
        "fusion_peripheral",
        "one_command_path",
        "diagnostics_hidden_by_default",
        "real_events_only",
        "no_fake_activity",
        "hierarchy",
        "typography",
        "spacing",
        "responsive_behavior",
        "accessibility",
        "motion_restraint",
        "status_clarity",
        "evidence_visibility",
        "office_context_clarity",
        "flint_context_clarity",
        "token_enforcement",
        "touch_targets",
        "approval_clarity",
        "visual_baseline_integrity",
        "evidence_references",
    )
    NON_OVERRIDABLE = {
        "token_validation",
        "component_validation",
        "accessibility",
        "visual_regression",
        "synthetic_events",
    }

    def __init__(self, *, design_path: Path | str = DEFAULT_DESIGN_PATH):
        self.design_path = Path(design_path)

    def review(
        self,
        *,
        token_validation: Mapping[str, Any],
        component_validation: Mapping[str, Any],
        accessibility_results: Sequence[Mapping[str, Any]],
        visual_results: Sequence[Mapping[str, Any]],
        executive_view: Mapping[str, Any] | None = None,
        judge_advisory: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        events = [self._event(ExecutiveEvent.DESIGN_REVIEW_STARTED, "Deterministic design review started.")]
        design_text = self.design_path.read_text(encoding="utf-8")
        results: list[DesignRubricResult] = []
        component_failures = component_validation.get("failures") or []
        accessibility_failed = any(item.get("state") == "FAILED" for item in accessibility_results)
        visual_failures = [
            item for item in visual_results
            if (item.get("diff_result") or {}).get("state") not in {"MATCH"}
            or item.get("layout_issues")
        ]
        raw_token_warnings = [
            item for item in token_validation.get("issues") or []
            if item.get("code") == "FORBIDDEN_RAW_VALUE"
        ]
        accessibility_checks = [
            check
            for result in accessibility_results
            for check in result.get("checks") or []
        ]
        touch_checks = [item for item in accessibility_checks if item.get("check_id") == "touch_targets"]
        approval_checks = [
            item for item in accessibility_checks
            if item.get("check_id") == "approval_failure_announcement"
        ]
        visual_references_complete = all(
            item.get("baseline_reference")
            and item.get("current_reference")
            and item.get("screenshot_hash")
            for item in visual_results
        )

        facts = {
            "user_work_central": ("user's work remains central" in design_text.casefold() and component_validation.get("command_surface_count") == 1, "Primary command workspace remains defined."),
            "fusion_peripheral": ("Fusion occupies the periphery" in design_text, "DESIGN.md requires a peripheral Presence system."),
            "one_command_path": (component_validation.get("command_surface_count") == 1 and not any(item.get("code") == "PARALLEL_COMMAND_SURFACE" for item in component_failures), "One primary command path is required."),
            "diagnostics_hidden_by_default": (component_validation.get("diagnostics_primary") is False, "Diagnostics must not be primary."),
            "real_events_only": (bool((executive_view or {}).get("timeline") is not None), "Executive View timeline is sourced from persisted events."),
            "no_fake_activity": (not any(item.get("code") == "SYNTHETIC_EVENT" for item in component_failures), "No synthetic event violation was detected."),
            "hierarchy": (not any(item.get("check_id") == "heading_hierarchy" and item.get("state") == "FAILED" for item in accessibility_results), "Heading hierarchy uses accessibility evidence."),
            "typography": (not raw_token_warnings, "Raw visual values remain outside complete token enforcement." if raw_token_warnings else "Typography and visual values are token governed."),
            "spacing": (not raw_token_warnings, "Spacing token enforcement is incomplete." if raw_token_warnings else "Spacing uses validated tokens."),
            "responsive_behavior": (not any(any(check.get("check_id") == "horizontal_overflow" and check.get("state") == "FAILED" for check in item.get("checks") or []) for item in accessibility_results), "Responsive viewport audits report overflow."),
            "accessibility": (not accessibility_failed, "Mandatory accessibility checks must pass."),
            "motion_restraint": (all(any(check.get("check_id") == "reduced_motion" and check.get("state") == "PASSED" for check in item.get("checks") or []) for item in accessibility_results), "Reduced-motion behavior must be proven."),
            "status_clarity": (not any(any(check.get("check_id") == "status_text" and check.get("state") == "FAILED" for check in item.get("checks") or []) for item in accessibility_results), "Status must include text and announcement semantics."),
            "evidence_visibility": (bool((executive_view or {}).get("verification_state") is not None), "Executive View exposes verification and evidence references."),
            "office_context_clarity": (all(name in design_text for name in ("Research Office", "Engineering Office", "Executive Office")), "Office roles are documented in DESIGN.md."),
            "flint_context_clarity": ("Memory / Flint" in design_text, "Flint memory role is documented, but rendered clarity remains subject to baseline review."),
            "token_enforcement": (
                token_validation.get("state") == "PASSED"
                and not raw_token_warnings
                and int(token_validation.get("raw_value_count") or 0) == 0,
                "Required UI styling has no unresolved raw-value warnings.",
            ),
            "touch_targets": (
                bool(touch_checks) and all(item.get("state") == "PASSED" for item in touch_checks),
                "Rendered controls must meet the minimum touch-target contract.",
            ),
            "approval_clarity": (
                bool(approval_checks) and all(item.get("state") == "PASSED" for item in approval_checks),
                "Approval and failure interruptions require bounded assertive announcements and persistent visible state.",
            ),
            "visual_baseline_integrity": (
                bool(visual_results) and not visual_failures,
                "Approved and current visual references must match without layout defects.",
            ),
            "evidence_references": (
                visual_references_complete,
                "Every visual result must preserve approved/current references and a screenshot hash.",
            ),
        }
        for category in self.CATEGORIES:
            passed, message = facts[category]
            results.append(
                DesignRubricResult(
                    category,
                    "PASSED" if passed else "FAILED",
                    message,
                    self._references(category, token_validation, component_validation, accessibility_results, visual_results),
                )
            )

        deterministic_failures = {
            "token_validation": token_validation.get("state") == "FAILED",
            "component_validation": component_validation.get("state") == "FAILED",
            "accessibility": accessibility_failed,
            "visual_regression": bool(visual_failures),
            "synthetic_events": any(item.get("code") == "SYNTHETIC_EVENT" for item in component_failures),
        }
        failed_gates = sorted(name for name, failed in deterministic_failures.items() if failed)
        state = "FAILED" if failed_gates or any(item.state == "FAILED" for item in results) else "PASSED"
        judge = dict(judge_advisory or {})
        if judge and state == "FAILED":
            judge["override_applied"] = False
            judge["override_reason"] = "Deterministic design failures cannot be overridden by Judge."
        events.append(
            self._event(
                ExecutiveEvent.DESIGN_REVIEW_COMPLETED if state == "PASSED" else ExecutiveEvent.DESIGN_REVIEW_FAILED,
                f"Design review completed with {state}.",
                state=state,
                failed_gates=failed_gates,
            )
        )
        return {
            "state": state,
            "rubric": [item.to_dict() for item in results],
            "deterministic_failures": deterministic_failures,
            "failed_gates": failed_gates,
            "judge_advisory": judge,
            "reviewed_at": utc_now(),
            "events": events,
        }

    @staticmethod
    def _references(
        category: str,
        token_validation: Mapping[str, Any],
        component_validation: Mapping[str, Any],
        accessibility_results: Sequence[Mapping[str, Any]],
        visual_results: Sequence[Mapping[str, Any]],
    ) -> list[str]:
        references = [f"DESIGN.md:{category}"]
        if category in {"typography", "spacing", "token_enforcement"}:
            references.append(f"design_tokens:{token_validation.get('state')}")
        if category in {"one_command_path", "diagnostics_hidden_by_default", "office_context_clarity"}:
            references.append(f"component_contracts:{component_validation.get('state')}")
        if category in {"hierarchy", "responsive_behavior", "accessibility", "motion_restraint", "status_clarity", "touch_targets", "approval_clarity"}:
            references.extend(f"accessibility:{item.get('state')}" for item in accessibility_results)
        if category in {"user_work_central", "fusion_peripheral", "responsive_behavior", "visual_baseline_integrity", "evidence_references"}:
            references.extend(f"visual:{item.get('name')}:{(item.get('diff_result') or {}).get('state')}" for item in visual_results)
        return references

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **metadata}


__all__ = ["DesignQualityReview", "DesignRubricResult"]
