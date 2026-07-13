from __future__ import annotations

import time

from fusiondesk.core.validation_state import record_pytest_result_from_session


def pytest_sessionstart(session):
    session.config._fusiondesk_validation_started = time.perf_counter()


def pytest_sessionfinish(session, exitstatus):
    record_pytest_result_from_session(session, exitstatus)
