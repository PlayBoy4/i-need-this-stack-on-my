from dashboard.server import reality_smoke_check, runtime_reality_audit


def test_reality_audit_labels_placeholder_surfaces():
    audit = runtime_reality_audit()

    components = {item["component"]: item for item in audit["components"]}

    assert audit["ok"] is True
    assert components["Brain"]["status"] == "Not Connected"
    assert components["Agent List / Active Agents"]["status"] == "Not Connected"
    assert components["TradeMaster"]["status"] == "Partial"
    assert "hardcoded" not in components["Missions"]["real"].casefold()
    assert audit["smoke_endpoint"] == "/api/reality/smoke"


def test_reality_smoke_check_reports_runtime_components():
    smoke = reality_smoke_check()

    assert smoke["ok"] is True
    assert smoke["endpoint"] == "/api/reality/smoke"
    assert smoke["type"] == "read_only_runtime_smoke"
    assert smoke["checks"]["executive_command_center"] is True
    assert smoke["checks"]["mission_runtime"] is True
    assert smoke["checks"]["runtime_dispatcher"] is True
    assert smoke["runtime"]["judge_model"] == "claude-fable-5"
