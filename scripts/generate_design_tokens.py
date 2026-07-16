#!/usr/bin/env python3
"""Generate FusionDesk token CSS and optionally migrate raw app colors."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fusiondesk.core.design_tokens import DesignTokenValidator, RAW_COLOR_RE


def canonical_color(value: str) -> str:
    if value.startswith("#"):
        return value.casefold()
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    function = "rgba" if value.casefold().startswith("rgba") else "rgb"
    return f"{function}({', '.join(numbers)})"


def token_key(value: str) -> str:
    canonical = canonical_color(value)
    return re.sub(r"[^a-z0-9]+", "_", canonical.casefold()).strip("_")


def migrate_raw_colors(validator: DesignTokenValidator, tokens: dict) -> int:
    css = validator.app_css_path.read_text(encoding="utf-8")
    flat = validator.flatten(tokens)
    known = {
        canonical_color(str(value)): validator.css_name(path)
        for path, value in flat.items()
        if isinstance(value, str) and RAW_COLOR_RE.fullmatch(value)
    }
    palette = tokens.setdefault("colors_alpha", {})
    replacements: dict[str, str] = {}
    for match in RAW_COLOR_RE.finditer(css):
        raw = match.group(1)
        canonical = canonical_color(raw)
        variable = known.get(canonical)
        if variable is None:
            key = token_key(canonical)
            palette[key] = canonical
            variable = validator.css_name(f"colors_alpha.{key}")
            known[canonical] = variable
        replacements[raw] = f"var({variable})"
    for raw in sorted(replacements, key=len, reverse=True):
        css = css.replace(raw, replacements[raw])
    validator.app_css_path.write_text(css, encoding="utf-8")
    return len(replacements)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--migrate-raw-colors", action="store_true")
    args = parser.parse_args()

    validator = DesignTokenValidator()
    tokens = json.loads(validator.token_path.read_text(encoding="utf-8"))
    tokens.setdefault("raw_value_exemptions", [])
    migrated = migrate_raw_colors(validator, tokens) if args.migrate_raw_colors else 0
    validator.token_path.write_text(json.dumps(tokens, indent=2) + "\n", encoding="utf-8")
    validator.write_generated_css(tokens)
    result = validator.validate()
    print(
        json.dumps(
            {
                "state": result.state,
                "migrated_values": migrated,
                "raw_value_count": result.raw_value_count,
                "exemptions": result.raw_value_exemptions,
            },
            indent=2,
        )
    )
    return 0 if result.state == "PASSED" and result.raw_value_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
