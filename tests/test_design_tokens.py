import json

from fusiondesk.core.design_tokens import DesignTokenValidator


def paths(tmp_path, payload):
    token = tmp_path / "tokens.json"
    token.write_text(json.dumps(payload))
    token_css = tmp_path / "tokens.css"
    token_css.write_text(":root { --fusion-color-bg-base: #020712; }")
    app_css = tmp_path / "app.css"
    app_css.write_text("body { color: var(--fusion-color-bg-base); }")
    return token, token_css, app_css


def test_real_token_schema_and_contrast_pass():
    result = DesignTokenValidator().validate()
    assert result.state == "PASSED"
    assert result.token_count > 40
    assert all(item["passed"] for item in result.contrast_results)


def test_missing_token_group_is_rejected(tmp_path):
    token, token_css, app_css = paths(tmp_path, {"version": 1})
    result = DesignTokenValidator(token_path=token, token_css_path=token_css, app_css_path=app_css).validate()
    assert result.state == "FAILED"
    assert "TOKEN_GROUP_MISSING" in {item.code for item in result.issues}


def test_invalid_color_value_is_rejected(tmp_path):
    payload = json.loads(DesignTokenValidator().token_path.read_text())
    payload["colors"]["bg_base"] = "not-a-color"
    token, token_css, app_css = paths(tmp_path, payload)
    result = DesignTokenValidator(token_path=token, token_css_path=token_css, app_css_path=app_css).validate()
    assert "TOKEN_COLOR_INVALID" in {item.code for item in result.issues}


def test_unknown_css_reference_is_rejected(tmp_path):
    payload = json.loads(DesignTokenValidator().token_path.read_text())
    token, token_css, app_css = paths(tmp_path, payload)
    app_css.write_text("body { color: var(--fusion-does-not-exist); }")
    result = DesignTokenValidator(token_path=token, token_css_path=token_css, app_css_path=app_css).validate()
    assert "CSS_TOKEN_UNKNOWN" in {item.code for item in result.issues}


def test_semantic_states_require_text_labels(tmp_path):
    payload = json.loads(DesignTokenValidator().token_path.read_text())
    payload["semantic_states"]["failure"]["label_required"] = False
    token, token_css, app_css = paths(tmp_path, payload)
    result = DesignTokenValidator(token_path=token, token_css_path=token_css, app_css_path=app_css).validate()
    assert "STATUS_COLOR_ONLY" in {item.code for item in result.issues}


def test_reduced_motion_tokens_and_css_exist():
    payload = json.loads(DesignTokenValidator().token_path.read_text())
    css = DesignTokenValidator().app_css_path.read_text()
    assert payload["reduced_motion"]["duration"] == "0.01ms"
    assert "prefers-reduced-motion: reduce" in css


def test_required_ui_has_no_raw_value_warnings_or_undocumented_exemptions():
    result = DesignTokenValidator().validate()
    assert result.raw_value_count == 0
    assert result.raw_value_exemptions == []
    assert "FORBIDDEN_RAW_VALUE" not in {item.code for item in result.issues}


def test_generated_css_matches_machine_readable_source():
    validator = DesignTokenValidator()
    assert validator.token_css_path.read_text() == validator.generate_css()


def test_raw_value_exemptions_require_reason_and_approved_category(tmp_path):
    payload = json.loads(DesignTokenValidator().token_path.read_text())
    payload["raw_value_exemptions"] = [{"file": "app.css", "value": "#fff"}]
    token, token_css, app_css = paths(tmp_path, payload)
    result = DesignTokenValidator(token_path=token, token_css_path=token_css, app_css_path=app_css).validate()
    assert "RAW_VALUE_EXEMPTION_INVALID" in {item.code for item in result.issues}
