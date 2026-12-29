"""Model failures on purpose, for the evals: a client that times out or returns bad output on
chosen turns, and otherwise passes every call to the real one.

It sits under ``ModelCaller``, so the retries, the fallback model and the holding message that
follow are the app's own. The app never uses it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
import httpx2

from screening.llm.caller import AnthropicLike, MessagesAPI, make_client
from screening.llm.gateway import ClaudeGateway
from screening.settings import Settings

Fault = Literal["timeout", "invalid_json", "schema_violation"]
BAD_TEXT: dict[str, str] = {
    "invalid_json": "Claro, aquí tienes los datos:",
    "schema_violation": '{"not_a_field": true}',
}


@dataclass(frozen=True)
class PlannedFault:
    turn: str
    model: Literal["primary", "fallback"]
    fault: Fault
    times: int = 1


class _FaultyMessages:
    def __init__(self, client: AnthropicLike, settings: Settings, plan: Sequence[PlannedFault]):
        self._client = client
        self._models = {"primary": settings.llm_model, "fallback": settings.llm_fallback_model}
        self._plan = plan
        self._due: dict[str, list[Fault]] = {}

    def begin_turn(self, key: str) -> None:
        """Faults a turn didn't use up are dropped: they belong to that turn only."""
        self._due = {}
        for planned in self._plan:
            if planned.turn == key:
                due = self._due.setdefault(self._models[planned.model], [])
                due += [planned.fault] * planned.times

    @property
    def create(self) -> Callable[..., Awaitable[Any]]:
        return self._create

    async def _create(self, **kwargs: Any) -> Any:
        due = self._due.get(kwargs["model"])
        if not due:
            return await self._client.messages.create(**kwargs)
        fault = due.pop(0)
        if fault == "timeout":
            request = httpx2.Request("POST", "https://fault.invalid/v1/messages")
            raise anthropic.APITimeoutError(request=request)
        return anthropic.types.Message.model_validate(
            {
                "id": "msg_fault", "type": "message", "role": "assistant",
                "model": kwargs["model"], "stop_reason": "end_turn",
                "content": [{"type": "text", "text": BAD_TEXT[fault]}],
                "usage": {"input_tokens": 0, "output_tokens": 0},
            }
        )  # fmt: skip


class FaultyClient:
    def __init__(
        self, client: AnthropicLike, settings: Settings, plan: Sequence[PlannedFault]
    ) -> None:
        self._messages = _FaultyMessages(client, settings, plan)

    @property
    def messages(self) -> MessagesAPI:
        return self._messages

    def begin_turn(self, key: str) -> None:
        self._messages.begin_turn(key)


class FaultyGateway(ClaudeGateway):
    """The real gateway with planned faults. The eval runner tells it which turn it is in."""

    def __init__(
        self,
        settings: Settings,
        plan: Sequence[PlannedFault],
        client: AnthropicLike | None = None,
    ) -> None:
        self._faulty = FaultyClient(client or make_client(settings), settings, plan)
        super().__init__(settings, client=self._faulty)

    def begin_turn(self, key: str) -> None:
        self._faulty.begin_turn(key)
