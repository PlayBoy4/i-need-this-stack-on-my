"""BrowserRuntime screenshot baselines with exact native PNG comparison."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import hashlib
import json
import shutil
import struct
import zlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .browser_runtime import BrowserAction, BrowserActionType, BrowserRuntime


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASELINE_DIR = ROOT / "dashboard" / "visual-baselines"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class VisualBaselineRecord:
    name: str
    viewport: Mapping[str, int]
    page_state: str
    qa_mode: Mapping[str, Any]
    screenshot_path: str
    screenshot_hash: str
    baseline_reference: str | None
    current_reference: str
    pixel_dimensions: Mapping[str, int]
    deterministic_region_masks: Sequence[Mapping[str, int]]
    diff_result: Mapping[str, Any]
    changed_region_summary: Mapping[str, Any]
    approval_status: str
    captured_at: str
    layout_issues: Sequence[Mapping[str, Any]] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["viewport"] = dict(self.viewport)
        payload["qa_mode"] = dict(self.qa_mode)
        payload["pixel_dimensions"] = dict(self.pixel_dimensions)
        payload["deterministic_region_masks"] = [dict(item) for item in self.deterministic_region_masks]
        payload["diff_result"] = dict(self.diff_result)
        payload["changed_region_summary"] = dict(self.changed_region_summary)
        payload["layout_issues"] = [dict(item) for item in self.layout_issues]
        return payload


class BaselineApprovalRequired(PermissionError):
    pass


class VisualBaselineManager:
    def __init__(self, *, root: Path | str = ROOT, baseline_dir: Path | str = DEFAULT_BASELINE_DIR):
        self.root = Path(root).resolve()
        self.baseline_dir = Path(baseline_dir)

    def capture(
        self,
        *,
        name: str,
        url: str,
        viewport: Mapping[str, int],
        page_state: str,
        approve_baseline_update: bool = False,
        masks: Sequence[Mapping[str, int]] = (),
        browser_runtime: BrowserRuntime | None = None,
        zoom: float = 1.0,
        reduced_motion: bool = False,
    ) -> VisualBaselineRecord:
        safe_name = self._safe_name(name)
        events = [
            self._event(ExecutiveEvent.DESIGN_BASELINE_CAPTURE_STARTED, f"Capturing visual baseline {safe_name}.", name=safe_name)
        ]
        runtime = browser_runtime or BrowserRuntime(root=self.root)
        mission_id = f"design-baseline-{safe_name}"
        created = runtime.execute(
            BrowserAction(f"{safe_name}-session", "", BrowserActionType.SESSION_CREATE, timeout_seconds=10),
            mission_id=mission_id,
        )
        session_id = str((created.evidence.get("session") or {}).get("session_id") or "")
        if not session_id:
            raise RuntimeError(created.failure_reason or "BrowserRuntime session creation failed.")
        try:
            runtime.set_viewport(
                session_id,
                mission_id=mission_id,
                width=int(viewport["width"]),
                height=int(viewport["height"]),
                mobile=int(viewport["width"]) < 700,
            )
            if reduced_motion:
                runtime.set_reduced_motion(session_id, mission_id=mission_id, enabled=True)
            navigated = runtime.execute(
                BrowserAction(
                    f"{safe_name}-navigate",
                    session_id,
                    BrowserActionType.NAVIGATE,
                    target={"allow_loopback": True},
                    value=url,
                    timeout_seconds=10,
                ),
                mission_id=mission_id,
            )
            if not navigated.after_observation:
                raise RuntimeError(navigated.failure_reason or "Baseline navigation failed.")
            if zoom != 1.0:
                runtime.set_page_zoom(session_id, mission_id=mission_id, zoom=zoom)
            metrics = runtime.evaluate_readonly(
                session_id,
                mission_id=mission_id,
                expression=r"""(() => {
                  const key=[...document.querySelectorAll('header,main,aside,.panel,#executiveForm,#missionStream')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0;});
                  const rects=key.map((e,i)=>{const r=e.getBoundingClientRect();return {key:e.id||e.className||e.tagName,index:i,x:r.x,y:r.y,width:r.width,height:r.height,right:r.right,bottom:r.bottom,scrollWidth:e.scrollWidth,clientWidth:e.clientWidth,scrollHeight:e.scrollHeight,clientHeight:e.clientHeight};});
                  const overlaps=[];
                  for(let i=0;i<rects.length;i++) for(let j=i+1;j<rects.length;j++){if(key[i].contains(key[j])||key[j].contains(key[i])) continue;const a=rects[i],b=rects[j];const area=Math.max(0,Math.min(a.right,b.right)-Math.max(a.x,b.x))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.y,b.y));if(area>64&&!String(a.key).includes('panel')&&!String(b.key).includes('panel')) overlaps.push({first:a.key,second:b.key,area});}
                  const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)').matches;
                  const presence=document.querySelector('.presence-orb,.presence-line,.presence-core,.reactor span,.orbital span');
                  const motionStyle=presence?getComputedStyle(presence):null;
                  return {innerWidth:window.innerWidth,scrollWidth:document.documentElement.scrollWidth,rects,overlaps,reducedMotion,animationName:motionStyle?.animationName||'none',transitionDuration:motionStyle?.transitionDuration||'0s'};
                })()""",
            )
            screenshot = runtime.execute(
                BrowserAction(f"{safe_name}-screenshot", session_id, BrowserActionType.SCREENSHOT),
                mission_id=mission_id,
            )
            source_path = Path(str(screenshot.evidence.get("screenshot_path") or ""))
            if not source_path.exists():
                raise RuntimeError("BrowserRuntime did not persist the screenshot.")
            current_dir = self.baseline_dir / "current"
            current_dir.mkdir(parents=True, exist_ok=True)
            current_path = current_dir / f"{safe_name}.png"
            shutil.copy2(source_path, current_path)
            current_hash = self._sha256(current_path)
            width, height, current_pixels = decode_png(current_path)
            baseline_path = self.baseline_dir / "approved" / f"{safe_name}.png"
            metadata_path = self.baseline_dir / "approved" / f"{safe_name}.json"
            baseline_path.parent.mkdir(parents=True, exist_ok=True)
            if not baseline_path.exists():
                if not approve_baseline_update:
                    raise BaselineApprovalRequired(f"Baseline {safe_name} does not exist and requires explicit approval.")
                shutil.copy2(current_path, baseline_path)
                baseline_hash = current_hash
                previous_baseline_hash = None
                diff = self._empty_diff(width, height)
                changed_diff = dict(diff)
                approval_status = "APPROVED_INITIAL_BASELINE"
            else:
                baseline_hash = self._sha256(baseline_path)
                previous_baseline_hash = baseline_hash
                base_width, base_height, baseline_pixels = decode_png(baseline_path)
                diff = compare_pixels(
                    baseline_pixels,
                    current_pixels,
                    baseline_dimensions=(base_width, base_height),
                    current_dimensions=(width, height),
                    masks=masks,
                )
                approval_status = "UNCHANGED" if diff["state"] == "MATCH" else "REVIEW_REQUIRED"
                changed_diff = dict(diff)
                if approve_baseline_update and diff["state"] != "MATCH":
                    self._append_approval_history(
                        {
                            "name": safe_name,
                            "approved_at": utc_now(),
                            "previous_baseline_hash": previous_baseline_hash,
                            "approved_hash": current_hash,
                            "change": changed_diff,
                            "qa_mode": {"zoom": float(zoom), "reduced_motion": bool(reduced_motion)},
                            "reason": "Explicitly approved design-baseline remediation.",
                        }
                    )
                    shutil.copy2(current_path, baseline_path)
                    baseline_hash = current_hash
                    approval_status = "APPROVED_UPDATE"
                    diff = {
                        **self._empty_diff(width, height),
                        "approved_change": changed_diff,
                    }
                else:
                    changed_diff = dict(diff)
            layout_issues = self._layout_issues(metrics)
            record = VisualBaselineRecord(
                name=safe_name,
                viewport={"width": int(viewport["width"]), "height": int(viewport["height"])},
                page_state=page_state,
                qa_mode={"zoom": float(zoom), "reduced_motion": bool(reduced_motion)},
                screenshot_path=str(current_path),
                screenshot_hash=current_hash,
                baseline_reference=str(baseline_path),
                current_reference=str(current_path),
                pixel_dimensions={"width": width, "height": height},
                deterministic_region_masks=tuple(dict(item) for item in masks),
                diff_result={
                    **diff,
                    "baseline_hash": baseline_hash,
                    "previous_baseline_hash": previous_baseline_hash,
                    "current_hash": current_hash,
                },
                changed_region_summary={
                    "bounding_box": changed_diff.get("changed_bounding_box"),
                    "changed_pixels": changed_diff.get("changed_pixels"),
                    "changed_ratio": changed_diff.get("changed_ratio"),
                },
                approval_status=approval_status,
                captured_at=utc_now(),
                layout_issues=layout_issues,
            )
            metadata_path.write_text(json.dumps(record.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
            events.append(
                self._event(
                    ExecutiveEvent.DESIGN_BASELINE_CAPTURE_COMPLETED,
                    f"Captured visual baseline {safe_name}.",
                    name=safe_name,
                    screenshot_hash=current_hash,
                )
            )
            events.append(
                self._event(
                    ExecutiveEvent.DESIGN_VISUAL_DIFF_COMPLETED,
                    f"Visual comparison for {safe_name} is {diff['state']}.",
                    name=safe_name,
                    state=diff["state"],
                )
            )
            record.diff_result = {**record.diff_result, "events": events}
            return record
        finally:
            try:
                runtime.execute(
                    BrowserAction(f"{safe_name}-close", session_id, BrowserActionType.SESSION_CLOSE),
                    mission_id=mission_id,
                )
            except Exception:
                pass

    @staticmethod
    def _layout_issues(metrics: Mapping[str, Any]) -> list[dict[str, Any]]:
        issues = []
        if float(metrics.get("scrollWidth") or 0) > float(metrics.get("innerWidth") or 0) + 1:
            issues.append({"code": "HORIZONTAL_OVERFLOW", "scroll_width": metrics.get("scrollWidth"), "viewport": metrics.get("innerWidth")})
        for rect in metrics.get("rects") or []:
            if float(rect.get("scrollWidth") or 0) > float(rect.get("clientWidth") or 0) + 1:
                issues.append({"code": "CLIPPED_HORIZONTAL_CONTENT", "region": rect.get("key")})
        for overlap in metrics.get("overlaps") or []:
            issues.append({"code": "KEY_REGION_OVERLAP", **dict(overlap)})
        return issues

    @staticmethod
    def _empty_diff(width: int, height: int) -> dict[str, Any]:
        return {
            "state": "MATCH",
            "dimensions_match": True,
            "baseline_dimensions": {"width": width, "height": height},
            "current_dimensions": {"width": width, "height": height},
            "changed_pixels": 0,
            "compared_pixels": width * height,
            "changed_ratio": 0.0,
            "changed_bounding_box": None,
            "comparison_method": "exact_rgba_pixel_diff",
        }

    @staticmethod
    def _safe_name(value: str) -> str:
        name = "".join(character if character.isalnum() or character in {"-", "_"} else "-" for character in value.strip().casefold())
        return name.strip("-") or "baseline"

    def _append_approval_history(self, record: Mapping[str, Any]) -> None:
        path = self.baseline_dir / "approval-history.json"
        history = []
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                history = list(loaded if isinstance(loaded, list) else [])
            except (OSError, json.JSONDecodeError):
                history = []
        history.append(dict(record))
        path.write_text(json.dumps(history, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    @staticmethod
    def _sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **metadata: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **metadata}


def decode_png(path: Path | str) -> tuple[int, int, bytes]:
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Screenshot is not a PNG file.")
    offset = 8
    width = height = color_type = bit_depth = interlace = None
    compressed = bytearray()
    while offset < len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        chunk_type = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        offset += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", payload)
        elif chunk_type == b"IDAT":
            compressed.extend(payload)
        elif chunk_type == b"IEND":
            break
    if bit_depth != 8 or color_type not in {2, 6} or interlace != 0 or width is None or height is None:
        raise ValueError("Only non-interlaced 8-bit RGB/RGBA PNG screenshots are supported.")
    channels = 3 if color_type == 2 else 4
    stride = width * channels
    raw = zlib.decompress(bytes(compressed))
    rows: list[bytearray] = []
    cursor = 0
    previous = bytearray(stride)
    for _ in range(height):
        filter_type = raw[cursor]
        cursor += 1
        scanline = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        reconstructed = bytearray(stride)
        for index, value in enumerate(scanline):
            left = reconstructed[index - channels] if index >= channels else 0
            up = previous[index]
            up_left = previous[index - channels] if index >= channels else 0
            if filter_type == 0:
                result = value
            elif filter_type == 1:
                result = (value + left) & 255
            elif filter_type == 2:
                result = (value + up) & 255
            elif filter_type == 3:
                result = (value + ((left + up) // 2)) & 255
            elif filter_type == 4:
                result = (value + _paeth(left, up, up_left)) & 255
            else:
                raise ValueError(f"Unsupported PNG filter {filter_type}.")
            reconstructed[index] = result
        rows.append(reconstructed)
        previous = reconstructed
    rgba = bytearray()
    for row in rows:
        if channels == 4:
            rgba.extend(row)
        else:
            for index in range(0, len(row), 3):
                rgba.extend(row[index:index + 3])
                rgba.append(255)
    return width, height, bytes(rgba)


def compare_pixels(
    baseline: bytes,
    current: bytes,
    *,
    baseline_dimensions: tuple[int, int],
    current_dimensions: tuple[int, int],
    masks: Sequence[Mapping[str, int]] = (),
) -> dict[str, Any]:
    base_width, base_height = baseline_dimensions
    width, height = current_dimensions
    if baseline_dimensions != current_dimensions:
        return {
            "state": "DIMENSION_MISMATCH",
            "dimensions_match": False,
            "baseline_dimensions": {"width": base_width, "height": base_height},
            "current_dimensions": {"width": width, "height": height},
            "changed_pixels": None,
            "compared_pixels": 0,
            "changed_ratio": 1.0,
            "changed_bounding_box": None,
            "comparison_method": "exact_rgba_pixel_diff",
        }
    changed = 0
    compared = 0
    min_x, min_y, max_x, max_y = width, height, -1, -1
    for y in range(height):
        for x in range(width):
            if any(
                int(mask.get("x", 0)) <= x < int(mask.get("x", 0)) + int(mask.get("width", 0))
                and int(mask.get("y", 0)) <= y < int(mask.get("y", 0)) + int(mask.get("height", 0))
                for mask in masks
            ):
                continue
            compared += 1
            offset = (y * width + x) * 4
            if baseline[offset:offset + 4] != current[offset:offset + 4]:
                changed += 1
                min_x, min_y = min(min_x, x), min(min_y, y)
                max_x, max_y = max(max_x, x), max(max_y, y)
    ratio = changed / compared if compared else 0.0
    state = "MATCH" if changed == 0 else "LARGE_CHANGE" if ratio >= 0.05 else "CHANGED"
    return {
        "state": state,
        "dimensions_match": True,
        "baseline_dimensions": {"width": width, "height": height},
        "current_dimensions": {"width": width, "height": height},
        "changed_pixels": changed,
        "compared_pixels": compared,
        "changed_ratio": ratio,
        "changed_bounding_box": None
        if changed == 0
        else {"x": min_x, "y": min_y, "width": max_x - min_x + 1, "height": max_y - min_y + 1},
        "comparison_method": "exact_rgba_pixel_diff",
    }


def _paeth(left: int, up: int, up_left: int) -> int:
    prediction = left + up - up_left
    distances = (abs(prediction - left), abs(prediction - up), abs(prediction - up_left))
    return (left, up, up_left)[distances.index(min(distances))]


__all__ = [
    "BaselineApprovalRequired",
    "VisualBaselineManager",
    "VisualBaselineRecord",
    "compare_pixels",
    "decode_png",
]
