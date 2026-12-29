"""The real ModelGateway: the two Claude calls the agent makes each turn."""

from __future__ import annotations

from functools import partial

from screening.agent.extraction import Extraction
from screening.agent.gateway import CallResult, ExtractRequest, ReplyRequest
from screening.agent.reply import Reply
from screening.llm.caller import AnthropicLike, ModelCaller, make_client
from screening.llm.prompts import (
    EXTRACT_SYSTEM,
    REPLY_SYSTEM,
    extract_user_message,
    reply_user_message,
)
from screening.settings import Settings


class ClaudeGateway:
    def __init__(self, settings: Settings, client: AnthropicLike | None = None) -> None:
        self._caller = ModelCaller(client or make_client(settings), settings)

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        return await self._caller.call(
            "extract",
            Extraction,
            EXTRACT_SYSTEM,
            partial(extract_user_message, request),
            budget_seconds,
        )

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return await self._caller.call(
            "reply", Reply, REPLY_SYSTEM, partial(reply_user_message, request), budget_seconds
        )
