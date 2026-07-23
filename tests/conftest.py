from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from fusiondesk.core.validation_state import record_pytest_result_from_session


TEST_HEALTH_PATH = Path(f"/tmp/fusiondesk-test-model-health-{os.getpid()}.json")
HEALTHY_TEST_MODELS = (
    "anthropic/claude-sonnet-5",
    "anthropic/claude-opus-4.8",
    "openai/gpt-4o-mini",
    "openai/gpt-5.6-luna",
    "openai/gpt-5.6-terra",
    "openai/gpt-5.6-sol",
    "google/gemini-2.5-flash",
    "google/gemini-3.6-flash",
    "deepseek/deepseek-v4-flash",
    "moonshotai/kimi-k3",
)


def pytest_configure(config):
    os.environ.setdefault("OPENROUTER_API_KEY", "sk-or-test-qualification")
    os.environ.setdefault("FUSIONDESK_MODEL_HEALTH_PATH", str(TEST_HEALTH_PATH))
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    payload = {
        "version": 1,
        "updated_at": now,
        "models": {
            model: {
                "state": "healthy",
                "configured": True,
                "requested_model": model,
                "normalized_model": model,
                "selected_model": model,
                "actual_model": model,
                "provider": "openrouter",
                "latency_ms": 1,
                "ok": True,
                "failure_reason": "",
                "probed_at": now,
            }
            for model in HEALTHY_TEST_MODELS
        },
    }
    TEST_HEALTH_PATH.write_text(json.dumps(payload), encoding="utf-8")


def pytest_sessionstart(session):
    session.config._fusiondesk_validation_started = time.perf_counter()


def pytest_sessionfinish(session, exitstatus):
    record_pytest_result_from_session(session, exitstatus)
    TEST_HEALTH_PATH.unlink(missing_ok=True)
