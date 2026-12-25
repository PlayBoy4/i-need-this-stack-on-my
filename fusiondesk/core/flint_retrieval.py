"""Verified, local relevance retrieval for Flint memory.

Flint retrieval intentionally uses deterministic lexical evidence rather than a
model-generated embedding or summary. Model text becomes trusted memory only
after the mission verification contract has marked it VERIFIED.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


TRUSTED_VERIFICATION_STATES = {"VERIFIED"}
RECORD_TYPES = {"project", "mission", "decision", "person", "lesson", "contradiction"}
STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "was",
    "we",
    "with",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _tokens(value: Any) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9._-]*", str(value or "").casefold())
    return {word for word in words if word not in STOP_WORDS and len(word) > 1}


def _canonical(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return " ".join(str(value or "").casefold().split())


def _sha256_json(value: Any) -> str:
    rendered = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(rendered).hexdigest()


class FlintRetrieval:
    """Own trusted semantic records, ranking, and contradiction evidence."""

    def __init__(self, memory_root: Path | str):
        self.memory_root = Path(memory_root).expanduser().resolve()
        self.records_dir = self.memory_root / "semantic" / "records"
        self.conflicts_dir = self.memory_root / "semantic" / "conflicts"
        self._lock = threading.RLock()

    def store_record(
        self,
        *,
        record_type: str,
        content: str,
        verification_state: str,
        evidence: Iterable[Mapping[str, Any]] | None,
        source_path: Path | str,
        source_kind: str = "runtime",
        subject: str = "",
        predicate: str = "",
        value: Any = None,
        tags: Iterable[str] | None = None,
        scope: str = "project",
        record_id: str | None = None,
        goal_digest: str | None = None,
        created_at: str | None = None,
    ) -> dict[str, Any]:
        normalized_type = str(record_type or "").strip().casefold()
        if normalized_type not in RECORD_TYPES - {"contradiction"}:
            raise ValueError(f"Unsupported Flint record type: {record_type}")
        text = str(content or "").strip()
        if not text:
            raise ValueError("Flint record content is required")
        source = str(Path(source_path).expanduser().resolve())
        verification = str(verification_state or "UNVERIFIABLE").strip().upper()
        evidence_copy = copy.deepcopy(list(evidence or []))
        trusted, trust_reason = self._trust_decision(
            source_kind=source_kind,
            verification_state=verification,
            evidence=evidence_copy,
        )
        identifier = self._safe_id(record_id or f"{normalized_type}-{uuid.uuid4().hex}")
        now = created_at or utc_now()
        record = {
            "schema_version": 1,
            "record_id": identifier,
            "record_type": normalized_type,
            "created_at": now,
            "updated_at": now,
            "content": text,
            "subject": str(subject or "").strip(),
            "predicate": str(predicate or "").strip(),
            "value": copy.deepcopy(value),
            "tags": sorted({str(tag).strip().casefold() for tag in tags or [] if str(tag).strip()}),
            "scope": str(scope or "project"),
            "source_kind": str(source_kind or "runtime").strip().casefold(),
            "source_path": source,
            "verification_state": verification,
            "trusted": trusted,
            "trust_reason": trust_reason,
            "evidence": evidence_copy,
            "evidence_sha256": _sha256_json(evidence_copy),
        }
        if goal_digest and trusted and normalized_type == "mission":
            record["goal_digest"] = goal_digest
        path = self.records_dir / f"{identifier}.json"
        with self._lock:
            existing = self._read(path)
            if existing:
                if _sha256_json(existing) != _sha256_json(record):
                    raise FileExistsError(f"Flint record already exists and is immutable: {identifier}")
                return {"record": existing, "conflicts": self.conflicts_for(identifier)}
            self._atomic_write(path, record)
            conflicts = self._detect_and_record_conflicts(record, path)
        return {"record": record, "conflicts": conflicts}

    def index_mission(self, mission: Mapping[str, Any]) -> dict[str, Any]:
        mission_id = str(mission.get("mission_id") or mission.get("id") or "").strip()
        if not mission_id:
            raise ValueError("mission_id is required for Flint indexing")
        verification = mission.get("verification") or mission.get("verification_status") or {}
        verification_state = str(verification.get("state") or "UNVERIFIABLE").upper()
        completed = str(mission.get("current_state") or "").upper() == "COMPLETED"
        verified_response = str(mission.get("verified_response") or "").strip()
        if not completed or not verified_response:
            verification_state = "UNVERIFIABLE"
        content = str(mission.get("verified_response") or mission.get("final_answer") or "").strip()
        if not content:
            raise ValueError("Mission has no result text to index")
        goal = _canonical(mission.get("user_goal"))
        return self.store_record(
            record_type="mission",
            goal_digest=_sha256_json(goal) if goal else None,
            record_id=f"mission-{mission_id}",
            content=content,
            verification_state=verification_state,
            evidence=list(mission.get("evidence") or []),
            source_path=mission.get("memory_reference") or mission.get("memory_path") or self.memory_root,
            source_kind="model" if self._mission_used_model(mission) else "runtime",
            subject=mission_id,
            predicate="verified_result",
            value=content,
            tags=[str(mission.get("mission_type") or "mission")],
            created_at=str(mission.get("updated_at") or mission.get("created_at") or utc_now()),
        )

    def retrieve(
        self,
        query: str,
        *,
        limit: int = 5,
        include_untrusted: bool = False,
        scope: str | None = None,
        min_score: float = 0.0,
        _workflows: dict[tuple[str, ...], list[str]] | None = None,
    ) -> list[dict[str, Any]]:
        text = str(query or "").strip()
        if not text:
            raise ValueError("Flint retrieval query is required")
        bounded_limit = max(1, min(int(limit), 20))
        results = []
        digest = _sha256_json(_canonical(text))
        for record, path in self._iter_records():
            if not include_untrusted and not record.get("trusted"):
                continue
            if scope and record.get("scope") != scope:
                continue
            if _workflows is not None and record.get("goal_digest") == digest:
                sequence = self._verified_sequence(record)
                if sequence and not self.conflicts_for(record["record_id"]):
                    _workflows.setdefault(sequence, []).append(record["record_id"])
            score, explanation, matched_terms = self._score(text, record)
            if score < float(min_score):
                continue
            results.append(
                {
                    "record_id": record.get("record_id"),
                    "record_type": record.get("record_type"),
                    "content": record.get("content"),
                    "subject": record.get("subject"),
                    "predicate": record.get("predicate"),
                    "value": copy.deepcopy(record.get("value")),
                    "source_path": record.get("source_path"),
                    "record_path": str(path),
                    "verification_state": record.get("verification_state"),
                    "trusted": bool(record.get("trusted")),
                    "trust_reason": record.get("trust_reason"),
                    "evidence": copy.deepcopy(record.get("evidence") or []),
                    "evidence_sha256": record.get("evidence_sha256"),
                    "created_at": record.get("created_at"),
                    "relevance_score": score,
                    "relevance_explanation": explanation,
                    "matched_terms": matched_terms,
                    "conflicts": self.conflicts_for(str(record.get("record_id") or "")),
                }
            )
        results.sort(
            key=lambda item: (
                -float(item["relevance_score"]),
                str(item.get("created_at") or ""),
                str(item.get("record_id") or ""),
            )
        )
        return results[:bounded_limit]

    @staticmethod
    def _verified_sequence(record: Mapping[str, Any]) -> tuple[str, ...]:
        """Only recall capability names, never tool arguments or prior permissions."""
        if (record.get("record_type") != "mission" or record.get("scope") != "project"
                or record.get("trusted") is not True or record.get("verification_state") != "VERIFIED"):
            return ()
        evidence = record.get("evidence")
        if not isinstance(evidence, list) or _sha256_json(evidence) != record.get("evidence_sha256"):
            return ()
        steps = []
        for item in evidence:
            if not isinstance(item, Mapping) or item.get("verification_state") != "VERIFIED":
                return ()
            name = item.get("capability_used")
            if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", name):
                return ()
            if name not in {"memory.save", "memory.recall"}:
                steps.append(name)
        return tuple(steps) if 2 <= len(steps) <= 16 else ()

    def context_for(self, query: str, *, limit: int = 5) -> dict[str, Any]:
        workflows: dict[tuple[str, ...], list[str]] = {}
        results = self.retrieve(query, limit=limit, min_score=0.01, _workflows=workflows)
        context = {
            "query": query,
            "result_count": len(results),
            "results": results,
            "recap": "\n\n".join(
                f"[{item['record_type']}:{item['record_id']}] {item['content']} "
                f"(score={item['relevance_score']:.4f}; source={item['source_path']})"
                for item in results
            ),
            "events": [
                {
                    "at": utc_now(),
                    "stage": "memory.retrieved",
                    "type": "memory.retrieved",
                    "message": f"Retrieved {len(results)} trusted Flint record(s).",
                    "query": query,
                    "record_ids": [item["record_id"] for item in results],
                }
            ],
        }

        # Require independent repeats and abstain when histories disagree.
        if len(workflows) == 1:
            sequence, sources = next(iter(workflows.items()))
            if len(set(sources)) >= 2:
                context["workflow_hint"] = {
                    "capabilities": list(sequence), "record_ids": sources[:2], "runs": len(sources),
                }
                context["recap"] = (
                    f"Historical workflow from {len(sources)} verified runs of this request: "
                    + " -> ".join(sequence)
                    + ". Advisory only. Check current permissions and verify the new result independently.\n"
                    + context["recap"]
                )
                context["events"].append({
                    "at": utc_now(), "stage": "memory.workflow_recalled", "type": "memory.workflow_recalled",
                    "message": "Repeated verified workflow found.", **context["workflow_hint"],
                })
        return context

    def conflicts_for(self, record_id: str) -> list[dict[str, Any]]:
        conflicts = []
        if not self.conflicts_dir.exists():
            return conflicts
        for path in sorted(self.conflicts_dir.glob("*.json")):
            conflict = self._read(path)
            if conflict and record_id in (conflict.get("record_ids") or []):
                conflicts.append(conflict)
        return conflicts

    @staticmethod
    def _trust_decision(
        *,
        source_kind: str,
        verification_state: str,
        evidence: list[dict[str, Any]],
    ) -> tuple[bool, str]:
        if verification_state not in TRUSTED_VERIFICATION_STATES:
            return False, f"Verification state is {verification_state}; trusted semantic recall requires VERIFIED."
        if not evidence:
            return False, "Trusted semantic recall requires preserved verification evidence."
        evidence_verified = any(
            str(item.get("verification_state") or item.get("state") or "").upper() == "VERIFIED"
            for item in evidence
            if isinstance(item, Mapping)
        )
        if not evidence_verified:
            return False, "Trusted semantic recall requires at least one explicitly VERIFIED evidence item."
        if str(source_kind or "").casefold() == "model":
            return True, "Model text is trusted because VERIFIED evidence is attached."
        return True, "Runtime or human record is trusted because VERIFIED evidence is attached."

    def _detect_and_record_conflicts(self, record: dict[str, Any], record_path: Path) -> list[dict[str, Any]]:
        if not record.get("trusted") or not record.get("subject") or not record.get("predicate"):
            return []
        new_value = _canonical(record.get("value"))
        if not new_value:
            return []
        conflicts = []
        for other, other_path in self._iter_records():
            if other.get("record_id") == record.get("record_id") or not other.get("trusted"):
                continue
            if _canonical(other.get("subject")) != _canonical(record.get("subject")):
                continue
            if _canonical(other.get("predicate")) != _canonical(record.get("predicate")):
                continue
            if _canonical(other.get("value")) == new_value:
                continue
            record_ids = sorted([str(other["record_id"]), str(record["record_id"])])
            conflict_id = self._safe_id(f"conflict-{_sha256_json(record_ids)[:20]}")
            conflict_path = self.conflicts_dir / f"{conflict_id}.json"
            existing = self._read(conflict_path)
            if existing:
                conflicts.append(existing)
                continue
            conflict = {
                "schema_version": 1,
                "record_id": conflict_id,
                "record_type": "contradiction",
                "created_at": utc_now(),
                "subject": record.get("subject"),
                "predicate": record.get("predicate"),
                "record_ids": record_ids,
                "record_paths": sorted([str(other_path), str(record_path)]),
                "source_paths": sorted([str(other.get("source_path")), str(record.get("source_path"))]),
                "evidence_sha256": {
                    str(other["record_id"]): other.get("evidence_sha256"),
                    str(record["record_id"]): record.get("evidence_sha256"),
                },
                "values": {
                    str(other["record_id"]): copy.deepcopy(other.get("value")),
                    str(record["record_id"]): copy.deepcopy(record.get("value")),
                },
                "resolution_state": "UNRESOLVED",
                "trusted": True,
            }
            self._atomic_write(conflict_path, conflict)
            conflicts.append(conflict)
        return conflicts

    @staticmethod
    def _score(query: str, record: Mapping[str, Any]) -> tuple[float, str, list[str]]:
        query_tokens = _tokens(query)
        searchable = " ".join(
            str(value or "")
            for value in (
                record.get("content"),
                record.get("subject"),
                record.get("predicate"),
                record.get("value"),
                " ".join(record.get("tags") or []),
            )
        )
        memory_tokens = _tokens(searchable)
        matched = sorted(query_tokens & memory_tokens)
        coverage = len(matched) / max(len(query_tokens), 1)
        normalized_query = " ".join(str(query).casefold().split())
        normalized_memory = " ".join(searchable.casefold().split())
        phrase_match = bool(normalized_query and normalized_query in normalized_memory)
        subject_match = bool(query_tokens & _tokens(record.get("subject")))
        recency_bonus = 0.0
        if matched and record.get("created_at"):
            try:
                created = datetime.fromisoformat(str(record["created_at"]).replace("Z", "+00:00"))
                age_days = max(0.0, (datetime.now(timezone.utc) - created).total_seconds() / 86_400)
                recency_bonus = max(0.0, 1.0 - min(age_days, 365.0) / 365.0) * 0.05
            except (TypeError, ValueError):
                recency_bonus = 0.0
        score = min(
            1.0,
            (coverage * 0.75)
            + (0.15 if phrase_match else 0.0)
            + (0.05 if subject_match else 0.0)
            + recency_bonus,
        )
        score = round(score, 6)
        details = [f"matched {len(matched)}/{len(query_tokens)} normalized query terms"]
        details.append(f"terms: {', '.join(matched)}" if matched else "terms: none")
        details.append("exact phrase match" if phrase_match else "no exact phrase match")
        details.append("subject matched" if subject_match else "subject did not match")
        details.append(f"recency bonus {recency_bonus:.4f}")
        return score, "; ".join(details), matched

    def _iter_records(self) -> Iterable[tuple[dict[str, Any], Path]]:
        if not self.records_dir.exists():
            return []
        rows = []
        for path in sorted(self.records_dir.glob("*.json")):
            record = self._read(path)
            if record:
                rows.append((record, path))
        return rows

    @staticmethod
    def _mission_used_model(mission: Mapping[str, Any]) -> bool:
        execution = mission.get("execution") or {}
        if execution.get("model") or execution.get("draft_model_used") or execution.get("judge_model_used"):
            return True
        return any(step.get("step_type") in {"model_call", "judge"} for step in mission.get("runtime_steps") or [])

    @staticmethod
    def _safe_id(value: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(value or "")).strip("-")
        if not safe:
            raise ValueError("Flint record_id contains no safe filename characters")
        return safe[:160]

    @staticmethod
    def _read(path: Path) -> dict[str, Any] | None:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return value if isinstance(value, dict) else None

    def _atomic_write(self, path: Path, value: Mapping[str, Any]) -> None:
        path = path.expanduser().resolve()
        if self.memory_root != path and self.memory_root not in path.parents:
            raise PermissionError(f"Flint path escapes configured memory root: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        rendered = json.dumps(dict(value), indent=2, sort_keys=True, default=str) + "\n"
        fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(rendered)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


__all__ = ["FlintRetrieval", "RECORD_TYPES", "TRUSTED_VERIFICATION_STATES"]
