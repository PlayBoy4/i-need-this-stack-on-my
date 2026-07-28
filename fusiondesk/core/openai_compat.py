"""OpenAI-compatible transport projection for the FusionDesk Executive path.

This module translates HTTP-shaped chat requests and responses only. It does
not own planning, execution, verification, model routing, or persistence.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Iterable


DEFAULT_MODEL_ID = "fusiondesk"


@dataclass(frozen=True)
class OpenAICompatibilityError(Exception):
    message: str
    status_code: int = 400
    error_type: str = "invalid_request_error"
    param: str | None = None
    code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": {
                "message": self.message,
                "type": self.error_type,
                "param": self.param,
                "code": self.code,
            }
        }


class OpenAICompatibilityAPI:
    """Expose FusionDesk as one virtual OpenAI-compatible model."""

    def __init__(self, command_center: Any, *, model_id: str | None = None):
        self.command_center = command_center
        self.model_id = str(
            model_id or os.environ.get("FUSIONDESK_OPENAI_MODEL_ID") or DEFAULT_MODEL_ID
        ).strip()

    def models(self) -> dict[str, Any]:
        return {
            "object": "list",
            "data": [
                {
                    "id": self.model_id,
                    "object": "model",
                    "created": 0,
                    "owned_by": "fusiondesk",
                }
            ],
        }

    def chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        requested_model = str(payload.get("model") or "").strip()
        if requested_model != self.model_id:
            raise OpenAICompatibilityError(
                f"Unknown FusionDesk model: {requested_model or '(missing)'}.",
                status_code=404,
                param="model",
                code="model_not_found",
            )
        if payload.get("tools"):
            raise OpenAICompatibilityError(
                "Direct OpenAI tool schemas are not accepted. FusionDesk resolves capabilities from the user intent.",
                param="tools",
                code="unsupported_tools",
            )
        command_text = self._latest_user_text(payload.get("messages"))
        command = self.command_center.run_command(
            command_text,
            source="api",
            expected_response_type="detailed",
        )
        mission = command.get("mission") or {}
        if command.get("status") != "complete" or mission.get("status") != "complete":
            error = (
                mission.get("final_answer")
                or command.get("error")
                or (command.get("response") or {}).get("summary")
                or "FusionDesk could not complete and verify the mission."
            )
            raise OpenAICompatibilityError(
                str(error),
                status_code=502,
                error_type="fusiondesk_execution_error",
                code="mission_not_verified",
            )

        text = str(
            mission.get("verified_response")
            or mission.get("final_answer")
            or (command.get("response") or {}).get("recommendation")
            or ""
        ).strip()
        if not text:
            raise OpenAICompatibilityError(
                "FusionDesk completed without a verified response body.",
                status_code=502,
                error_type="fusiondesk_execution_error",
                code="empty_verified_response",
            )

        created = int(time.time())
        completion_id = f"chatcmpl-{str(command.get('id') or 'fusiondesk').removeprefix('exec-')}"
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": self.model_id,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": self._usage(mission),
            "fusiondesk": self._fusiondesk_metadata(command, mission),
        }

    def chat_completion_chunks(self, payload: dict[str, Any]) -> Iterable[dict[str, Any]]:
        completion = self.chat_completion({**payload, "stream": False})
        common = {
            "id": completion["id"],
            "object": "chat.completion.chunk",
            "created": completion["created"],
            "model": completion["model"],
        }
        yield {
            **common,
            "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
        }
        yield {
            **common,
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": completion["choices"][0]["message"]["content"]},
                    "finish_reason": None,
                }
            ],
        }
        yield {
            **common,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            "usage": completion["usage"],
            "fusiondesk": completion["fusiondesk"],
        }

    def cancel_mission(self, mission_id: str, *, reason: str = "Cancelled by Open WebUI client.") -> dict[str, Any]:
        target = str(mission_id or "").strip()
        if not target:
            raise OpenAICompatibilityError(
                "mission_id is required.",
                param="mission_id",
                code="missing_mission_id",
            )
        try:
            result = self.command_center.manage_mission(
                target,
                "cancel",
                {"reason": reason, "cancellation_type": "user"},
            )
        except (KeyError, ValueError) as exc:
            raise OpenAICompatibilityError(
                str(exc),
                status_code=404 if "not found" in str(exc).casefold() else 409,
                error_type="fusiondesk_lifecycle_error",
                param="mission_id",
                code="mission_not_found" if "not found" in str(exc).casefold() else "mission_not_cancellable",
            ) from exc
        if not result:
            raise OpenAICompatibilityError(
                f"Mission not found: {target}",
                status_code=404,
                param="mission_id",
                code="mission_not_found",
            )
        return {
            "id": target,
            "object": "fusiondesk.mission.cancellation",
            "cancelled": str(result.get("current_state") or result.get("status")) == "CANCELLED",
            "mission": result,
        }

    @staticmethod
    def _latest_user_text(messages: Any) -> str:
        if not isinstance(messages, list) or not messages:
            raise OpenAICompatibilityError(
                "messages must contain at least one user message.",
                param="messages",
                code="missing_messages",
            )
        for message in reversed(messages):
            if not isinstance(message, dict) or message.get("role") != "user":
                continue
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()
            if isinstance(content, list):
                text_parts = [
                    str(part.get("text") or "").strip()
                    for part in content
                    if isinstance(part, dict) and part.get("type") in {"text", "input_text"}
                ]
                text = "\n".join(part for part in text_parts if part)
                if text:
                    return text
        raise OpenAICompatibilityError(
            "messages must contain a non-empty textual user message.",
            param="messages",
            code="missing_user_message",
        )

    @staticmethod
    def _usage(mission: dict[str, Any]) -> dict[str, int]:
        attempts = (mission.get("execution") or {}).get("attempts") or []
        input_tokens = sum(int((item.get("token_usage") or {}).get("input") or 0) for item in attempts)
        output_tokens = sum(int((item.get("token_usage") or {}).get("output") or 0) for item in attempts)
        return {
            "prompt_tokens": input_tokens,
            "completion_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        }

    @staticmethod
    def _fusiondesk_metadata(command: dict[str, Any], mission: dict[str, Any]) -> dict[str, Any]:
        execution = mission.get("execution") or {}
        verification = mission.get("verification_status") or mission.get("verification") or {}
        return {
            "command_id": command.get("id"),
            "mission_id": mission.get("id"),
            "mission_state": mission.get("current_state") or mission.get("status"),
            "verification_state": verification.get("state") if isinstance(verification, dict) else verification,
            "memory_reference": mission.get("memory_reference") or mission.get("memory_path"),
            "model_truth": {
                "requested": execution.get("draft_model_requested"),
                "selected": execution.get("draft_model_selected"),
                "actual": execution.get("draft_model_used"),
                "provider": execution.get("draft_provider"),
                "fallback_used": bool(execution.get("draft_fallback_used")),
                "fallback_reason": execution.get("draft_fallback_reason") or "",
            },
        }
