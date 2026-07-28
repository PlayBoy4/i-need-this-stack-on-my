import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from dashboard import server as dashboard_server
from fusiondesk.core.openai_compat import OpenAICompatibilityAPI


class FakeCommandCenter:
    def run_command(self, text, **kwargs):
        return {
            "id": "exec-http",
            "status": "complete",
            "mission": {
                "id": "mission-http",
                "status": "complete",
                "current_state": "COMPLETED",
                "verified_response": f"Verified: {text}",
                "verification_status": {"state": "VERIFIED"},
                "memory_path": "/tmp/mission-http.json",
                "execution": {
                    "draft_model_requested": "claude-sonnet",
                    "draft_model_selected": "anthropic/claude-sonnet-5",
                    "draft_model_used": "anthropic/claude-sonnet-5",
                    "draft_provider": "fixture_provider",
                    "draft_fallback_used": False,
                    "attempts": [],
                },
            },
        }

    def manage_mission(self, mission_id, action, payload):
        return {"id": mission_id, "status": "cancelled", "current_state": "CANCELLED"}


@pytest.fixture
def openai_server(monkeypatch):
    monkeypatch.delenv("FUSIONDESK_API_KEY", raising=False)
    monkeypatch.setattr(
        dashboard_server,
        "OPENAI_COMPATIBILITY_API",
        OpenAICompatibilityAPI(FakeCommandCenter()),
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard_server.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def request_json(url, *, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=3) as response:
        return response.status, response.headers, json.loads(response.read().decode("utf-8"))


def test_http_models_and_chat_completion(openai_server):
    model_status, _, models = request_json(f"{openai_server}/v1/models")
    completion_status, _, completion = request_json(
        f"{openai_server}/v1/chat/completions",
        payload={
            "model": "fusiondesk",
            "messages": [{"role": "user", "content": "Summarize this repository."}],
        },
    )

    assert model_status == 200
    assert models["data"][0]["id"] == "fusiondesk"
    assert completion_status == 200
    assert completion["choices"][0]["message"]["content"] == "Verified: Summarize this repository."
    assert completion["fusiondesk"]["mission_id"] == "mission-http"


def test_http_stream_uses_openai_sse_frames(openai_server):
    request = urllib.request.Request(
        f"{openai_server}/v1/chat/completions",
        data=json.dumps(
            {
                "model": "fusiondesk",
                "stream": True,
                "messages": [{"role": "user", "content": "Summarize this repository."}],
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=3) as response:
        body = response.read().decode("utf-8")
        content_type = response.headers["Content-Type"]

    assert content_type == "text/event-stream"
    assert '"role": "assistant"' in body
    assert "Verified: Summarize this repository." in body
    assert body.endswith("data: [DONE]\n\n")


def test_http_invalid_model_returns_openai_error(openai_server):
    request = urllib.request.Request(
        f"{openai_server}/v1/chat/completions",
        data=json.dumps(
            {
                "model": "not-fusiondesk",
                "messages": [{"role": "user", "content": "Summarize this repository."}],
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(request, timeout=3)

    error = json.loads(caught.value.read().decode("utf-8"))
    assert caught.value.code == 404
    assert error["error"]["code"] == "model_not_found"


def test_http_cancel_extension_uses_mission_lifecycle(openai_server):
    status, _, result = request_json(
        f"{openai_server}/v1/fusiondesk/missions/mission-http/cancel",
        payload={"reason": "User stopped generation."},
    )

    assert status == 200
    assert result["cancelled"] is True
    assert result["id"] == "mission-http"
