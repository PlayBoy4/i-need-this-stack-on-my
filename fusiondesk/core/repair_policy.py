"""Repair policy for BugReady diagnostics."""

from __future__ import annotations

from typing import Literal


RepairLevel = Literal["safe_auto", "approval_required", "forbidden"]

SAFE_AUTO_ACTIONS = {
    "retry_request",
    "restart_registered_process",
    "switch_model_fallback",
    "rerun_health_check",
    "rerun_targeted_tests",
}

APPROVAL_REQUIRED_ACTIONS = {
    "install_package",
    "restart_unregistered_process",
    "modify_runtime_config",
}

FORBIDDEN_ACTIONS = {
    "edit_application_source",
    "delete_files",
    "modify_secrets",
    "change_database_data",
    "force_git_action",
    "alter_trademaster_strategy_logic",
}


def repair_level_for_action(action: str | None) -> RepairLevel:
    normalized = str(action or "").strip().casefold()
    if normalized in SAFE_AUTO_ACTIONS:
        return "safe_auto"
    if normalized in APPROVAL_REQUIRED_ACTIONS:
        return "approval_required"
    if normalized in FORBIDDEN_ACTIONS:
        return "forbidden"
    return "approval_required"


def is_safe_auto(action: str | None) -> bool:
    return repair_level_for_action(action) == "safe_auto"
