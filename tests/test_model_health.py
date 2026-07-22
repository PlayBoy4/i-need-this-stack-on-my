from __future__ import annotations

import json

from fusiondesk.core.execution import ExecutionEngine, load_model_registry, probe_model_health, resolve_executable_model
from fusiondesk.core.mission_runtime import MissionRuntime
from fusiondesk.core.model_health import effective_health, eligible, reconcile_registries, sanitize_error
from fusiondesk.core.registry import ModelCatalog


class SuccessfulProbe:
    def generate(self, **kwargs):
        assert kwargs["max_output_tokens"] == 4
        return "OK"


class FailedProbe:
    def __init__(self, error: str):
        self.error = error

    def generate(self, **kwargs):
        raise RuntimeError(self.error)


class ProviderNormalizedConnector:
    last_actual_model = "openai/gpt-4o-provider-normalized"

    def generate(self, **kwargs):
        return "OK"


def registry_entry(profile_id: str) -> dict:
    return next(item for item in load_model_registry()["models"] if item["profile_id"] == profile_id)


def test_profile_and_execution_registry_reconcile():
    result = reconcile_registries(ModelCatalog.load().profiles, load_model_registry()["models"])

    assert result["valid"] is True
    assert result["execution_without_profile"] == []
    assert result["duplicate_provider_models"] == []
    assert set(result["profiles_without_execution"]) == {"claude-haiku", "gemini-2.5-pro", "godmode-local"}


def test_gpt_profiles_have_truthful_provider_names():
    assert registry_entry("gpt-4o")["provider_model"] == "openai/gpt-4o"
    assert registry_entry("gpt-4o-mini")["provider_model"] == "openai/gpt-4o-mini"
    assert "gpt-4.1" in registry_entry("gpt-4o")["deprecated_aliases"]
    assert "gpt-4.1-mini" in registry_entry("gpt-4o-mini")["deprecated_aliases"]


def test_untested_model_is_excluded_without_experimental_override(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("FUSIONDESK_MODEL_HEALTH_PATH", str(tmp_path / "empty.json"))

    assert resolve_executable_model("claude-sonnet") is None
    assert resolve_executable_model("claude-sonnet", experimental_override=True) == "anthropic/claude-sonnet-5"


def test_successful_probe_transitions_model_to_healthy(tmp_path, monkeypatch):
    path = tmp_path / "health.json"
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("FUSIONDESK_MODEL_HEALTH_PATH", str(path))

    result = probe_model_health("claude-sonnet", connector=SuccessfulProbe(), state_path=path)

    assert result["ok"] is True
    assert result["state"] == "healthy"
    assert result["requested_model"] == "claude-sonnet"
    assert result["selected_model"] == "anthropic/claude-sonnet-5"
    assert result["actual_model"] == "anthropic/claude-sonnet-5"
    assert resolve_executable_model("claude-sonnet") == "anthropic/claude-sonnet-5"


def test_provider_actual_model_is_distinct_from_fallback():
    engine = ExecutionEngine(connectors={"openrouter": ProviderNormalizedConnector()})

    result = engine.execute(
        task="test provider normalization",
        plan={
            "connectors": ["openrouter"],
            "requested_model": "gpt-4o",
            "preferred_models": ["gpt-4o"],
            "strict_preferred_models": True,
        },
    )

    truth = result["execution"]
    assert truth["selected_model"] == "openai/gpt-4o"
    assert truth["actual_model"] == "openai/gpt-4o-provider-normalized"
    assert truth["fallback_used"] is False
    assert truth["substitution_type"] == "provider_normalization"
    assert truth["health_state"] == "healthy"


def test_failed_probe_is_unreachable_then_degraded_after_prior_success(tmp_path, monkeypatch):
    path = tmp_path / "health.json"
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-value")
    monkeypatch.setenv("FUSIONDESK_MODEL_HEALTH_PATH", str(path))

    first = probe_model_health("gpt-4o", connector=FailedProbe("Bearer sk-or-secret-value denied"), state_path=path)
    assert first["state"] == "unreachable"
    assert "secret-value" not in json.dumps(first)

    probe_model_health("gpt-4o", connector=SuccessfulProbe(), state_path=path)
    degraded = probe_model_health("gpt-4o", connector=FailedProbe("HTTP 503"), state_path=path)
    assert degraded["state"] == "degraded"
    assert resolve_executable_model("gpt-4o") is None


def test_secret_sanitizer_never_returns_key_material(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-supersecret123")
    cleaned = sanitize_error("Bearer sk-or-supersecret123 and sk-othersecret456")

    assert "supersecret" not in cleaned
    assert "othersecret" not in cleaned
    assert "[REDACTED]" in cleaned


def test_judge_uses_a_healthy_independent_model(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    path = tmp_path / "health.json"
    path.write_text(
        json.dumps(
            {
                "models": {
                    "anthropic/claude-fable-5": {"state": "healthy"},
                    "openai/gpt-4o": {"state": "healthy"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("FUSIONDESK_MODEL_HEALTH_PATH", str(path))
    runtime = MissionRuntime(memory_dir=tmp_path / "missions", recover_on_startup=False)

    plan = runtime._judge_plan(
        {"user_goal": "verify"},
        {"connectors": ["openrouter"], "warnings": []},
        "claude-fable-5",
        worker_model="anthropic/claude-fable-5",
    )

    assert plan["seat_assignments"][0]["model"] == "gpt-4o"
    assert plan["judge_independent_candidate"] is True


def test_local_models_remain_ineligible(monkeypatch):
    monkeypatch.setenv("FUSIONDESK_LOCAL_MODEL_URL", "http://127.0.0.1:9999")
    qwen = registry_entry("qwen-local")

    assert effective_health(qwen) == "offline"
    assert eligible(qwen, experimental_override=True) is False
    assert resolve_executable_model("qwen-local", experimental_override=True) is None
