"""Bounded, read-only repository evidence collection for FusionDesk."""

from __future__ import annotations

from fusiondesk.core.executive_protocol import ExecutiveEvent, ExecutiveProtocol

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "coverage",
    "dashboard/logs",
    "dashboard/runtime",
    "flint/memory",
    "phone/claude-screen-to-phone",
}

EXCLUDED_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "credentials.json",
    "secrets.json",
}

SOURCE_EXTENSIONS = {
    ".c",
    ".cc",
    ".cpp",
    ".css",
    ".go",
    ".h",
    ".hpp",
    ".html",
    ".java",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".mjs",
    ".py",
    ".rb",
    ".rs",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
}

SOURCE_FILENAMES = {
    "Dockerfile",
    "Gemfile",
    "Makefile",
    "Procfile",
}


@dataclass(frozen=True)
class RepositoryScanLimits:
    maximum_files: int = 16
    maximum_chunks: int = 12
    maximum_file_bytes: int = 64_000
    maximum_total_bytes: int = 160_000
    chunk_characters: int = 1_600
    chunk_overlap_lines: int = 3


class RepositoryAnalyzer:
    """Collect source evidence without executing repository code."""

    def __init__(self, root: Path | str, *, limits: RepositoryScanLimits | None = None):
        self.root = Path(root).resolve()
        self.limits = limits or RepositoryScanLimits()

    def scan(self, path: str = ".") -> dict[str, Any]:
        scan_root = self._resolve(path)
        started_at = utc_now()
        events = [
            self._event(
                ExecutiveEvent.REPOSITORY_SCAN_STARTED,
                "Repository source scan started.",
                scan_root=str(scan_root),
                limits=self._limits_dict(),
            )
        ]
        discovered, skipped = self._discover(scan_root)
        files: list[dict[str, Any]] = []
        chunks: list[dict[str, Any]] = []
        total_bytes = 0

        for source_path in discovered:
            if len(files) >= self.limits.maximum_files or len(chunks) >= self.limits.maximum_chunks:
                break
            size = source_path.stat().st_size
            if size > self.limits.maximum_file_bytes:
                skipped.append({"path": self._relative(source_path), "reason": "file_limit"})
                continue
            if total_bytes + size > self.limits.maximum_total_bytes:
                skipped.append({"path": self._relative(source_path), "reason": "total_limit"})
                continue
            raw = source_path.read_bytes()
            if b"\x00" in raw:
                skipped.append({"path": self._relative(source_path), "reason": "binary"})
                continue
            try:
                content = raw.decode("utf-8")
            except UnicodeDecodeError:
                skipped.append({"path": self._relative(source_path), "reason": "non_utf8"})
                continue
            relative = self._relative(source_path)
            file_chunks = self._chunks(relative, content, remaining=self.limits.maximum_chunks - len(chunks))
            if not file_chunks:
                skipped.append({"path": relative, "reason": "empty"})
                continue
            file_hash = hashlib.sha256(raw).hexdigest()
            files.append(
                {
                    "path": relative,
                    "bytes": len(raw),
                    "sha256": file_hash,
                    "language": self._language(source_path),
                    "chunk_count": len(file_chunks),
                }
            )
            chunks.extend(file_chunks)
            total_bytes += len(raw)
            events.append(
                self._event(
                    ExecutiveEvent.REPOSITORY_SOURCE_READ,
                    "Repository source file read and chunked.",
                    path=relative,
                    bytes=len(raw),
                    sha256=file_hash,
                    chunk_count=len(file_chunks),
                )
            )

        manifest_text = "\n".join(
            f"{item['path']}:{item['sha256']}:{item['chunk_count']}" for item in files
        )
        manifest_sha256 = hashlib.sha256(manifest_text.encode("utf-8")).hexdigest()
        truncated = len(discovered) > len(files) or len(chunks) >= self.limits.maximum_chunks
        events.extend(
            [
                self._event(
                    ExecutiveEvent.REPOSITORY_EVIDENCE_CREATED,
                    "Verified repository source evidence created.",
                    file_count=len(files),
                    chunk_count=len(chunks),
                    manifest_sha256=manifest_sha256,
                    content_bytes=sum(len(item["content"].encode("utf-8")) for item in chunks),
                ),
                self._event(
                    ExecutiveEvent.REPOSITORY_SCAN_COMPLETED,
                    "Repository source scan completed.",
                    discovered_count=len(discovered),
                    file_count=len(files),
                    chunk_count=len(chunks),
                    skipped_count=len(skipped),
                    truncated=truncated,
                ),
            ]
        )
        return {
            "scan_root": str(scan_root),
            "started_at": started_at,
            "completed_at": utc_now(),
            "files_discovered": len(discovered),
            "files_read": files,
            "chunks": chunks,
            "skipped": skipped[:100],
            "truncated": truncated,
            "manifest_sha256": manifest_sha256,
            "limits": self._limits_dict(),
            "events": events,
        }

    def _discover(self, scan_root: Path) -> tuple[list[Path], list[dict[str, str]]]:
        discovered: list[Path] = []
        skipped: list[dict[str, str]] = []
        for current, directories, filenames in os.walk(scan_root, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                directory
                for directory in directories
                if not self._excluded(current_path / directory)
            )
            for filename in sorted(filenames):
                candidate = current_path / filename
                relative = self._relative(candidate)
                if self._excluded(candidate):
                    skipped.append({"path": relative, "reason": "excluded"})
                    continue
                if candidate.is_symlink():
                    skipped.append({"path": relative, "reason": "symlink"})
                    continue
                if candidate.suffix.casefold() not in SOURCE_EXTENSIONS and filename not in SOURCE_FILENAMES:
                    continue
                discovered.append(candidate)
        discovered.sort(key=self._source_priority)
        return discovered, skipped

    def _chunks(self, relative: str, content: str, *, remaining: int) -> list[dict[str, Any]]:
        lines = content.splitlines(keepends=True)
        chunks: list[dict[str, Any]] = []
        cursor = 0
        per_file_limit = min(3, remaining)
        while cursor < len(lines) and len(chunks) < per_file_limit:
            end = cursor
            size = 0
            while end < len(lines):
                next_size = len(lines[end])
                if end > cursor and size + next_size > self.limits.chunk_characters:
                    break
                size += next_size
                end += 1
            text = "".join(lines[cursor:end]).rstrip()
            if text:
                chunk_index = len(chunks)
                chunk_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
                chunks.append(
                    {
                        "chunk_id": f"{relative}#L{cursor + 1}-L{end}",
                        "path": relative,
                        "index": chunk_index,
                        "start_line": cursor + 1,
                        "end_line": end,
                        "sha256": chunk_hash,
                        "content": text,
                    }
                )
            if end >= len(lines):
                break
            cursor = max(cursor + 1, end - self.limits.chunk_overlap_lines)
        return chunks

    def _excluded(self, path: Path) -> bool:
        relative = self._relative(path)
        parts = Path(relative).parts
        joined = "/".join(parts)
        if path.name in EXCLUDED_FILENAMES or path.name.startswith(".env."):
            return True
        return any(
            joined == excluded or joined.startswith(f"{excluded}/")
            for excluded in EXCLUDED_DIRECTORIES
        )

    def _resolve(self, value: str) -> Path:
        raw = Path(str(value or ".")).expanduser()
        resolved = raw.resolve() if raw.is_absolute() else (self.root / raw).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise PermissionError(f"Repository scan path escapes workspace: {value}")
        if not resolved.is_dir():
            raise NotADirectoryError(f"Repository scan path is not a directory: {value}")
        return resolved

    def _relative(self, path: Path) -> str:
        return path.absolute().relative_to(self.root).as_posix() or "."

    def _source_priority(self, path: Path) -> tuple[int, int, str]:
        relative = self._relative(path)
        suffix = path.suffix.casefold()
        code_priority = 0 if suffix in SOURCE_EXTENSIONS - {".md", ".json", ".yaml", ".yml"} else 1
        entrypoint_priority = 0 if path.name in {"server.py", "app.py", "main.py", "index.js", "index.ts"} else 1
        return code_priority, entrypoint_priority, relative

    def _limits_dict(self) -> dict[str, int]:
        return {
            "maximum_files": self.limits.maximum_files,
            "maximum_chunks": self.limits.maximum_chunks,
            "maximum_file_bytes": self.limits.maximum_file_bytes,
            "maximum_total_bytes": self.limits.maximum_total_bytes,
            "chunk_characters": self.limits.chunk_characters,
            "chunk_overlap_lines": self.limits.chunk_overlap_lines,
        }

    @staticmethod
    def _language(path: Path) -> str:
        return path.suffix.casefold().lstrip(".") or path.name.casefold()

    @staticmethod
    def _event(stage: ExecutiveEvent | str, message: str, **details: Any) -> dict[str, Any]:
        stage = ExecutiveProtocol.event_name(stage)
        return {"at": utc_now(), "stage": stage, "type": stage, "message": message, **details}
