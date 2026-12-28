"""Test doubles for the model: a fake SDK client and a fake gateway. No network, ever."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

import anthropic
import httpx2
from pydantic import BaseModel

from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.gateway import Attempt, CallResult, ExtractRequest, ReplyRequest
from screening.agent.reply import Reply

_REQUEST = httpx2.Request("POST", "https://api.anthropic.test/v1/messages")


def status_error(
    cls: type[anthropic.APIStatusError], code: int, headers: dict[str, str] | None = None
) -> anthropic.APIStatusError:
    response = httpx2.Response(code, request=_REQUEST, headers=headers)
    return cls(f"status {code}", response=response, body=None)


def timeout_error() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_REQUEST)


def text_message(
    text: str, stop_reason: str = "end_turn", *, tokens_in: int = 10, tokens_out: int = 10
) -> anthropic.types.Message:
    """What ``messages.create`` returns: a real SDK message, thinking block included. A reply cut
    off by max_tokens carries the text it got to, and a refusal can carry none."""
    return anthropic.types.Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test",
            "content": [
                {"type": "thinking", "thinking": "", "signature": "test"},
                *([{"type": "text", "text": text}] if text else []),
            ],
            "stop_reason": stop_reason,
            "usage": {"input_tokens": tokens_in, "output_tokens": tokens_out},
        }
    )


def message(value: BaseModel) -> anthropic.types.Message:
    """A finished reply holding ``value`` as JSON."""
    return text_message(value.model_dump_json())


class FakeMessages:
    """Plays back the script, one outcome per call, and records each call's arguments."""

    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = deque(outcomes)
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        outcome = self.outcomes.popleft()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    """Plays back a script of SDK results or errors, one per call, and records the calls."""

    def __init__(self, outcomes: list[Any]) -> None:
        self.messages = FakeMessages(outcomes)


@dataclass
class FakeGateway:
    """Returns scripted extractions and replies. A None in a script means that call fails."""

    extractions: list[Extraction | None] = field(default_factory=list)
    replies: list[Reply | None] = field(default_factory=list)
    extract_requests: list[ExtractRequest] = field(default_factory=list)
    reply_requests: list[ReplyRequest] = field(default_factory=list)

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        self.extract_requests.append(request)
        value = self.extractions.pop(0) if self.extractions else empty_extraction()
        return _result("extract", value)

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        self.reply_requests.append(request)
        if self.replies:
            value = self.replies.pop(0)
        else:
            step = request.step
            country = f"{request.parts['country_name']} " if step["name_country"] else ""
            text = f"{country}[{step['id']}]"
            value = Reply(text=text, asks=[step["id"]], language="es", acknowledges=[])
        return _result("reply", value)


def _result(call: str, value: Any) -> CallResult[Any]:
    if value is None:
        attempt = Attempt(call, "fake", 1, 0, "timeout")  # type: ignore[arg-type]
        return CallResult(None, [attempt], "timeout")
    return CallResult(value, [Attempt(call, "fake", 1, 0, "ok")])  # type: ignore[arg-type]
