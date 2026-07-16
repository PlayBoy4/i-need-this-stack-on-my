from pathlib import Path

from fusiondesk.core.accessibility_verifier import AccessibilityVerifier


def test_static_audit_runs_with_structured_states():
    result = AccessibilityVerifier().audit_static()
    assert result["state"] in {"PASSED", "FAILED"}
    assert set(result["summary"]) == {"PASSED", "FAILED", "WARNING", "NOT_TESTED"}


def test_landmarks_and_single_command_surface_are_checked():
    checks = {item["check_id"]: item for item in AccessibilityVerifier().audit_static()["checks"]}
    assert checks["landmarks"]["state"] == "PASSED"
    assert checks["single_command_input"]["state"] == "PASSED"


def test_canonical_command_input_and_controls_are_labeled():
    checks = {item["check_id"]: item for item in AccessibilityVerifier().audit_static()["checks"]}
    assert checks["control_labels"]["state"] == "PASSED"
    html = Path("dashboard/static/index.html").read_text()
    assert '<label for="executiveGoal">' in html
    assert 'aria-label="Refresh status"' in html


def test_visible_focus_and_reduced_motion_are_proven():
    checks = {item["check_id"]: item for item in AccessibilityVerifier().audit_static()["checks"]}
    assert checks["visible_focus"]["state"] == "PASSED"
    assert checks["reduced_motion"]["state"] == "PASSED"
    css = Path("dashboard/static/styles.css").read_text()
    assert "animation: none !important" in css
    assert "var(--fusion-reduced-motion-duration)" in css


def test_status_approval_and_failure_announcements_are_semantic_and_bounded():
    checks = {item["check_id"]: item for item in AccessibilityVerifier().audit_static()["checks"]}
    assert checks["status_text"]["state"] == "PASSED"
    assert checks["approval_failure_announcement"]["state"] == "PASSED"
    html = Path("dashboard/static/index.html").read_text()
    app = Path("dashboard/static/app.js").read_text()
    assert 'id="missionAnnouncement"' in html
    assert 'id="urgentAnnouncement"' in html
    assert "state.lastAnnouncementKey === key" in app
    assert "Approval required." in app
    assert "Mission failed." in app
    assert "Mission completed and verification passed." in app


def test_required_control_css_uses_touch_target_token():
    css = Path("dashboard/static/styles.css").read_text()
    assert "min-height: var(--fusion-touch-minimum)" in css
    assert "min-width: var(--fusion-touch-minimum)" in css


def test_contrast_token_pairs_are_checked():
    check = next(item for item in AccessibilityVerifier().audit_static()["checks"] if item["check_id"] == "contrast")
    assert check["state"] == "PASSED"
    assert check["evidence"]["pairs"]


def test_rendered_touch_target_failure_is_deterministic():
    verifier = AccessibilityVerifier()
    checks = verifier._rendered_checks(
        {"controls": [{"tag": "button", "width": 40, "height": 40}], "innerWidth": 390, "scrollWidth": 390, "mainCount": 1, "commandCount": 1, "textLength": 20},
        type("Observation", (), {"accessibility_snapshot": ()})(),
        {"width": 390, "height": 844},
        zoom_metrics={"zoom": 2.0, "text_length": 20, "main_visible": True, "command_visible": True},
    )
    assert next(item for item in checks if item.check_id == "touch_targets").state == "FAILED"


def test_rendered_horizontal_overflow_is_deterministic():
    verifier = AccessibilityVerifier()
    checks = verifier._rendered_checks(
        {"controls": [], "innerWidth": 390, "scrollWidth": 500, "mainCount": 1, "commandCount": 1, "textLength": 20},
        type("Observation", (), {"accessibility_snapshot": ()})(),
        {"width": 390, "height": 844},
        zoom_metrics={"zoom": 2.0, "text_length": 20, "main_visible": True, "command_visible": True},
    )
    assert next(item for item in checks if item.check_id == "horizontal_overflow").state == "FAILED"


def test_rendered_reduced_motion_requires_stopped_continuous_motion():
    verifier = AccessibilityVerifier()
    checks = verifier._rendered_checks(
        {
            "controls": [],
            "innerWidth": 1440,
            "scrollWidth": 1440,
            "mainCount": 1,
            "commandCount": 1,
            "reducedMotionActive": True,
            "reducedAnimationNames": ["none"],
            "reducedTransitionDurations": ["0s"],
        },
        type("Observation", (), {"accessibility_snapshot": ()})(),
        {"width": 1440, "height": 1000},
        zoom_metrics={"zoom": 2.0, "text_length": 20, "main_visible": True, "command_visible": True},
    )
    assert next(item for item in checks if item.check_id == "reduced_motion").state == "PASSED"


def test_nested_native_label_is_recognized(tmp_path):
    html = tmp_path / "index.html"
    css = tmp_path / "styles.css"
    html.write_text(
        '<main><form id="executiveForm"><label>Model<select id="model"><option>A</option></select></label></form></main>',
        encoding="utf-8",
    )
    css.write_text(":focus-visible{outline:2px solid blue}@media(prefers-reduced-motion: reduce){*{animation-duration:0.01ms}}", encoding="utf-8")
    checks = {
        item["check_id"]: item
        for item in AccessibilityVerifier(html_path=html, css_path=css).audit_static()["checks"]
    }
    assert checks["control_labels"]["state"] == "PASSED"


def test_missing_rendered_evidence_cannot_pass_required_audit():
    verifier = AccessibilityVerifier()
    result = verifier._result(
        [
            type(
                "Check",
                (),
                {
                    "check_id": "touch_targets",
                    "state": "NOT_TESTED",
                    "to_dict": lambda self: {
                        "check_id": self.check_id,
                        "state": self.state,
                        "message": "not tested",
                        "evidence": {},
                    },
                },
            )()
        ],
        [],
    )
    assert result["state"] == "FAILED"
