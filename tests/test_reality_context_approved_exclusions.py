import json
import subprocess
import urllib.error

from fusiondesk.core.reality_context import RealityContextCollector


def _completed(args, stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess(args, returncode, stdout, stderr)


def _runner(root, status_short):
    def run(args, **kwargs):
        if args == ["git", "rev-parse", "--show-toplevel"]:
            return _completed(args, str(root))
        if args == ["git", "remote", "get-url", "origin"]:
            return _completed(args, "https://github.com/PlayBoy4/i-need-this-stack-on-my.git")
        if args == ["git", "remote", "-v"]:
            return _completed(args, "origin\thttps://github.com/PlayBoy4/i-need-this-stack-on-my.git (fetch)")
        if args == ["git", "branch", "--show-current"]:
            return _completed(args, "main")
        if args == ["git", "rev-parse", "HEAD"]:
            return _completed(args, "abc123")
        if args == ["git", "status", "--short"]:
            return _completed(args, status_short)
        if args and args[0] == "lsof":
            return _completed(args, "", 1)
        return _completed(args)

    return run


def _urlopen(*args, **kwargs):
    raise urllib.error.URLError("offline in test")


def _write_exclusions(root, payload):
    path = root / "fusiondesk" / "registry" / "approved_exclusions.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _collect(root, status_short):
    return RealityContextCollector(root=root, timeout_seconds=0.01, command_runner=_runner(root, status_short), urlopen=_urlopen).collect()


def test_approved_dirty_submodule_remains_visible_without_becoming_relevant_change(tmp_path):
    (tmp_path / "phone" / "claude-screen-to-phone").mkdir(parents=True)
    source = _write_exclusions(
        tmp_path,
        {
            "approved_exclusions": [
                {
                    "path": "phone/claude-screen-to-phone",
                    "reason": "Phone bridge is excluded from FusionDesk core development.",
                }
            ]
        },
    )

    repository = _collect(tmp_path, " m phone/claude-screen-to-phone")["repository"]

    assert repository["status_short"] == "m phone/claude-screen-to-phone"
    assert repository["status_entries"] == [{"raw": "m phone/claude-screen-to-phone", "status": "m ", "path": "phone/claude-screen-to-phone"}]
    assert repository["relevant_changes"] == []
    assert repository["unapproved_changes"] == []
    assert repository["exclusion_errors"] == []
    assert repository["approved_exclusions"][0]["path"] == "phone/claude-screen-to-phone"
    assert repository["approved_exclusions"][0]["classification"] == "approved_exclusion"
    assert repository["approved_exclusions"][0]["exclusion_source"] == str(source)
    assert repository["approved_exclusions"][0]["exclusion_reason"] == "Phone bridge is excluded from FusionDesk core development."
    assert repository["approved_exclusions"][0]["evidence"] == {
        "path_exists": True,
        "repository_relative_path": True,
        "git_status_matches_path": True,
    }


def test_unapproved_dirty_path_remains_relevant_change(tmp_path):
    (tmp_path / "fusiondesk" / "core").mkdir(parents=True)
    (tmp_path / "fusiondesk" / "core" / "demo.py").write_text("demo", encoding="utf-8")
    _write_exclusions(tmp_path, {"approved_exclusions": []})

    repository = _collect(tmp_path, " M fusiondesk/core/demo.py")["repository"]

    assert repository["approved_exclusions"] == []
    assert repository["relevant_changes"][0]["path"] == "fusiondesk/core/demo.py"
    assert repository["unapproved_changes"][0]["classification"] == "unapproved_change"


def test_missing_exclusion_file_does_not_approve_dirty_path(tmp_path):
    (tmp_path / "phone" / "claude-screen-to-phone").mkdir(parents=True)

    repository = _collect(tmp_path, " m phone/claude-screen-to-phone")["repository"]

    assert repository["approved_exclusions"] == []
    assert repository["relevant_changes"][0]["path"] == "phone/claude-screen-to-phone"
    assert repository["exclusion_errors"][0]["error_type"] == "missing"


def test_malformed_exclusion_file_does_not_approve_dirty_path(tmp_path):
    (tmp_path / "phone" / "claude-screen-to-phone").mkdir(parents=True)
    _write_exclusions(tmp_path, "{not-json")

    repository = _collect(tmp_path, " m phone/claude-screen-to-phone")["repository"]

    assert repository["approved_exclusions"] == []
    assert repository["relevant_changes"][0]["path"] == "phone/claude-screen-to-phone"
    assert repository["exclusion_errors"][0]["error_type"] == "malformed"


def test_path_escaping_repository_is_rejected(tmp_path):
    _write_exclusions(
        tmp_path,
        {
            "approved_exclusions": [
                {
                    "path": "../outside",
                    "reason": "invalid",
                }
            ]
        },
    )

    repository = _collect(tmp_path, " M fusiondesk/core/demo.py")["repository"]

    assert repository["approved_exclusions"] == []
    assert repository["relevant_changes"][0]["path"] == "fusiondesk/core/demo.py"
    assert repository["exclusion_errors"][0]["error_type"] == "path_escape"


def test_clean_repository_reports_empty_change_buckets(tmp_path):
    _write_exclusions(tmp_path, {"approved_exclusions": []})

    repository = _collect(tmp_path, "")["repository"]

    assert repository["status_short"] == ""
    assert repository["status_entries"] == []
    assert repository["approved_exclusions"] == []
    assert repository["relevant_changes"] == []
    assert repository["unapproved_changes"] == []


def test_existing_reality_context_repo_fields_remain_available(tmp_path):
    _write_exclusions(tmp_path, {"approved_exclusions": []})

    repository = _collect(tmp_path, "?? fusiondesk/core/new.py")["repository"]

    assert repository["repo_root"] == str(tmp_path)
    assert repository["origin"] == "https://github.com/PlayBoy4/i-need-this-stack-on-my.git"
    assert repository["branch"] == "main"
    assert repository["head"] == "abc123"
    assert repository["status_short"] == "?? fusiondesk/core/new.py"
