import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_javascript_parses() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed; dashboard syntax check unavailable")

    result = subprocess.run(
        [node, "--check", str(ROOT / "dashboard" / "static" / "app.js")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
