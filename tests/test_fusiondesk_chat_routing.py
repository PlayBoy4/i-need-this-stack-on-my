import time
from pathlib import Path

from dashboard.server import chat, fusiondesk_chat, is_fusiondesk_chat, route_chat, seat_assignment


class FakeExecutionEngine:
    def execute(self, *, task, plan, memory_context=None):
        self.memory_context = memory_context or {}
        return {
            "ok": True,
            "message": f"Executed: {task}",
            "execution": {
                "connector": "openrouter",
                "model": plan["seat_assignments"][0]["model"],
                "attempts": [{"connector": "openrouter", "model": plan["seat_assignments"][0]["model"], "ok": True}],
                "fallback_used": False,
            },
        }


class FakeModelRouter:
    def __init__(self):
        self.engine = FakeExecutionEngine()

    def route(self, *, task, seat_plan, memory_context=None):
        return self.engine.execute(task=task, plan=seat_plan, memory_context=memory_context)


def mock_execution(monkeypatch):
    monkeypatch.setattr("dashboard.server.MODEL_ROUTER", FakeModelRouter())


class FakeExecutiveCommandCenter:
    def __init__(self):
        self.calls = []

    def run_command(self, user_goal):
        self.calls.append(user_goal)
        return {
            "id": "exec-test",
            "status": "complete",
            "report": "Executive Command Center completed mission mission-test with 2 tasks; no approval required.",
            "mission": {
                "id": "mission-test",
                "status": "complete",
                "final_answer": f"Judged: {user_goal}",
                "workflow": [{"title": "Plan mission approach", "seat": "planner"}],
                "runtime_steps": [
                    {
                        "step_id": "step-01",
                        "step_type": "model_call",
                        "assigned_seat": "planner",
                        "runtime": "openrouter",
                        "status": "completed",
                        "proof": {"ok": True},
                    },
                    {
                        "step_id": "step-02",
                        "step_type": "judge",
                        "assigned_seat": "judge",
                        "runtime": "openrouter",
                        "status": "completed",
                        "proof": {"ok": True, "execution": {"model": "anthropic/claude-fable-5"}},
                    },
                ],
                "seat_plan": {
                    "selected_skill": "research.web_research",
                    "connectors": ["openrouter", "local_filesystem"],
                    "seat_assignments": [{"seat": "judge", "model": "claude-fable-5"}],
                },
                "execution": {"judge_model_used": "anthropic/claude-fable-5", "runtime_steps": []},
            },
        }


def mock_executive(monkeypatch):
    center = FakeExecutiveCommandCenter()
    monkeypatch.setattr("dashboard.server.EXECUTIVE_COMMAND_CENTER", center)
    return center


def test_detects_use_fusiondesk_prefix():
    assert is_fusiondesk_chat("Use FusionDesk research competitors")
    assert is_fusiondesk_chat("use fusiondesk: make a marketing plan")
    assert is_fusiondesk_chat("please assign seats for this research task")
    assert is_fusiondesk_chat("TradeMaster risk review")
    assert is_fusiondesk_chat("build a marketing campaign for a daycare")
    assert is_fusiondesk_chat("what should FusionDesk do here")
    assert not is_fusiondesk_chat("research competitors")


def test_normal_hello_routes_to_executive_even_when_qwen_enabled(monkeypatch):
    monkeypatch.setattr("dashboard.server.DEFAULT_CHAT_ROUTE", "qwen")
    monkeypatch.setattr("dashboard.server.LOCAL_CHAT_ENABLED", True)
    center = mock_executive(monkeypatch)

    result = route_chat("hello", [])

    assert result["route"] == "executive_command_center"
    assert result["local_model_status"] == "Bypassed"
    assert center.calls == ["hello"]


def test_plain_chat_disabled_still_routes_normal_command_to_executive(monkeypatch):
    def fail_if_qwen_called(prompt, history):
        raise AssertionError("Disabled plain chat called local_model_generation")

    monkeypatch.setattr("dashboard.server.DEFAULT_CHAT_ROUTE", "qwen")
    monkeypatch.setattr("dashboard.server.LOCAL_CHAT_ENABLED", False)
    monkeypatch.setattr("dashboard.server.chat", fail_if_qwen_called)
    center = mock_executive(monkeypatch)

    result = route_chat("hello", [])

    assert result["ok"] is True
    assert result["route"] == "executive_command_center"
    assert result["local_model_status"] == "Bypassed"
    assert center.calls == ["hello"]


def test_default_route_fusiondesk(monkeypatch):
    def fail_if_qwen_called(prompt, history):
        raise AssertionError("Default FusionDesk route called local_model_generation")

    monkeypatch.setattr("dashboard.server.DEFAULT_CHAT_ROUTE", "fusiondesk")
    monkeypatch.setattr("dashboard.server.LOCAL_CHAT_ENABLED", False)
    monkeypatch.setattr("dashboard.server.chat", fail_if_qwen_called)
    mock_executive(monkeypatch)

    result = route_chat("hello", [])

    assert result["ok"] is True
    assert result["route"] == "executive_command_center"
    assert result["local_model_status"] == "Bypassed"


def test_fusiondesk_chat_returns_without_model_call(monkeypatch):
    center = mock_executive(monkeypatch)
    result = fusiondesk_chat("Use FusionDesk web research competitor AI dashboards with sources")

    assert result["ok"] is True
    assert result["route"] == "executive_command_center"
    assert result["message"] == "Judged: web research competitor AI dashboards with sources"
    assert result["mission"]["seat_plan"]["selected_skill"] == "research.web_research"
    assert result["local_model_status"] == "Bypassed"
    assert center.calls == ["web research competitor AI dashboards with sources"]


def test_use_fusiondesk_assign_seats_routes_to_fusiondesk_without_qwen(monkeypatch):
    def fail_if_qwen_called(prompt, history):
        raise AssertionError("FusionDesk route called local_model_generation")

    monkeypatch.setattr("dashboard.server.chat", fail_if_qwen_called)
    mock_executive(monkeypatch)

    result = route_chat("Use FusionDesk to assign seats for a marketing campaign", [])

    assert result["ok"] is True
    assert result["route"] == "executive_command_center"
    assert result["local_model_status"] == "Bypassed"
    assert result["seat_engine_status"] == "Executed"
    assert result["message"] == "Judged: to assign seats for a marketing campaign"


def test_fusiondesk_route_returns_under_one_second(monkeypatch):
    def fail_if_qwen_called(prompt, history):
        raise AssertionError("FusionDesk route called local_model_generation")

    monkeypatch.setattr("dashboard.server.chat", fail_if_qwen_called)
    mock_executive(monkeypatch)

    started = time.perf_counter()
    result = route_chat("assign seats for TradeMaster risk review", [])
    elapsed = time.perf_counter() - started

    assert result["ok"] is True
    assert result["route"] == "executive_command_center"
    assert elapsed < 1


def test_normal_chat_returns_unavailable_when_qwen_offline(monkeypatch):
    monkeypatch.setattr("dashboard.server.health", lambda: {"status": "offline"})

    result = chat("normal local chat", [])

    assert result["ok"] is False
    assert result["message"] == "Local model unavailable at stage: local_model_health"
    assert result["error_stage"] == "local_model_health"
    assert result["local_model_status"] == "Unavailable: local_model_health"
    assert result["seat_engine_status"] == "Bypassed"


def test_qwen_request_timeout_is_30_seconds():
    source = Path("dashboard/server.py").read_text()

    assert "STAGE_TIMEOUT_SECONDS = 30" in source
    assert "urllib.request.urlopen(req, timeout=STAGE_TIMEOUT_SECONDS)" in source


def test_qwen_generation_timeout_reports_exact_stage(monkeypatch):
    def timeout_urlopen(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr("dashboard.server.health", lambda: {"status": "ok"})
    monkeypatch.setattr("dashboard.server.urllib.request.urlopen", timeout_urlopen)

    result = chat("normal local chat", [])

    assert result["ok"] is False
    assert result["message"] == "Local Qwen is taking too long. Use FusionDesk commands or try again after restarting the local model."
    assert result["error_stage"] == "local_model_generation"
    assert result["local_model_status"] == "Online but slow"
    assert result["friendly_fallback"] is True


def test_seat_assignment_timeout_reports_exact_stage(monkeypatch):
    def never_returns():
        import time

        time.sleep(0.05)
        return {"selected_skill": "research.web_research"}

    monkeypatch.setattr("dashboard.server.STAGE_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr("dashboard.server.SeatAssignmentEngine.load", lambda: type("Engine", (), {"assign": lambda self, **kwargs: never_returns()})())

    result = seat_assignment({"task": "research competitors"})

    assert result["ok"] is False
    assert result["message"] == "Timed out at stage: seat_assignment.engine"
    assert result["error_stage"] == "seat_assignment.engine"


def test_ui_exposes_only_the_canonical_executive_command_path():
    source = Path("dashboard/static/app.js").read_text()
    html = Path("dashboard/static/index.html").read_text()

    assert source.count('api("/api/executive/commands"') == 1
    assert 'fetch("/api/chat/stream"' not in source
    assert 'api("/api/chat"' not in source
    assert "chatForm" not in source
    assert 'id="chatForm"' not in html
    assert 'id="executiveForm"' in html
