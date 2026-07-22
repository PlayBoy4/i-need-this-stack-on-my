from fusiondesk.core.component_contracts import COMPONENT_CONTRACTS, validate_component_contracts


def test_required_component_catalog_is_complete():
    required = {
        "command_surface", "mission_header", "mission_timeline", "office_switcher",
        "office_workspace", "recommendation", "approval_prompt", "blocker_message",
        "evidence_reference", "status_indicator", "presence_surface",
        "flint_memory_item", "diagnostics_capability_row",
    }
    assert required == {item.component_id for item in COMPONENT_CONTRACTS}


def test_every_component_has_accessibility_and_evidence_contract():
    assert all(item.accessibility_role and item.keyboard_behavior for item in COMPONENT_CONTRACTS)
    assert all(item.evidence_requirements and item.forbidden_fake_states for item in COMPONENT_CONTRACTS)


def test_component_validation_detects_one_primary_command_surface():
    result = validate_component_contracts()
    assert result["command_surface_count"] == 1


def test_legacy_chat_and_dead_command_listeners_are_absent():
    result = validate_component_contracts()
    assert result["state"] == "PASSED"
    assert result["legacy_command_references"] == []
    assert "PARALLEL_COMMAND_SURFACE" not in {item["code"] for item in result["failures"]}


def test_exactly_one_canonical_executive_endpoint_is_wired():
    result = validate_component_contracts()
    assert result["canonical_command_endpoint"] == "/api/executive/commands"
    assert result["canonical_command_endpoint_count"] == 1


def test_diagnostics_contract_is_not_primary():
    result = validate_component_contracts()
    assert result["diagnostics_primary"] is False
    assert all(not (item.primary and item.diagnostics) for item in COMPONENT_CONTRACTS)


def test_executive_home_keeps_one_command_horizon_and_evidence_driven_presence():
    html = __import__("pathlib").Path("dashboard/static/index.html").read_text()
    script = __import__("pathlib").Path("dashboard/static/app.js").read_text()

    assert html.count('id="executiveForm"') == 1
    assert 'class="command-horizon"' in html
    assert 'aria-label="Fusion navigation"' in html
    assert 'id="alphaMissionObjective"' in html
    assert 'id="alphaEvidenceCount"' in html
    assert 'id="presenceCore" class="presence-orb idle"' in html
    assert "presence-glyph" not in html
    assert "alphaPresenceForMission" in script
    assert "setAlphaPresence(\"Thinking\"" in script
    assert 'verification === "VERIFIED"' in script
    assert {"idle", "listening", "thinking", "executing", "waiting", "completed", "failed"} <= {
        tone
        for tone in ("idle", "listening", "thinking", "executing", "waiting", "completed", "failed")
        if f'tone: "{tone}"' in script or f'"{tone}", "{tone}"' in script
    }
    assert {"ready", "receiving", "understanding", "working", "waiting", "responding", "failed", "disconnected"} <= {
        state
        for contract in COMPONENT_CONTRACTS
        if contract.component_id == "presence_surface"
        for state in contract.permitted_states
    }


def test_executive_home_has_requested_live_navigation_and_context_surfaces():
    html = __import__("pathlib").Path("dashboard/static/index.html").read_text()
    script = __import__("pathlib").Path("dashboard/static/app.js").read_text()

    for label in ("Conversation history", "Active Missions", "Skills", "Memory", "Artifacts", "Settings"):
        assert f">{label}<" in html
    for element_id in (
        "missionProgressList", "sidebarArtifactList", "alphaFlintState", "contextVerification",
        "contextJudge", "contextRuntimeModel", "contextDiagnostics",
    ):
        assert f'id="{element_id}"' in html
    for endpoint in (
        "/api/executive", "/api/executive/view", "/api/executive/events", "/api/presence",
        "/api/missions", "/api/capabilities", "/api/system/health",
    ):
        assert endpoint in script
    assert "renderMissionProgress" in script
    assert "renderArtifacts" in script
    assert "renderContextPanel" in script
