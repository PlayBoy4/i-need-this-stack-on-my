"""Remote qualification must run at least one real check to succeed."""

import pytest

from scripts import model_health as cli


def test_no_configuration_returns_failure(monkeypatch, capsys):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_project_env", lambda: None)
    monkeypatch.setattr(cli.sys, "argv", ["model_health.py", "probe-remote"])
    monkeypatch.setattr(cli, "probe_model_health", lambda *a, **kw: pytest.fail("unexpected call"))
    assert cli.main() == 1
    captured = capsys.readouterr()
    assert captured.out.strip() == "[]"
    assert "No remote models tested" in captured.err


def test_batch_ignores_disabled_models_and_requires_all_attempts_to_pass(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    entries = [
        {"connector": "openrouter", "provider_model": name, "status": name}
        for name in ["offline", "unsupported", "untested", "healthy"]
    ]
    monkeypatch.setattr(cli, "load_model_registry", lambda: {"models": entries})
    args = cli.parser().parse_args(["probe-remote"])
    calls = []

    def probe(model, **kwargs):
        calls.append(model)
        return {"ok": model == "healthy"}

    monkeypatch.setattr(cli, "probe_model_health", probe)
    assert cli.run(args)[1] is False
    assert calls == ["untested", "healthy"]
    entries.remove(entries[2])
    assert cli.run(args)[1] is True
    entries.pop()
    assert cli.run(args)[1] is False
