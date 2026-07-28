"""Native accessibility checks using HTML, token, DOM, and AX evidence."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Mapping, Sequence

from .browser_runtime import BrowserAction, BrowserActionType, BrowserRuntime
from .design_tokens import DesignTokenValidator


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HTML_PATH = ROOT / "dashboard" / "static" / "index.html"
DEFAULT_CSS_PATH = ROOT / "dashboard" / "static" / "styles.css"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class AccessibilityCheck:
    check_id: str
    state: str
    message: str
    evidence: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "state": self.state,
            "message": self.message,
            "evidence": dict(self.evidence),
        }


class _AccessibilityParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.landmarks: list[str] = []
        self.forms: list[str] = []
        self.labels_for: set[str] = set()
        self.controls: list[dict[str, Any]] = []
        self.headings: list[int] = []
        self.images: list[dict[str, Any]] = []
        self.status_roles: list[str] = []
        self.label_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        role = str(values.get("role") or "")
        if tag in {"main", "nav", "aside", "header", "footer"} or role in {"main", "navigation", "complementary", "banner", "contentinfo"}:
            self.landmarks.append(role or tag)
        if tag == "form":
            self.forms.append(str(values.get("id") or ""))
        if tag == "label":
            self.label_depth += 1
            if values.get("for"):
                self.labels_for.add(str(values["for"]))
        if tag in {"button", "input", "textarea", "select", "a"}:
            self.controls.append({"tag": tag, "nested_label": self.label_depth > 0, **values})
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings.append(int(tag[1]))
        if tag == "img":
            self.images.append(values)
        if role in {"status", "alert", "alertdialog"} or values.get("aria-live"):
            self.status_roles.append(role or str(values.get("aria-live")))

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self.label_depth:
            self.label_depth -= 1


class AccessibilityVerifier:
    REQUIRED_CHECKS = {
        "landmarks",
        "single_command_input",
        "control_labels",
        "keyboard_focusability",
        "visible_focus",
        "heading_hierarchy",
        "image_alt",
        "status_text",
        "touch_targets",
        "horizontal_overflow",
        "reduced_motion",
        "high_zoom",
        "approval_failure_announcement",
        "contrast",
    }

    def __init__(
        self,
        *,
        html_path: Path | str = DEFAULT_HTML_PATH,
        css_path: Path | str = DEFAULT_CSS_PATH,
        token_validator: DesignTokenValidator | None = None,
    ):
        self.html_path = Path(html_path)
        self.css_path = Path(css_path)
        self.token_validator = token_validator or DesignTokenValidator()

    def audit_static(self) -> dict[str, Any]:
        events = [self._event(ExecutiveEvent.DESIGN_ACCESSIBILITY_STARTED, "Accessibility audit started.")]
        parser = _AccessibilityParser()
        parser.feed(self.html_path.read_text(encoding="utf-8"))
        css = self.css_path.read_text(encoding="utf-8")
        checks: list[AccessibilityCheck] = []
        checks.append(self._check("landmarks", bool(parser.landmarks), "Document landmarks are present.", {"landmarks": parser.landmarks}))
        checks.append(self._check("single_command_input", parser.forms.count("executiveForm") == 1, "Exactly one primary Executive command form exists.", {"count": parser.forms.count("executiveForm")}))
        unlabeled = [
            control
            for control in parser.controls
            if control["tag"] in {"input", "textarea", "select"}
            and not control.get("aria-label")
            and not control.get("nested_label")
            and str(control.get("id") or "") not in parser.labels_for
            and not control.get("title")
        ]
        checks.append(self._check("control_labels", not unlabeled, "Interactive form controls have labels.", {"unlabeled": unlabeled[:20]}))
        unfocusable = [control for control in parser.controls if control.get("tabindex") == "-1" and control["tag"] != "a"]
        checks.append(self._check("keyboard_focusability", not unfocusable, "Controls remain keyboard focusable.", {"unfocusable": unfocusable}))
        focus_visible = ":focus-visible" in css or ":focus" in css
        checks.append(self._check("visible_focus", focus_visible, "CSS defines a visible focus treatment.", {"focus_rule_present": focus_visible}))
        hierarchy_ok = all(current <= previous + 1 for previous, current in zip(parser.headings, parser.headings[1:]))
        checks.append(self._check("heading_hierarchy", hierarchy_ok and bool(parser.headings), "Heading levels do not skip hierarchy.", {"headings": parser.headings}))
        missing_alt = [image for image in parser.images if "alt" not in image]
        checks.append(self._check("image_alt", not missing_alt, "Images include alt attributes.", {"missing_alt_count": len(missing_alt)}))
        checks.append(self._check("status_text", bool(parser.status_roles), "Status and failure content has announcement semantics.", {"status_roles": parser.status_roles}, warning=not parser.status_roles))
        checks.append(self._check("approval_failure_announcement", any(role in {"alert", "alertdialog"} for role in parser.status_roles), "Approval or failure states have alert semantics.", {"roles": parser.status_roles}, warning=True))
        reduced = "prefers-reduced-motion: reduce" in css and "animation-duration" in css
        checks.append(self._check("reduced_motion", reduced, "Reduced-motion CSS disables nonessential motion.", {"media_rule": reduced}))
        contrast = self.token_validator.validate().contrast_results
        checks.append(self._check("contrast", all(item["passed"] for item in contrast), "Token contrast pairs meet declared minimums.", {"pairs": contrast}))
        checks.extend(
            [
                AccessibilityCheck("touch_targets", "NOT_TESTED", "Touch targets require rendered browser dimensions.", {}),
                AccessibilityCheck("horizontal_overflow", "NOT_TESTED", "Overflow requires rendered viewport evidence.", {}),
                AccessibilityCheck("high_zoom", "NOT_TESTED", "High zoom requires rendered browser evidence.", {}),
            ]
        )
        return self._result(checks, events)

    def audit_url(
        self,
        url: str,
        *,
        viewport: Mapping[str, int],
        mission_id: str,
        browser_runtime: BrowserRuntime | None = None,
        reduced_motion: bool = False,
    ) -> dict[str, Any]:
        runtime = browser_runtime or BrowserRuntime(root=ROOT)
        events = [self._event(ExecutiveEvent.DESIGN_ACCESSIBILITY_STARTED, "Rendered accessibility audit started.", viewport=dict(viewport))]
        session_result = runtime.execute(
            BrowserAction("a11y-session", "", BrowserActionType.SESSION_CREATE, timeout_seconds=10),
            mission_id=mission_id,
        )
        session_id = str((session_result.evidence.get("session") or {}).get("session_id") or "")
        if session_result.state != "COMPLETED" and str(session_result.state) != "BrowserActionState.COMPLETED":
            checks = [AccessibilityCheck(check_id, "NOT_TESTED", "BrowserRuntime session was unavailable.", {}) for check_id in self.REQUIRED_CHECKS]
            return self._result(checks, events)
        try:
            runtime.set_viewport(
                session_id,
                mission_id=mission_id,
                width=int(viewport["width"]),
                height=int(viewport["height"]),
                mobile=int(viewport["width"]) < 700,
            )
            if reduced_motion:
                runtime.set_reduced_motion(session_id, mission_id=mission_id, enabled=True)
            navigation = runtime.execute(
                BrowserAction(
                    "a11y-navigate",
                    session_id,
                    BrowserActionType.NAVIGATE,
                    target={"allow_loopback": True},
                    value=url,
                    timeout_seconds=10,
                ),
                mission_id=mission_id,
            )
            observation = navigation.after_observation
            if observation is None:
                message = navigation.failure_reason or "Navigation produced no rendered observation."
                checks = [
                    AccessibilityCheck(
                        check_id,
                        "NOT_TESTED",
                        message,
                        {
                            "navigation_state": getattr(navigation.state, "value", str(navigation.state)),
                            "failure_reason": navigation.failure_reason,
                            "navigation_evidence": dict(navigation.evidence),
                        },
                    )
                    for check_id in self.REQUIRED_CHECKS
                ]
                return self._result(checks, events)
            metrics = runtime.evaluate_readonly(
                session_id,
                mission_id=mission_id,
                expression=r"""(() => {
                  const root = document.documentElement;
                  const controls = [...document.querySelectorAll('button,a[href],input,textarea,select,[tabindex]')]
                    .filter(e => { const r=e.getBoundingClientRect(), s=getComputedStyle(e); return s.display!=='none' && s.visibility!=='hidden' && r.width>0 && r.height>0; })
                    .map(e => { const r=e.getBoundingClientRect(); return {tag:e.tagName.toLowerCase(),id:e.id||'',width:r.width,height:r.height,name:e.getAttribute('aria-label')||(e.innerText||'').trim()}; });
                  return {
                    innerWidth: window.innerWidth,
                    scrollWidth: root.scrollWidth,
                    controls,
                    headings: [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].map(e=>Number(e.tagName[1])),
                    mainCount: document.querySelectorAll('main,[role=main]').length,
                    commandCount: document.querySelectorAll('#executiveForm').length,
                    textLength: (document.body.innerText||'').trim().length,
                    reducedMotionActive: matchMedia('(prefers-reduced-motion: reduce)').matches,
                    reducedAnimationNames: [...document.querySelectorAll('.presence-orb,.presence-flow,.presence-particle,.presence-line,.presence-core,.reactor span,.orbital span')].map(e=>getComputedStyle(e).animationName),
                    reducedTransitionDurations: [...document.querySelectorAll('.presence-orb,.presence-flow,.presence-particle,.presence-line,.presence-core,.reactor span,.orbital span')].map(e=>getComputedStyle(e).transitionDuration)
                  };
                })()""",
            )
            zoom_metrics = runtime.measure_zoom(
                session_id,
                mission_id=mission_id,
                zoom=2.0,
            )
            checks = self._rendered_checks(metrics, observation, viewport, zoom_metrics=zoom_metrics)
            static = self.audit_static()
            rendered_ids = {item.check_id for item in checks}
            checks.extend(
                AccessibilityCheck(item["check_id"], item["state"], item["message"], item["evidence"])
                for item in static["checks"]
                if item["check_id"] not in rendered_ids
            )
            return self._result(checks, events)
        finally:
            try:
                runtime.execute(BrowserAction("a11y-close", session_id, BrowserActionType.SESSION_CLOSE), mission_id=mission_id)
            except Exception:
                pass

    def _rendered_checks(
        self,
        metrics: Mapping[str, Any],
        observation: Any,
        viewport: Mapping[str, int],
        *,
        zoom_metrics: Mapping[str, Any] | None = None,
    ) -> list[AccessibilityCheck]:
        controls = metrics.get("controls") or []
        undersized = [
            item for item in controls
            if item.get("tag") in {"button", "a", "input", "textarea", "select"}
            and (float(item.get("width") or 0) < 44 or float(item.get("height") or 0) < 44)
        ]
        overflow = float(metrics.get("scrollWidth") or 0) > float(metrics.get("innerWidth") or 0) + 1
        ax_roles = {str(item.get("role") or "") for item in observation.accessibility_snapshot}
        zoom_evidence = dict(zoom_metrics or {})
        zoom_available = (
            float(zoom_evidence.get("zoom") or 0) == 2.0
            and int(zoom_evidence.get("text_length") or 0) > 0
            and bool(zoom_evidence.get("main_visible"))
            and bool(zoom_evidence.get("command_visible"))
        )
        checks = [
            self._check("landmarks", int(metrics.get("mainCount") or 0) >= 1, "Rendered page exposes a main landmark.", {"main_count": metrics.get("mainCount"), "ax_roles": sorted(ax_roles)}),
            self._check("single_command_input", int(metrics.get("commandCount") or 0) == 1, "Rendered page exposes one Executive command form.", {"count": metrics.get("commandCount")}),
            self._check("touch_targets", not undersized, "Rendered interactive targets meet 44px minimum dimensions.", {"undersized": undersized[:30]}),
            self._check("horizontal_overflow", not overflow, "Rendered page has no horizontal document overflow.", {"viewport": dict(viewport), "scroll_width": metrics.get("scrollWidth")}),
            self._check("high_zoom", zoom_available, "Primary content remains present at 200% zoom.", zoom_evidence),
        ]
        if metrics.get("reducedMotionActive"):
            animation_names = list(metrics.get("reducedAnimationNames") or [])
            transition_durations = list(metrics.get("reducedTransitionDurations") or [])
            checks.append(
                self._check(
                    "reduced_motion",
                    all(name in {"none", ""} for name in animation_names)
                    and all(duration in {"0s", "0.00001s"} for duration in transition_durations),
                    "Rendered reduced-motion mode stops continuous motion without hiding state.",
                    {
                        "active": True,
                        "animation_names": animation_names,
                        "transition_durations": transition_durations,
                    },
                )
            )
        return checks

    @staticmethod
    def _check(
        check_id: str,
        passed: bool,
        message: str,
        evidence: Mapping[str, Any],
        *,
        warning: bool = False,
    ) -> AccessibilityCheck:
        return AccessibilityCheck(check_id, "PASSED" if passed else "WARNING" if warning else "FAILED", message, evidence)

    def _result(self, checks: Sequence[AccessibilityCheck], events: list[dict[str, Any]]) -> dict[str, Any]:
        required_failed = any(
            item.check_id in self.REQUIRED_CHECKS and item.state in {"FAILED", "NOT_TESTED"}
            for item in checks
        )
        state = "FAILED" if required_failed else "PASSED"
        events.append(self._event(ExecutiveEvent.DESIGN_ACCESSIBILITY_COMPLETED, f"Accessibility audit completed with {state}.", state=state))
        return {
            "state": state,
            "checks": [item.to_dict() for item in checks],
            "summary": {
                status: sum(item.state == status for item in checks)
                for status in ("PASSED", "FAILED", "WARNING", "NOT_TESTED")
            },
            "audited_at": utc_now(),
            "events": events,
        }

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **metadata}


__all__ = ["AccessibilityCheck", "AccessibilityVerifier"]
