"""Machine-readable FusionDesk design-token validation."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TOKEN_PATH = ROOT / "dashboard" / "static" / "design-tokens.json"
DEFAULT_TOKEN_CSS_PATH = ROOT / "dashboard" / "static" / "design-tokens.css"
DEFAULT_APP_CSS_PATH = ROOT / "dashboard" / "static" / "styles.css"

REQUIRED_GROUPS = {
    "colors",
    "semantic_states",
    "surfaces",
    "text",
    "spacing",
    "radii",
    "borders",
    "elevation",
    "glow",
    "layout",
    "typography",
    "motion",
    "reduced_motion",
    "breakpoints",
    "touch",
    "focus",
    "contrast_pairs",
}
COLOR_RE = re.compile(r"^(#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})|rgba?\([^)]+\)|\{[a-z0-9_.-]+\})$")
LENGTH_RE = re.compile(r"^-?\d+(?:\.\d+)?(?:px|rem|em|ms|s|vh|vw|%)$")
CSS_VAR_RE = re.compile(r"var\((--[a-z0-9-]+)")
CSS_DECL_RE = re.compile(r"(--[a-z0-9-]+)\s*:")
RAW_COLOR_RE = re.compile(r"(?<![-\w])(#[0-9a-fA-F]{3,8}|rgba?\([^)]+\))")
TOKEN_REFERENCE_RE = re.compile(r"\{([a-z0-9_.-]+)\}")
ALLOWED_EXEMPTION_CATEGORIES = {
    "intrinsic_geometry",
    "svg_coordinate",
    "mathematical_transform",
    "browser_normalization",
    "fixture_dimension",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class DesignValidationIssue:
    code: str
    message: str
    path: str
    severity: str = "FAILED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "path": self.path,
            "severity": self.severity,
        }


@dataclass
class DesignTokenValidation:
    state: str
    issues: list[DesignValidationIssue] = field(default_factory=list)
    token_count: int = 0
    css_reference_count: int = 0
    raw_value_count: int = 0
    raw_value_exemptions: list[dict[str, Any]] = field(default_factory=list)
    contrast_results: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "issues": [item.to_dict() for item in self.issues],
            "token_count": self.token_count,
            "css_reference_count": self.css_reference_count,
            "raw_value_count": self.raw_value_count,
            "raw_value_exemptions": list(self.raw_value_exemptions),
            "contrast_results": self.contrast_results,
            "events": self.events,
        }


class DesignTokenValidator:
    """Validate the JSON source, generated CSS variables, and app CSS usage."""

    def __init__(
        self,
        *,
        token_path: Path | str = DEFAULT_TOKEN_PATH,
        token_css_path: Path | str = DEFAULT_TOKEN_CSS_PATH,
        app_css_path: Path | str = DEFAULT_APP_CSS_PATH,
    ):
        self.token_path = Path(token_path)
        self.token_css_path = Path(token_css_path)
        self.app_css_path = Path(app_css_path)

    def validate(self) -> DesignTokenValidation:
        events = [self._event(ExecutiveEvent.DESIGN_TOKENS_VALIDATION_STARTED, "Design-token validation started.")]
        issues: list[DesignValidationIssue] = []
        try:
            tokens = json.loads(self.token_path.read_text(encoding="utf-8"))
        except Exception as exc:
            issues.append(DesignValidationIssue("TOKEN_SOURCE_INVALID", str(exc), str(self.token_path)))
            result = DesignTokenValidation("FAILED", issues=issues, events=events)
            result.events.append(self._event(ExecutiveEvent.DESIGN_TOKENS_VALIDATION_COMPLETED, "Design-token validation failed.", state="FAILED"))
            return result

        missing_groups = sorted(REQUIRED_GROUPS - set(tokens))
        issues.extend(
            DesignValidationIssue("TOKEN_GROUP_MISSING", f"Required token group {group!r} is missing.", group)
            for group in missing_groups
        )
        flat = self.flatten(tokens)
        if len(flat) != len(set(flat)):
            issues.append(DesignValidationIssue("TOKEN_NAME_DUPLICATE", "Flattened token names are not unique.", "tokens"))
        issues.extend(self._validate_values(flat))
        issues.extend(self._validate_semantic_states(tokens.get("semantic_states") or {}))
        exemptions = list(tokens.get("raw_value_exemptions") or [])
        issues.extend(self._validate_exemptions(exemptions))

        token_css = self.token_css_path.read_text(encoding="utf-8") if self.token_css_path.exists() else ""
        app_css = self.app_css_path.read_text(encoding="utf-8") if self.app_css_path.exists() else ""
        declared = set(CSS_DECL_RE.findall(token_css + "\n" + app_css))
        references = CSS_VAR_RE.findall(token_css + "\n" + app_css)
        issues.extend(
            DesignValidationIssue("CSS_TOKEN_UNKNOWN", f"CSS references undeclared token {name}.", name)
            for name in sorted(set(references) - declared)
        )
        expected_css = {self.css_name(path) for path in flat if path != "version" and not path.startswith("contrast_pairs.")}
        generated_css = set(CSS_DECL_RE.findall(token_css))
        missing_generated = sorted(
            name for name in expected_css
            if name.startswith(("--fusion-color-", "--fusion-spacing-", "--fusion-radius-", "--fusion-motion-", "--fusion-touch-", "--fusion-focus-"))
            and name not in generated_css
        )
        issues.extend(
            DesignValidationIssue("CSS_TOKEN_NOT_GENERATED", f"Required CSS variable {name} is missing.", name)
            for name in missing_generated
        )

        raw_values, approved_exemptions = self._raw_values(app_css, exemptions)
        issues.extend(
            DesignValidationIssue(
                "FORBIDDEN_RAW_VALUE",
                f"Raw design value {value!r} remains outside the generated token layer.",
                f"{self.app_css_path}:{line}",
                "WARNING",
            )
            for line, value in raw_values
        )
        contrast_results = self.validate_contrast(tokens)
        issues.extend(
            DesignValidationIssue(
                "CONTRAST_FAILED",
                f"Contrast {item['ratio']:.2f}:1 is below {item['minimum']:.2f}:1.",
                f"{item['foreground']} on {item['background']}",
            )
            for item in contrast_results
            if not item["passed"]
        )
        state = "FAILED" if any(item.severity == "FAILED" for item in issues) else "PASSED"
        result = DesignTokenValidation(
            state,
            issues=issues,
            token_count=len(flat),
            css_reference_count=len(references),
            raw_value_count=len(raw_values),
            raw_value_exemptions=approved_exemptions,
            contrast_results=contrast_results,
            events=events,
        )
        result.events.append(
            self._event(
                ExecutiveEvent.DESIGN_TOKENS_VALIDATION_COMPLETED,
                f"Design-token validation completed with {state}.",
                state=state,
                issue_count=len(issues),
            )
        )
        return result

    def generate_css(self, tokens: Mapping[str, Any] | None = None) -> str:
        """Render all scalar visual tokens into one deterministic CSS source."""

        if tokens is None:
            tokens = json.loads(self.token_path.read_text(encoding="utf-8"))
        declarations = []
        for path, value in sorted(self.flatten(tokens).items()):
            if (
                path == "version"
                or path.startswith("contrast_pairs.")
                or path.startswith("raw_value_exemptions.")
                or path.endswith(".label_required")
                or isinstance(value, bool)
            ):
                continue
            declarations.append(f"  {self.css_name(path)}: {self._css_value(value)};")
        return ":root {\n" + "\n".join(declarations) + "\n}\n"

    def write_generated_css(self, tokens: Mapping[str, Any] | None = None) -> str:
        rendered = self.generate_css(tokens)
        self.token_css_path.write_text(rendered, encoding="utf-8")
        return rendered

    @staticmethod
    def flatten(value: Any, prefix: str = "") -> dict[str, Any]:
        output: dict[str, Any] = {}
        if isinstance(value, Mapping):
            for key, item in value.items():
                path = f"{prefix}.{key}" if prefix else str(key)
                output.update(DesignTokenValidator.flatten(item, path))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                output.update(DesignTokenValidator.flatten(item, f"{prefix}.{index}"))
        else:
            output[prefix] = value
        return output

    @staticmethod
    def css_name(path: str) -> str:
        aliases = {
            "touch.minimum_target": "--fusion-touch-minimum",
            "focus.outline": "--fusion-focus-outline",
            "focus.offset": "--fusion-focus-offset",
            "focus.shadow": "--fusion-focus-shadow",
        }
        if path in aliases:
            return aliases[path]
        normalized = path.replace("_", "-").replace(".", "-")
        prefix_aliases = {
            "colors-": "color-",
            "surfaces-": "surface-",
            "radii-": "radius-",
            "borders-": "border-",
            "elevation-": "shadow-",
            "semantic-states-": "semantic-state-",
            "breakpoints-": "breakpoint-",
        }
        for source, target in prefix_aliases.items():
            if normalized.startswith(source):
                normalized = target + normalized[len(source):]
                break
        return "--fusion-" + normalized

    def _validate_values(self, flat: Mapping[str, Any]) -> list[DesignValidationIssue]:
        issues: list[DesignValidationIssue] = []
        for path, value in flat.items():
            if path == "version" or path.startswith("contrast_pairs."):
                continue
            if not isinstance(value, (str, int, float, bool)):
                issues.append(DesignValidationIssue("TOKEN_VALUE_INVALID", "Token value must be scalar.", path))
                continue
            text = str(value)
            if any(part in path for part in ("color", "surface", "foreground", "background")) and not (
                COLOR_RE.match(text) or text in {"transparent", "none"}
            ):
                issues.append(DesignValidationIssue("TOKEN_COLOR_INVALID", f"Invalid color token {text!r}.", path))
            if path.startswith(("spacing.", "radii.", "motion.", "reduced_motion.")) and path not in {
                "motion.ease",
                "motion.ease_in_out",
                "reduced_motion.iteration_count",
                "reduced_motion.scroll_behavior",
            } and not LENGTH_RE.match(text):
                issues.append(DesignValidationIssue("TOKEN_LENGTH_INVALID", f"Invalid length/duration token {text!r}.", path))
        return issues

    @staticmethod
    def _validate_semantic_states(states: Mapping[str, Any]) -> list[DesignValidationIssue]:
        issues = []
        for name, contract in states.items():
            if not isinstance(contract, Mapping) or contract.get("label_required") is not True:
                issues.append(
                    DesignValidationIssue(
                        "STATUS_COLOR_ONLY",
                        f"Semantic state {name!r} must require a textual label.",
                        f"semantic_states.{name}",
                    )
                )
        return issues

    @staticmethod
    def _validate_exemptions(exemptions: list[Any]) -> list[DesignValidationIssue]:
        issues = []
        for index, exemption in enumerate(exemptions):
            path = f"raw_value_exemptions.{index}"
            if not isinstance(exemption, Mapping):
                issues.append(DesignValidationIssue("RAW_VALUE_EXEMPTION_INVALID", "Exemption must be an object.", path))
                continue
            missing = [key for key in ("file", "value", "reason", "category") if not exemption.get(key)]
            if missing:
                issues.append(
                    DesignValidationIssue(
                        "RAW_VALUE_EXEMPTION_INVALID",
                        f"Exemption is missing: {', '.join(missing)}.",
                        path,
                    )
                )
            if exemption.get("category") not in ALLOWED_EXEMPTION_CATEGORIES:
                issues.append(
                    DesignValidationIssue(
                        "RAW_VALUE_EXEMPTION_CATEGORY_INVALID",
                        f"Unsupported exemption category {exemption.get('category')!r}.",
                        path,
                    )
                )
        return issues

    def _raw_values(
        self,
        css: str,
        exemptions: list[Mapping[str, Any]],
    ) -> tuple[list[tuple[int, str]], list[dict[str, Any]]]:
        output = []
        approved: list[dict[str, Any]] = []
        source_name = self.app_css_path.name
        for line_number, line in enumerate(css.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("--") or "var(" in stripped:
                continue
            for match in RAW_COLOR_RE.finditer(line):
                value = match.group(1)
                exemption = next(
                    (
                        item for item in exemptions
                        if str(item.get("file") or "") in {source_name, str(self.app_css_path)}
                        and str(item.get("value") or "") == value
                        and (item.get("line") is None or int(item["line"]) == line_number)
                    ),
                    None,
                )
                if exemption:
                    approved.append({**dict(exemption), "line": line_number})
                else:
                    output.append((line_number, value))
        return output, approved

    def _css_value(self, value: Any) -> str:
        return TOKEN_REFERENCE_RE.sub(
            lambda match: f"var({self.css_name(match.group(1))})",
            str(value),
        )

    def validate_contrast(self, tokens: Mapping[str, Any]) -> list[dict[str, Any]]:
        flat = self.flatten(tokens)
        output = []
        for pair in tokens.get("contrast_pairs") or []:
            foreground = str(pair.get("foreground") or "")
            background = str(pair.get("background") or "")
            minimum = float(pair.get("minimum") or 4.5)
            fg = self._resolve_color(foreground, flat)
            bg = self._resolve_color(background, flat)
            ratio = self.contrast_ratio(fg, bg) if fg and bg else 0.0
            output.append(
                {
                    "foreground": foreground,
                    "background": background,
                    "minimum": minimum,
                    "ratio": ratio,
                    "passed": ratio >= minimum,
                }
            )
        return output

    @staticmethod
    def _resolve_color(path: str, flat: Mapping[str, Any]) -> str | None:
        value = flat.get(path)
        seen = set()
        while isinstance(value, str) and value.startswith("{") and value.endswith("}"):
            target = value[1:-1]
            if target in seen:
                return None
            seen.add(target)
            value = flat.get(target)
        return str(value) if isinstance(value, str) and value.startswith("#") else None

    @staticmethod
    def contrast_ratio(foreground: str, background: str) -> float:
        def luminance(color: str) -> float:
            values = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
            linear = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        first, second = luminance(foreground), luminance(background)
        return (max(first, second) + 0.05) / (min(first, second) + 0.05)

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **metadata}


__all__ = ["DesignTokenValidation", "DesignTokenValidator", "DesignValidationIssue"]
