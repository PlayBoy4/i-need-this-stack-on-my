from pathlib import Path

from dashboard.server import (
    SessionStore,
    backend_health,
    build_fusiondesk_memory_context,
    extract_user_facts,
    normalize_session_id,
    model_generate_response,
    route_remote_command,
    run_trademaster_review,
    presence_snapshot,
    system_health,
    tool_state_for_plan,
)


class FakeModelRouter:
    def route(self, *, task, seat_plan, memory_context):
        return {
            "ok": True,
            "answer": "OK",
            "stage": "model_router",
            "execution": {"model": "anthropic/claude-fable-5", "attempts": [], "fallback_used": False},
        }


def test_session_store_persists_messages(tmp_path):
    store = SessionStore(tmp_path / "sessions.json")

    user = store.append_message("browser-test", "user", "Use FusionDesk test")
    assistant = store.append_message("browser-test", "assistant", "Thinking...", status="running")
    store.update_message("browser-test", assistant["id"], content="Done.", status="done")

    restored = SessionStore(tmp_path / "sessions.json").get("browser-test")

    assert restored["messages"][0]["id"] == user["id"]
    assert restored["messages"][0]["content"] == "Use FusionDesk test"
    assert restored["messages"][1]["content"] == "Done."
    assert restored["messages"][1]["status"] == "done"


def test_normalize_session_id_strips_unsafe_characters():
    assert normalize_session_id("../phone secret!") == "..phonesecret"


def test_backend_health_reports_persistent_routes():
    health = backend_health()

    assert health["ok"] is True
    assert health["status"] == "ok"
    assert "fusiondesk" in health["routes"]
    assert "trademaster" in health["routes"]
    assert health["sessionStoreReady"] is True


def test_server_exposes_conventional_health_alias():
    source = Path("dashboard/server.py").read_text()

    assert 'path in {"/health", "/api/health"}' in source


def test_model_generate_response_uses_registered_model_router():
    result = model_generate_response(
        {"model": "anthropic/claude-fable-5", "prompt": "Say OK"},
        model_router=FakeModelRouter(),
    )

    assert result == {
        "ok": True,
        "model": "anthropic/claude-fable-5",
        "text": "OK",
        "error": "",
        "raw": {
            "execution": {"model": "anthropic/claude-fable-5", "attempts": [], "fallback_used": False},
            "stage": "model_router",
        },
        "status": "success",
    }


def test_model_generate_response_rejects_inactive_model_as_json():
    result = model_generate_response({"model": "anthropic/not-real", "prompt": "Say OK"})

    assert result["ok"] is False
    assert result["status"] == "inactive_model"
    assert result["text"] == ""
    assert result["error"]


def test_remote_trademaster_routes_to_fusiondesk(monkeypatch):
    calls = []

    class FakeExecutiveCommandCenter:
        def run_command(self, user_goal):
            calls.append(user_goal)
            return {
                "id": "exec-test",
                "status": "complete",
                "report": "TradeMaster plan",
                "mission": {"id": "mission-test", "status": "complete", "final_answer": "TradeMaster plan", "seat_plan": {}, "execution": {}},
            }

    monkeypatch.setattr("dashboard.server.EXECUTIVE_COMMAND_CENTER", FakeExecutiveCommandCenter())

    result = route_remote_command("/trademaster risk review ES futures", [])

    assert result["ok"] is True
    assert result["message"] == "TradeMaster plan"
    assert calls == ["risk review ES futures"]


def test_claude_and_codex_commands_route_to_executive_center(monkeypatch):
    calls = []

    class FakeExecutiveCommandCenter:
        def run_command(self, user_goal):
            calls.append(user_goal)
            return {
                "id": "exec-test",
                "status": "complete",
                "report": f"handled {user_goal}",
                "mission": {
                    "id": "mission-test",
                    "status": "complete",
                    "final_answer": f"handled {user_goal}",
                    "seat_plan": {"selected_skill": "orchestration.solo"},
                    "execution": {},
                },
            }

    monkeypatch.setattr("dashboard.server.EXECUTIVE_COMMAND_CENTER", FakeExecutiveCommandCenter())

    claude = route_remote_command("/claude explain this repo", [])
    codex = route_remote_command("/codex audit this repo", [])

    assert claude["ok"] is True
    assert claude["route"] == "executive_command_center"
    assert codex["ok"] is True
    assert codex["route"] == "executive_command_center"
    assert calls == ["explain this repo", "audit this repo"]


def test_trademaster_review_delegates_to_executive_center():
    calls = []

    class FakeExecutiveCommandCenter:
        def run_command(self, user_goal):
            calls.append(user_goal)
            return {
                "id": "exec-trade-review",
                "status": "complete",
                "report": "Trade review saved",
                "mission": {
                    "id": "mission-trade-review",
                    "status": "complete",
                    "final_answer": "Trade review saved",
                    "proof": {
                        "runtime_dispatcher_used": "RuntimeDispatcher",
                        "output_file_path": "/tmp/IWM-trade-review.md",
                    },
                    "execution": {"runtime_steps": [{"step_type": "file_create", "status": "completed"}]},
                },
            }

    result = run_trademaster_review(
        {"ticker": "IWM", "direction": "Bullish", "entry": "0.24", "exit": "0.40"},
        command_center=FakeExecutiveCommandCenter(),
    )

    assert result["ok"] is True
    assert result["saved"] == "/tmp/IWM-trade-review.md"
    assert result["message"] == "Trade review saved: /tmp/IWM-trade-review.md"
    assert calls and calls[0].startswith("TradeMaster review payload:")


def test_frontend_has_no_legacy_session_chat_bootstrap():
    source = Path("dashboard/static/app.js").read_text()

    assert "/api/session?session_id=" not in source
    assert "localStorage.getItem(key)" not in source
    assert "Connection lost while FusionDesk was answering" not in source
    assert "chatForm" not in source
    assert source.count('api("/api/executive/commands"') == 1


def test_extracts_name_and_birthday_from_session_memory():
    messages = [
        {"role": "user", "content": "My name is Tatum."},
        {"role": "assistant", "content": "Got it."},
        {"role": "user", "content": "My birthday is July 3, 1990."},
    ]

    assert extract_user_facts(messages) == {"name": "Tatum", "birthday": "July 3, 1990"}


def test_tool_state_does_not_claim_internet_when_agent_reach_inactive(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.delenv("AGENT_REACH_ENABLED", raising=False)

    state = tool_state_for_plan({"connectors": ["openrouter", "agent_reach"]})

    assert state["openrouter"] == "active"
    assert state["internet_access"] == "inactive for this response"
    assert state["agent_reach"] == "registered only; not active"


def test_memory_context_contains_recap_facts_and_tool_state(monkeypatch):
    monkeypatch.delenv("AGENT_REACH_ENABLED", raising=False)
    messages = [{"role": "user", "content": "I'm Tatum and my bday is July 3."}]

    context = build_fusiondesk_memory_context(messages, {"connectors": ["agent_reach"]})

    assert context["facts"]["name"] == "Tatum"
    assert context["facts"]["birthday"] == "July 3"
    assert "Known facts" in context["recap"]
    assert context["tool_state"]["internet_access"] == "inactive for this response"


def test_frontend_surfaces_context_recap_and_requested_executive_navigation():
    app = Path("dashboard/static/app.js").read_text()
    html = Path("dashboard/static/index.html").read_text()

    assert "Flint Memories" in app
    assert "Executive Recommendation" in html
    assert "/api/trademaster/status" in app
    assert "/api/capabilities" in app
    assert ">Conversation history<" in html
    assert ">Active Missions<" in html
    assert ">Skills<" in html
    assert ">Artifacts<" in html


def test_command_center_is_primary_interface():
    app = Path("dashboard/static/app.js").read_text()
    html = Path("dashboard/static/index.html").read_text()

    assert "<title>FusionDesk Command Center</title>" in html
    assert 'data-view="chat"' not in html
    assert 'data-home-panel="conversation"' in html
    assert 'data-home-panel="missions"' in html
    assert 'data-home-panel="artifacts"' in html
    assert 'data-view="memory"' in html
    assert 'data-view="operations"' in html
    assert 'data-view="settings"' in html
    assert 'id="executiveForm"' in html
    assert 'id="missionForm"' not in html
    assert 'api("/api/executive/commands"' in app
    assert 'api("/api/presence"' in app


def test_presence_snapshot_uses_real_presence_engine():
    snapshot = presence_snapshot()

    assert snapshot["ok"] is True
    assert snapshot["presence"]["state"]["last_event_type"]
    assert snapshot["source"] == "system_health + latest Executive command + mission progress_events + runtime_steps"


def test_system_health_reports_runtime_shape():
    health = system_health()

    assert health["ok"] is True
    assert "router_status" in health
    assert "execution_engine_status" in health
    assert "seat_assignment_status" in health
    assert "streaming_status" in health
    assert "model_health" in health
    assert "connector_health" in health
    assert "memory_health" in health
    assert "last_execution_result" in health
    assert "failover_chain" in health
    assert "latency_ms" in health
    assert "cost" in health
    assert "success_rate" in health
    assert "model_orchestrator" in health
    assert all("health" in row for row in health["connector_health"])
    assert all("model_id" in row and "success_count" in row and "fallback_priority" in row for row in health["model_orchestrator"])
