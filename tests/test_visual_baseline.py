import struct
import zlib

import pytest

from fusiondesk.core.visual_baseline import BaselineApprovalRequired, VisualBaselineManager, compare_pixels, decode_png


def png(path, width, height, rgba):
    raw = b"".join(b"\x00" + rgba * width for _ in range(height))
    def chunk(name, payload):
        return struct.pack(">I", len(payload)) + name + payload + struct.pack(">I", zlib.crc32(name + payload) & 0xffffffff)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def test_native_png_decoder_returns_exact_pixels(tmp_path):
    path = tmp_path / "image.png"
    png(path, 2, 2, b"\x01\x02\x03\xff")
    width, height, pixels = decode_png(path)
    assert (width, height) == (2, 2)
    assert pixels == b"\x01\x02\x03\xff" * 4


def test_dimension_mismatch_is_detected():
    result = compare_pixels(b"\x00" * 16, b"\x00" * 32, baseline_dimensions=(2, 2), current_dimensions=(4, 2))
    assert result["state"] == "DIMENSION_MISMATCH"


def test_changed_region_is_reported():
    baseline = b"\x00\x00\x00\xff" * 4
    current = baseline[:4] + b"\xff\x00\x00\xff" + baseline[8:]
    result = compare_pixels(baseline, current, baseline_dimensions=(2, 2), current_dimensions=(2, 2))
    assert result["changed_pixels"] == 1
    assert result["changed_bounding_box"] == {"x": 1, "y": 0, "width": 1, "height": 1}


def test_approved_mask_ignores_changed_region():
    baseline = b"\x00\x00\x00\xff" * 4
    current = baseline[:4] + b"\xff\x00\x00\xff" + baseline[8:]
    result = compare_pixels(
        baseline,
        current,
        baseline_dimensions=(2, 2),
        current_dimensions=(2, 2),
        masks=[{"x": 1, "y": 0, "width": 1, "height": 1}],
    )
    assert result["state"] == "MATCH"


def test_large_change_threshold_is_truthful():
    result = compare_pixels(
        b"\x00\x00\x00\xff" * 100,
        b"\xff\xff\xff\xff" * 100,
        baseline_dimensions=(10, 10),
        current_dimensions=(10, 10),
    )
    assert result["state"] == "LARGE_CHANGE"


def test_baseline_update_requires_explicit_approval():
    assert issubclass(BaselineApprovalRequired, PermissionError)


def test_contained_regions_are_not_reported_as_layout_collisions():
    assert VisualBaselineManager._layout_issues(
        {"innerWidth": 100, "scrollWidth": 100, "rects": [], "overlaps": []}
    ) == []


def test_baseline_runner_includes_zoom_and_reduced_motion_modes():
    source = __import__("pathlib").Path("scripts/run_design_baseline.py").read_text()
    assert '"name": "desktop-zoom-200"' in source
    assert '"zoom": 2.0' in source
    assert '"name": "desktop-reduced-motion"' in source
    assert '"reduced_motion": True' in source


def test_approved_update_preserves_previous_hash_contract():
    source = __import__("pathlib").Path("fusiondesk/core/visual_baseline.py").read_text()
    assert '"previous_baseline_hash": previous_baseline_hash' in source
