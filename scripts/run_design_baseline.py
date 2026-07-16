#!/usr/bin/env python3
"""Capture FusionDesk's current design baseline without updating production UI."""

from __future__ import annotations

import json
import argparse
import urllib.request
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fusiondesk.core.accessibility_verifier import AccessibilityVerifier
from fusiondesk.core.component_contracts import validate_component_contracts
from fusiondesk.core.design_quality import DesignQualityReview
from fusiondesk.core.design_tokens import DesignTokenValidator
from fusiondesk.core.visual_baseline import VisualBaselineManager


BASE_URL = "http://127.0.0.1:4899"
REPORT_PATH = ROOT / "dashboard" / "visual-baselines" / "design-qa-report.json"


BASELINES = (
    {"name": "desktop-idle", "width": 1440, "height": 1000, "state": "idle"},
    {"name": "desktop-active-mission", "width": 1440, "height": 1000, "state": "active"},
    {"name": "desktop-blocker", "width": 1440, "height": 1000, "state": "blocker"},
    {"name": "desktop-completed-result", "width": 1440, "height": 1000, "state": "completed"},
    {"name": "desktop-diagnostics", "width": 1440, "height": 1000, "state": "diagnostics"},
    {"name": "mobile-idle", "width": 390, "height": 844, "state": "idle"},
    {"name": "mobile-active-mission", "width": 390, "height": 844, "state": "active"},
    {"name": "mobile-failed-result", "width": 390, "height": 844, "state": "failed"},
    {"name": "desktop-zoom-200", "width": 1440, "height": 1000, "state": "idle", "zoom": 2.0},
    {"name": "desktop-reduced-motion", "width": 1440, "height": 1000, "state": "active", "reduced_motion": True},
)


def read_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--approve-baseline-update",
        action="store_true",
        help="Explicitly approve creating or replacing screenshot baselines.",
    )
    args = parser.parse_args()
    token_result = DesignTokenValidator().validate().to_dict()
    component_result = validate_component_contracts()
    accessibility = AccessibilityVerifier()
    accessibility_results = [
        accessibility.audit_url(
            f"{BASE_URL}/",
            viewport={"width": 1440, "height": 1000},
            mission_id="design-a11y-desktop",
        ),
        accessibility.audit_url(
            f"{BASE_URL}/",
            viewport={"width": 390, "height": 844},
            mission_id="design-a11y-mobile",
        ),
        accessibility.audit_url(
            f"{BASE_URL}/",
            viewport={"width": 1440, "height": 1000},
            mission_id="design-a11y-reduced-motion",
            reduced_motion=True,
        ),
    ]
    manager = VisualBaselineManager(root=ROOT)
    visual_results = []
    for baseline in BASELINES:
        record = manager.capture(
            name=baseline["name"],
            url=f"{BASE_URL}/test/design-fixtures.html?state={baseline['state']}",
            viewport={"width": baseline["width"], "height": baseline["height"]},
            page_state=baseline["state"],
            approve_baseline_update=args.approve_baseline_update,
            zoom=float(baseline.get("zoom") or 1.0),
            reduced_motion=bool(baseline.get("reduced_motion")),
        )
        visual_results.append(record.to_dict())
    executive = read_json(f"{BASE_URL}/api/executive/view").get("executive") or {}
    review = DesignQualityReview().review(
        token_validation=token_result,
        component_validation=component_result,
        accessibility_results=accessibility_results,
        visual_results=visual_results,
        executive_view=executive,
    )
    report = {
        "state": review["state"],
        "token_validation": token_result,
        "component_validation": component_result,
        "accessibility": accessibility_results,
        "visual_baselines": visual_results,
        "design_review": review,
        "executive_view_reference": {
            "command_id": executive.get("command_id"),
            "mission_state": executive.get("mission_state"),
            "verification_state": executive.get("verification_state"),
        },
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "state": report["state"],
        "report": str(REPORT_PATH),
        "baselines": len(visual_results),
        "accessibility": [item["summary"] for item in accessibility_results],
        "failed_gates": review["failed_gates"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
