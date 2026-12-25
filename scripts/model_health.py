#!/usr/bin/env python3
"""Qualify FusionDesk models without exposing credentials or changing runtimes."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fusiondesk.core.execution import load_model_registry, model_registry_for_api, probe_model_health
from fusiondesk.core.model_health import connector_configured, effective_health


def load_project_env() -> None:
    path = ROOT / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        if name and name.replace("_", "").isalnum():
            os.environ.setdefault(name, value.strip().strip('"').strip("'"))


def remote_entries() -> list[dict[str, Any]]:
    return [
        item
        for item in load_model_registry().get("models", [])
        if item.get("connector") == "openrouter"
        and str(item.get("status") or "").casefold() not in {"offline", "unsupported"}
        and connector_configured(item)
    ]


def local_status() -> list[dict[str, Any]]:
    rows = []
    for item in load_model_registry().get("models", []):
        if item.get("connector") != "local_mlx":
            continue
        rows.append(
            {
                "profile_id": item.get("profile_id"),
                "provider_model": item.get("provider_model"),
                "provider": item.get("connector"),
                "configured": connector_configured(item),
                "health_state": effective_health(item),
                "eligible": False,
                "setup_required": "Configure FUSIONDESK_LOCAL_MODEL_URL and provide a compatible local adapter; no service was started.",
            }
        )
    rows.append(
        {
            "profile_id": "godmode-local",
            "provider_model": None,
            "provider": None,
            "configured": False,
            "health_state": "unsupported",
            "eligible": False,
            "setup_required": "Add a real execution adapter and exact provider model mapping before qualification.",
        }
    )
    return rows


def run(args: argparse.Namespace) -> tuple[Any, bool]:
    if args.command == "status":
        return model_registry_for_api(), True
    if args.command == "probe":
        result = probe_model_health(args.model, timeout_seconds=args.timeout, state_path=args.health_path)
        return result, bool(result.get("ok"))
    if args.command == "probe-remote":
        results = [
            probe_model_health(
                str(item["provider_model"]),
                timeout_seconds=args.timeout,
                state_path=args.health_path,
            )
            for item in remote_entries()
        ]
        if not results:
            print(
                "No remote models tested. Check OPENROUTER_API_KEY and enabled OpenRouter registry entries.",
                file=sys.stderr,
            )
        return results, bool(results) and all(item.get("ok") for item in results)
    if args.command == "probe-local":
        return local_status(), True
    raise ValueError(f"Unknown command: {args.command}")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--health-path", type=Path, help="Override the persistent qualification file")
    result.add_argument("--timeout", type=float, default=20.0, help="Per-model timeout in seconds")
    subcommands = result.add_subparsers(dest="command", required=True)
    subcommands.add_parser("status", help="Show configuration, health, and eligibility")
    one = subcommands.add_parser("probe", help="Probe one known remote model")
    one.add_argument("model")
    subcommands.add_parser("probe-remote", help="Probe every enabled, configured remote model")
    subcommands.add_parser("probe-local", help="Report local setup state without starting software")
    return result


def main() -> int:
    load_project_env()
    args = parser().parse_args()
    payload, ok = run(args)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

