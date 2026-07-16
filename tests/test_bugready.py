from pathlib import Path

from dashboard.server import diagnostics_incidents, diagnostics_scan
from fusiondesk.core import BugReadyAgent


def healthy_snapshot():
    return {
        "health_endpoint": {"ok": True, "status": "ok"},
        "system_health": {"ok": True, "execution_engine_status": "Configured"},
        "openrouter_api_key_present": True,
        "python_dependencies": [{"name": "dotenv", "ok": True}],
        "dashboard_port": {"port": 4899, "conflict": False},
        "model_health": {"last_execution": {"ok": True}, "fallback_chain": [], "failed_models": []},
        "pytest": {"ok": True, "returncode": 0},
    }


def symptoms(incidents):
    return [incident["symptom"] for incident in incidents]


def test_bugready_empty_healthy_state(tmp_path):
    agent = BugReadyAgent(tmp_path / "incidents.json")

    incidents = agent.diagnose(healthy_snapshot())

    assert incidents == []
    assert diagnostics_incidents(agent)["active_alert"] is None


def test_bugready_detects_health_endpoint_failure():
    agent = BugReadyAgent()
    snapshot = {**healthy_snapshot(), "health_endpoint": {"ok": False, "error": "connection refused"}}

    incidents = agent.diagnose(snapshot)

    assert "FusionDesk health endpoint is failing." in symptoms(incidents)
    assert incidents[0]["repair_level"] == "safe_auto"


def test_bugready_detects_missing_python_dependency():
    agent = BugReadyAgent()
    snapshot = {**healthy_snapshot(), "python_dependencies": [{"name": "pytest", "ok": False}]}

    incidents = agent.diagnose(snapshot)

    assert any("Missing required Python dependency" in incident["symptom"] for incident in incidents)
    assert incidents[0]["repair_level"] == "approval_required"


def test_bugready_detects_missing_openrouter_key():
    agent = BugReadyAgent()
    snapshot = {**healthy_snapshot(), "openrouter_api_key_present": False}

    incidents = agent.diagnose(snapshot)

    assert "OPENROUTER_API_KEY is missing." in symptoms(incidents)
    assert incidents[0]["repair_level"] == "forbidden"


def test_bugready_detects_dashboard_port_conflict():
    agent = BugReadyAgent()
    snapshot = {**healthy_snapshot(), "dashboard_port": {"port": 4899, "conflict": True, "pid": "123"}}

    incidents = agent.diagnose(snapshot)

    assert any("Dashboard port 4899 is already occupied." == incident["symptom"] for incident in incidents)
    assert incidents[0]["recommended_action"] == "restart_registered_process"


def test_bugready_detects_model_execution_failure():
    agent = BugReadyAgent()
    snapshot = {
        **healthy_snapshot(),
        "model_health": {"last_execution": {"ok": False, "model": "openai/gpt-4o-mini", "error": "HTTP 503"}},
    }

    incidents = agent.diagnose(snapshot)

    assert any("Model execution failed" in incident["symptom"] for incident in incidents)
    assert incidents[0]["recommended_action"] == "switch_model_fallback"


def test_bugready_detects_repeated_model_fallback():
    agent = BugReadyAgent()
    snapshot = {
        **healthy_snapshot(),
        "model_health": {
            "last_execution": {"ok": True},
            "fallback_chain": ["openai/gpt-4o-mini", "google/gemini-2.5-flash", "deepseek/deepseek-chat"],
            "failed_models": ["openai/gpt-4o-mini", "google/gemini-2.5-flash"],
        },
    }

    incidents = agent.diagnose(snapshot)

    assert "Repeated model fallback detected." in symptoms(incidents)


def test_bugready_detects_failing_pytest_input():
    agent = BugReadyAgent()
    snapshot = {**healthy_snapshot(), "pytest": {"ok": False, "returncode": 1, "summary": "tests/test_x.py failed"}}

    incidents = agent.diagnose(snapshot)

    assert "Targeted pytest run failed." in symptoms(incidents)
    assert incidents[0]["recommended_action"] == "rerun_targeted_tests"


def test_unsafe_recovery_actions_require_approval(tmp_path):
    agent = BugReadyAgent(tmp_path / "incidents.json")
    incident = agent.diagnose({**healthy_snapshot(), "openrouter_api_key_present": False})[0]

    updated = agent.recover(incident, "modify_secrets")

    assert updated["repair_level"] == "forbidden"
    assert updated["status"] == "open"
    assert updated["validation"]["passed"] is False


def test_resolved_incidents_disappear_from_active_alerts(tmp_path):
    agent = BugReadyAgent(tmp_path / "incidents.json")
    incident = agent.diagnose({**healthy_snapshot(), "pytest": {"ok": False, "returncode": 1}})[0]

    updated = agent.recover(incident, {"action": "rerun_targeted_tests", "validation": {"passed": True, "message": "targeted tests passed"}})

    assert updated["status"] == "resolved"
    assert agent.list_incidents() == []
    assert agent.active_alert() is None


def test_dashboard_stays_clean_when_healthy():
    html = Path("dashboard/static/index.html").read_text()
    app = Path("dashboard/static/app.js").read_text()

    assert 'id="bugreadyAlert" class="bugready-alert hidden"' in html
    assert "/api/diagnostics/incidents" in app
    refresh_body = app.split("async function refresh()")[1].split("async function loadTradeMaster()")[0]
    assert 'api("/api/diagnostics/scan"' not in refresh_body


def test_dashboard_diagnostics_scan_helper_uses_supplied_snapshot(tmp_path):
    agent = BugReadyAgent(tmp_path / "incidents.json")

    result = diagnostics_scan({"snapshot": {**healthy_snapshot(), "pytest": {"ok": False, "returncode": 1}}}, agent)

    assert result["ok"] is True
    assert result["active_count"] == 1
    assert result["active_alert"]["problem"] == "Targeted pytest run failed."
