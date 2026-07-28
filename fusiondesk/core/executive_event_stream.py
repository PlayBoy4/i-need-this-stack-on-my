"""Persisted-event SSE projection for concurrent Executive clients."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Iterator, Mapping


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELLED", "complete", "needs_review", "cancelled"}


@dataclass(frozen=True)
class SSEFrame:
    event: str
    data: Mapping[str, Any]
    event_id: str | None = None
    retry_ms: int | None = None

    def encode(self) -> bytes:
        lines = []
        if self.event_id:
            lines.append(f"id: {self.event_id}")
        if self.retry_ms is not None:
            lines.append(f"retry: {self.retry_ms}")
        lines.append(f"event: {self.event}")
        lines.append(f"data: {json.dumps(dict(self.data), separators=(',', ':'))}")
        return ("\n".join(lines) + "\n\n").encode("utf-8")


class ExecutiveEventStream:
    """Poll persisted Executive View state without introducing another queue."""

    def __init__(
        self,
        snapshot_provider: Callable[[], Mapping[str, Any]],
        *,
        poll_interval: float = 0.1,
        heartbeat_interval: float = 5.0,
        maximum_seconds: float = 30.0,
    ):
        self.snapshot_provider = snapshot_provider
        self.poll_interval = max(0.01, poll_interval)
        self.heartbeat_interval = max(self.poll_interval, heartbeat_interval)
        self.maximum_seconds = max(self.heartbeat_interval, maximum_seconds)

    def frames(self, *, last_event_id: str | None = None) -> Iterator[SSEFrame]:
        started = time.monotonic()
        last_activity = started
        heartbeat_emitted = False
        delivered: set[str] = set()
        resume_seen = last_event_id is None
        final_snapshot: Mapping[str, Any] | None = None
        while time.monotonic() - started <= self.maximum_seconds:
            payload = self.snapshot_provider()
            executive = payload.get("executive") if isinstance(payload.get("executive"), Mapping) else payload
            timeline = executive.get("timeline") or []
            emitted = False
            for event in timeline:
                if not isinstance(event, Mapping):
                    continue
                event_id = str(event.get("event_id") or "")
                if not event_id:
                    continue
                if not resume_seen:
                    if event_id == last_event_id:
                        resume_seen = True
                    continue
                if event_id == last_event_id or event_id in delivered:
                    continue
                delivered.add(event_id)
                emitted = True
                last_activity = time.monotonic()
                yield SSEFrame(ExecutiveEvent.EXECUTIVE_EVENT.value, event, event_id=event_id, retry_ms=1000)
            state = str(executive.get("mission_state") or "")
            if state in TERMINAL_STATES:
                final_snapshot = executive
                if not emitted:
                    break
            now = time.monotonic()
            if now - last_activity >= self.heartbeat_interval:
                last_activity = now
                heartbeat_emitted = True
                yield SSEFrame(
                    ExecutiveEvent.EXECUTIVE_HEARTBEAT.value,
                    {
                        "observed_at": utc_now(),
                        "mission_state": state or "unknown",
                        "source": "persisted-executive-view",
                    },
                )
            time.sleep(self.poll_interval)
        if not heartbeat_emitted and self.maximum_seconds >= self.heartbeat_interval:
            payload = self.snapshot_provider()
            executive = payload.get("executive") if isinstance(payload.get("executive"), Mapping) else payload
            state = str(executive.get("mission_state") or "")
            if state not in TERMINAL_STATES:
                yield SSEFrame(
                    ExecutiveEvent.EXECUTIVE_HEARTBEAT.value,
                    {
                        "observed_at": utc_now(),
                        "mission_state": state or "unknown",
                        "source": "persisted-executive-view",
                    },
                )
        if final_snapshot is None:
            payload = self.snapshot_provider()
            final_snapshot = payload.get("executive") if isinstance(payload.get("executive"), Mapping) else payload
        yield SSEFrame(ExecutiveEvent.EXECUTIVE_SNAPSHOT.value, final_snapshot)


__all__ = ["ExecutiveEventStream", "SSEFrame"]
