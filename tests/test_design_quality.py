from fusiondesk.core.design_quality import DesignQualityReview


def inputs():
    return {
        "token_validation": {"state": "PASSED", "issues": [], "raw_value_count": 0},
        "component_validation": {"state": "PASSED", "failures": [], "command_surface_count": 1, "diagnostics_primary": False},
        "accessibility_results": [{
            "state": "PASSED",
            "checks": [
                {"check_id": "reduced_motion", "state": "PASSED"},
                {"check_id": "touch_targets", "state": "PASSED"},
                {"check_id": "approval_failure_announcement", "state": "PASSED"},
            ],
        }],
        "visual_results": [{
            "name": "desktop-idle",
            "diff_result": {"state": "MATCH"},
            "layout_issues": [],
            "baseline_reference": "approved/desktop-idle.png",
            "current_reference": "current/desktop-idle.png",
            "screenshot_hash": "abc123",
        }],
        "executive_view": {"timeline": [], "verification_state": "VERIFIED"},
    }


def test_deterministic_design_review_passes_complete_evidence():
    result = DesignQualityReview().review(**inputs())
    assert result["state"] == "PASSED"


def test_accessibility_failure_cannot_be_overridden_by_judge():
    data = inputs()
    data["accessibility_results"] = [{"state": "FAILED", "checks": [{"check_id": "touch_targets", "state": "FAILED"}]}]
    data["judge_advisory"] = {"state": "PASSED"}
    result = DesignQualityReview().review(**data)
    assert result["state"] == "FAILED"
    assert result["judge_advisory"]["override_applied"] is False


def test_visual_regression_is_a_deterministic_failure():
    data = inputs()
    data["visual_results"] = [{"name": "mobile-idle", "diff_result": {"state": "LARGE_CHANGE"}, "layout_issues": []}]
    result = DesignQualityReview().review(**data)
    assert result["deterministic_failures"]["visual_regression"] is True


def test_evidence_references_are_preserved():
    result = DesignQualityReview().review(**inputs())
    assert all(item["evidence_references"] for item in result["rubric"])
