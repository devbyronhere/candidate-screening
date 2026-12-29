"""What the agent needs from a model, as a protocol. The real one lives in screening.llm; tests
and evals pass a fake. The agent never imports the SDK
(docs/decisions/agent-logic-independent-of-framework.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from screening.agent.extraction import Extraction
from screening.agent.reply import Reply
from screening.vocab import Language

FailureKind = Literal[
    "connection",
    "timeout",
    "rate_limited",
    "overloaded",
    "bad_output",
    "max_tokens",
    "refusal",
    "client_error",
    "budget_spent",
]


@dataclass(frozen=True)
class Attempt:
    """One try at one call, for the turn trace. Reason codes only, never message text."""

    call: Literal["extract", "reply"]
    model: str
    attempt: int
    ms: int
    result: Literal["ok"] | FailureKind
    input_tokens: int | None = None  # None when no reply arrived (a timeout, an API error)
    output_tokens: int | None = None
    cache_read_tokens: int | None = None  # prompt-cache hits, billed below the input price
    cache_write_tokens: int | None = None  # prompt-cache writes, billed above it


@dataclass
class CallResult[T]:
    value: T | None
    attempts: list[Attempt] = field(default_factory=list)
    failure: FailureKind | None = None
    alert: bool = False  # True for failures a retry can't fix (auth, billing, bad request).


@dataclass(frozen=True)
class ExtractRequest:
    message: str
    asked: dict[str, Any] | None  # the step the message answers: id, kind, options
    known: dict[str, Any]  # fields already known, so "the same as before" can be read
    history: list[dict[str, str]]  # recent messages, oldest first: {"role", "text"}
    today: str
    country: str
    language: str
    # Open memory items, so the model can name the id of one this message changes or settles.
    memory: list[dict[str, Any]] = field(default_factory=list)
    # The call times they can pick from, or the call they have. None when it can't be about one.
    call: dict[str, Any] | None = None


@dataclass(frozen=True)
class ReplyRequest:
    step: dict[str, Any]  # id, kind, options, reask reason, outcome
    parts: dict[str, str]  # exact text code will insert, for the model to see
    placeholders: list[str]  # which {placeholders} the text may use
    allowed_facts: dict[str, list[str]]
    memory: dict[str, Any]
    history: list[dict[str, str]]
    language: Language
    country: str
    max_chars: int
    they_asked: list[str] = field(default_factory=list)  # questions in their latest message
    fix: list[str] = field(default_factory=list)  # hints after a failed check


class ModelGateway(Protocol):
    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]: ...

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]: ...
