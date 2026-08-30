#!/usr/bin/env python3
"""Portable FusionDesk capability diagnostics.

Exit status is non-zero only when a required runtime prerequisite is missing.
Optional integrations are reported as unavailable with remediation instead of
preventing dashboard startup.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(label: str, ok: bool, detail: str) -> bool:
    print(f"[{ 'OK' if ok else '!!' }] {label}: {detail}")
    return ok


def main() -> int:
    print("FusionDesk environment doctor")
    required_ok = True
    required_ok &= check("Python", sys.version_info >= (3, 12), f"{sys.version.split()[0]} (requires 3.12+)")
    required_ok &= check("Dashboard", (ROOT / "dashboard" / "server.py").is_file(), "dashboard/server.py present")
    required_ok &= check("Static assets", (ROOT / "dashboard" / "static" / "index.html").is_file(), "dashboard/static/index.html present")
    for package in ("dotenv",):
        required_ok &= check(f"Import {package}", importlib.util.find_spec(package) is not None, "installed" if importlib.util.find_spec(package) else "pip install -r requirements.txt")
    browsers = [os.environ.get("FUSIONDESK_BROWSER"), shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("msedge"), shutil.which("chrome")]
    browser = next((item for item in browsers if item), None)
    check("Browser", bool(browser), browser or "optional; install Chromium/Chrome or set FUSIONDESK_BROWSER")
    for command in ("git", "node"):
        check(f"Command {command}", shutil.which(command) is not None, shutil.which(command) or "optional for coding/JS tasks")
    check("Writable runtime", os.access(ROOT / "dashboard", os.W_OK), str(ROOT / "dashboard"))
    check("Model credential", bool(os.environ.get("OPENROUTER_API_KEY")), "configured" if os.environ.get("OPENROUTER_API_KEY") else "optional; set OPENROUTER_API_KEY for remote models")
    print("Remediation: run `.venv/bin/python -m pip install -r requirements-dev.txt` for tests.")
    return 0 if required_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
