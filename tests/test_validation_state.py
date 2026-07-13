import json

from fusiondesk.core.reality_context import RealityContextCollector
from fusiondesk.core.validation_state import (
    PYTEST_COMMAND,
    REGISTRY_VALIDATION_COMMAND,
    record_pytest_result_from_session,
    read_validation_state,
    write_validation_result,
)


class FakeInvocationParams:
    def __init__(self, args):
        self.args = args


class FakePluginManager:
    def __init__(self, stats):
        self.stats = stats

    def get_plugin(self, name):
        if name == "terminalreporter":
            return type("FakeTerminalReporter", (), {"stats": self.stats})()
        return None


class FakeConfig:
    def __init__(self, args, stats):
        self.invocation_params = FakeInvocationParams(args)
        self.pluginmanager = FakePluginManager(stats)
        self._fusiondesk_validation_started = 0.0


class FakeSession:
    def __init__(self, args, stats):
        self.config = FakeConfig(args, stats)


def test_successful_validation_record_is_read_as_current(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=12,
        failed_count=0,
        exit_code=0,
        duration_ms=100,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
        timestamp="2026-07-13T00:00:00Z",
    )
    write_validation_result(
        kind="registry_validation",
        status="passed",
        command=REGISTRY_VALIDATION_COMMAND,
        passed_count=1,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
        timestamp="2026-07-13T00:00:01Z",
    )

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")

    assert state["record_status"] == "current"
    assert state["commit_sha"] == "abc123"
    assert state["repository_root"] == str(tmp_path)
    assert state["pytest"]["status"] == "passed"
    assert state["pytest"]["passed_count"] == 12
    assert state["pytest"]["failed_count"] == 0
    assert state["pytest"]["command"] == PYTEST_COMMAND
    assert "reason" not in state["pytest"]
    assert state["registry_validation"]["status"] == "passed"
    assert state["registry_validation"]["command"] == REGISTRY_VALIDATION_COMMAND
    assert state["duration_ms"] == 125.0


def test_failed_validation_overwrites_previous_success(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=10,
        failed_count=0,
        exit_code=0,
        duration_ms=50,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )
    write_validation_result(
        kind="pytest",
        status="failed",
        command=PYTEST_COMMAND,
        passed_count=9,
        failed_count=1,
        exit_code=1,
        duration_ms=60,
        error_summary="tests/test_demo.py failed",
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")

    assert state["pytest"]["status"] == "failed"
    assert state["pytest"]["passed_count"] == 9
    assert state["pytest"]["failed_count"] == 1
    assert state["pytest"]["error_summary"] == "tests/test_demo.py failed"


def test_missing_validation_record_is_unknown(tmp_path):
    state = read_validation_state(root=tmp_path, path=tmp_path / "missing.json", current_sha="abc123")

    assert state["record_status"] == "missing"
    assert state["pytest"]["status"] == "unknown"
    assert state["registry_validation"]["status"] == "unknown"
    assert "No persisted validation record found" in state["pytest"]["reason"]


def test_malformed_validation_record_is_structured_unknown(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    record_path.parent.mkdir(parents=True)
    record_path.write_text("{not-json", encoding="utf-8")

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")

    assert state["record_status"] == "malformed"
    assert state["pytest"]["status"] == "unknown"
    assert "malformed" in state["pytest"]["reason"]


def test_stale_validation_record_is_labeled(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="registry_validation",
        status="passed",
        command=REGISTRY_VALIDATION_COMMAND,
        passed_count=1,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="old-sha",
    )

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="new-sha")

    assert state["record_status"] == "stale"
    assert state["commit_sha"] == "old-sha"
    assert state["current_commit_sha"] == "new-sha"
    assert state["registry_validation"]["stale"] is True


def test_missing_current_sha_does_not_report_current(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=12,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    state = read_validation_state(root=tmp_path, path=record_path)

    assert state["record_status"] == "unknown_current_commit"
    assert state["current_commit_sha"] == ""
    assert "cannot be proven" in state["currentness_reason"]
    assert state["pytest"]["stale"] is None


def test_empty_current_sha_does_not_report_current(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=12,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="")

    assert state["record_status"] == "unknown_current_commit"
    assert state["current_commit_sha"] == ""
    assert state["pytest"]["stale"] is None


def test_validation_record_redacts_secrets(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="failed",
        command=PYTEST_COMMAND,
        passed_count=0,
        failed_count=1,
        exit_code=1,
        duration_ms=25,
        error_summary="OPENROUTER_API_KEY=sk-or-secret-value Authorization: Bearer abc.def.ghi",
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    state = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")
    raw = json.dumps(state)

    assert "sk-or-secret-value" not in raw
    assert "Bearer abc.def.ghi" not in raw
    assert "[REDACTED]" in raw


def test_validation_record_persists_after_reload(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="registry_validation",
        status="passed",
        command=REGISTRY_VALIDATION_COMMAND,
        passed_count=1,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    first_read = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")
    second_read = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")

    assert first_read["registry_validation"] == second_read["registry_validation"]
    assert record_path.exists()


def test_reality_context_reads_persisted_validation_state(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=3,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )

    collector = RealityContextCollector(root=tmp_path, timeout_seconds=0.01)
    context = collector.collect()

    assert context["validation_state"]["record_status"] == "unknown_current_commit"
    assert context["validation_state"]["pytest"]["status"] == "passed"
    assert context["validation_state"]["pytest"]["passed_count"] == 3


def test_targeted_pytest_invocation_does_not_overwrite_full_suite_record(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    write_validation_result(
        kind="pytest",
        status="passed",
        command=PYTEST_COMMAND,
        passed_count=123,
        failed_count=0,
        exit_code=0,
        duration_ms=25,
        root=tmp_path,
        path=record_path,
        commit_sha="abc123",
    )
    session = FakeSession(("tests/test_validation_state.py", "-q"), {"passed": [object()]})

    recorded = record_pytest_result_from_session(session, 0, root=tmp_path, path=record_path)
    state = read_validation_state(root=tmp_path, path=record_path, current_sha="abc123")

    assert recorded is False
    assert state["pytest"]["passed_count"] == 123
    assert state["pytest"]["scope"] == "canonical_full_suite"


def test_canonical_full_suite_pytest_invocation_updates_record(tmp_path):
    record_path = tmp_path / "dashboard" / "runtime" / "validation_state.json"
    session = FakeSession(("tests", "-q"), {"passed": [object(), object()], "failed": []})

    recorded = record_pytest_result_from_session(session, 0, root=tmp_path, path=record_path)
    raw = json.loads(record_path.read_text(encoding="utf-8"))

    assert recorded is True
    assert raw["pytest"]["status"] == "passed"
    assert raw["pytest"]["passed_count"] == 2
    assert raw["pytest"]["failed_count"] == 0
    assert raw["pytest"]["command"] == PYTEST_COMMAND
    assert raw["pytest"]["scope"] == "canonical_full_suite"
