from __future__ import annotations

import json

from fusiondesk.core.execution import (
    ExecutionEngine,
    load_model_registry,
    probe_model_health,
    resolve_executable_model,
    validate_model_plan,
)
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
    last_actual_model = "openai/gpt-5.6-luna-provider-normalized"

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
    assert registry_entry("gpt-4o-mini")["provider_model"] == "openai/gpt-4o-mini"
    assert registry_entry("gpt-5.6-luna")["provider_model"] == "openai/gpt-5.6-luna"
    assert registry_entry("gpt-5.6-terra")["provider_model"] == "openai/gpt-5.6-terra"
    assert registry_entry("gpt-5.6-sol")["provider_model"] == "openai/gpt-5.6-sol"
    assert all(item["profile_id"] != "gpt-4o" for item in load_model_registry()["models"])
    assert resolve_executable_model("gpt-4.1") is None
    assert resolve_executable_model("gpt-4.1-mini") is None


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
            "requested_model": "gpt-5.6-luna",
            "preferred_models": ["gpt-5.6-luna"],
            "strict_preferred_models": True,
        },
    )

    truth = result["execution"]
    assert truth["selected_model"] == "openai/gpt-5.6-luna"
    assert truth["actual_model"] == "openai/gpt-5.6-luna-provider-normalized"
    assert truth["fallback_used"] is False
    assert truth["substitution_type"] == "provider_normalization"
    assert truth["health_state"] == "healthy"


def test_failed_probe_is_unreachable_then_degraded_after_prior_success(tmp_path, monkeypatch):
    path = tmp_path / "health.json"
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-value")
    monkeypatch.setenv("FUSIONDESK_MODEL_HEALTH_PATH", str(path))

    first = probe_model_health("gpt-5.6-terra", connector=FailedProbe("Bearer sk-or-secret-value denied"), state_path=path)
    assert first["state"] == "unreachable"
    assert "secret-value" not in json.dumps(first)

    probe_model_health("gpt-5.6-terra", connector=SuccessfulProbe(), state_path=path)
    degraded = probe_model_health("gpt-5.6-terra", connector=FailedProbe("HTTP 503"), state_path=path)
    assert degraded["state"] == "degraded"
    assert resolve_executable_model("gpt-5.6-terra") is None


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
                    "anthropic/claude-sonnet-5": {"state": "healthy"},
                    "openai/gpt-5.6-sol": {"state": "healthy"},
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
        "gpt-5.6-sol",
        worker_model="anthropic/claude-sonnet-5",
    )

    assert plan["seat_assignments"][0]["model"] == "gpt-5.6-sol"
    assert plan["judge_independent_candidate"] is True


def test_experimental_canaries_require_explicit_override(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    assert resolve_executable_model("gemini-3.6-flash") is None
    assert resolve_executable_model("kimi-k3") is None
    assert resolve_executable_model("gemini-3.6-flash", experimental_override=True) == "google/gemini-3.6-flash"
    assert resolve_executable_model("kimi-k3", experimental_override=True) == "moonshotai/kimi-k3"


def test_inactive_assignment_fails_model_preflight(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    result = validate_model_plan(
        {
            "connectors": ["openrouter"],
            "seat_assignments": [{"seat": "judge", "model": "claude-fable-5"}],
        }
    )

    assert result["ok"] is False
    assert result["failures"][0]["code"] == "MODEL_NOT_ELIGIBLE"
    assert result["failures"][0]["health_state"] == "offline"


def test_absent_assignment_fails_model_preflight():
    result = validate_model_plan(
        {
            "connectors": ["openrouter"],
            "seat_assignments": [{"seat": "builder", "model": "not-a-real-model"}],
        }
    )

    assert result["ok"] is False
    assert result["failures"][0]["code"] == "MODEL_NOT_REGISTERED"


def test_local_models_remain_ineligible(monkeypatch):
    monkeypatch.setenv("FUSIONDESK_LOCAL_MODEL_URL", "http://127.0.0.1:9999")
    qwen = registry_entry("qwen-local")

    assert effective_health(qwen) == "offline"
    assert eligible(qwen, experimental_override=True) is False
    assert resolve_executable_model("qwen-local", experimental_override=True) is None
