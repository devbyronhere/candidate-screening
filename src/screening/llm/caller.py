"""One model call with the failure ladder (docs/decisions/model-timeouts-and-fallback.md).

    main model ─(SDK: 1 retry on network, timeout, 429, 5xx)─► fallback model once ─► give up
       ├ bad output (bad JSON, schema miss): 1 retry, told what was wrong
       ├ ran out of output tokens: 1 retry with llm_retry_max_tokens
       ├ refusal: straight to the fallback model
       └ 400, 401, 402, 403, 404: give up with an alert, a retry fails the same way

Every try is recorded as an Attempt with a reason code, never message text. The whole ladder
stays inside the budget the turn hands it.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from screening.agent.gateway import Attempt, CallResult, FailureKind
from screening.clock import Stopwatch
from screening.settings import Settings

# Refusals and schema misses arrive as a normal 200 with these stop reasons.
_STOP_OK = "end_turn"
_STOP_MAX_TOKENS = "max_tokens"
_STOP_REFUSAL = "refusal"

_BAD_OUTPUT_FEEDBACK = "it did not match the JSON schema. Return every field, null if unknown."
_MIN_TRY_SECONDS = 1.0  # Below this a call can't finish, so don't start one.


class MessagesAPI(Protocol):
    # A read-only callable rather than a method, so the SDK's parse (explicit keyword
    # parameters) and the test fakes (**kwargs) both fit.
    @property
    def parse(self) -> Callable[..., Awaitable[Any]]: ...


class AnthropicLike(Protocol):
    @property
    def messages(self) -> MessagesAPI: ...


def make_client(settings: Settings) -> anthropic.AsyncAnthropic:
    """The real client. Credentials come from the environment or ``ant auth login``."""
    return anthropic.AsyncAnthropic(
        max_retries=settings.llm_max_retries,
        timeout=anthropic.Timeout(
            settings.llm_timeout_seconds, connect=settings.llm_connect_timeout_seconds
        ),
    )


def classify(error: Exception) -> tuple[FailureKind, bool]:
    """Map an SDK error to a failure kind, and whether it needs an alert (no point retrying)."""
    if isinstance(error, anthropic.APITimeoutError):
        return "timeout", False
    if isinstance(error, anthropic.APIConnectionError):
        return "connection", False
    if isinstance(error, anthropic.RateLimitError):
        return "rate_limited", False
    if isinstance(error, anthropic.InternalServerError):
        return "overloaded", False
    if isinstance(
        error,
        (
            anthropic.BadRequestError,
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            anthropic.PaymentRequiredError,
            anthropic.NotFoundError,
        ),
    ):
        return "client_error", True
    if isinstance(error, anthropic.APIStatusError):
        return "overloaded", False
    return "bad_output", False


class ModelCaller:
    def __init__(self, client: AnthropicLike, settings: Settings) -> None:
        self._client = client
        self._settings = settings

    async def call[T: BaseModel](
        self,
        name: str,
        output_type: type[T],
        system: str,
        user_message: Any,
        budget_seconds: float,
    ) -> CallResult[T]:
        """``user_message`` is a function from optional feedback text to the message text."""
        s = self._settings
        stopwatch = Stopwatch()
        attempts: list[Attempt] = []
        failure: FailureKind = "budget_spent"
        for model in (s.llm_model, s.llm_fallback_model):
            bad_output_left = s.llm_bad_output_retries
            max_tokens = s.llm_max_tokens
            raised_tokens = False
            feedback: str | None = None
            number = 0
            while True:
                remaining = budget_seconds - stopwatch.elapsed()
                if remaining < _MIN_TRY_SECONDS:
                    return CallResult(None, attempts, "budget_spent")
                number += 1
                started = stopwatch.elapsed()

                def record(result: Any, model: str = model, n: int = number, t: float = started):
                    ms = int((stopwatch.elapsed() - t) * 1000)
                    attempts.append(Attempt(name, model, n, ms, result))  # type: ignore[arg-type]

                try:
                    message = await self._client.messages.parse(
                        model=model,
                        max_tokens=max_tokens,
                        system=[
                            {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
                        ],
                        messages=[{"role": "user", "content": user_message(feedback)}],
                        output_format=output_type,
                        output_config={"effort": s.llm_effort},
                        timeout=anthropic.Timeout(
                            min(s.llm_timeout_seconds, remaining),
                            connect=s.llm_connect_timeout_seconds,
                        ),
                    )
                except (
                    ValidationError,
                    json.JSONDecodeError,
                    anthropic.APIResponseValidationError,
                ):
                    kind: FailureKind = "bad_output"
                except anthropic.AnthropicError as error:
                    kind, alert = classify(error)
                    record(kind)
                    if alert:
                        return CallResult(None, attempts, kind, alert=True)
                    failure = kind
                    break
                else:
                    stop = getattr(message, "stop_reason", None)
                    parsed = getattr(message, "parsed_output", None)
                    if stop == _STOP_OK and isinstance(parsed, output_type):
                        record("ok")
                        return CallResult(parsed, attempts)
                    if stop == _STOP_REFUSAL:
                        record("refusal")
                        failure = "refusal"
                        break
                    if stop == _STOP_MAX_TOKENS:
                        record("max_tokens")
                        failure = "max_tokens"
                        if raised_tokens:
                            break
                        raised_tokens = True
                        max_tokens = s.llm_retry_max_tokens
                        continue
                    kind = "bad_output"  # schema_enforcement_failed, no parsed output, etc.

                record(kind)
                failure = kind
                if bad_output_left <= 0:
                    break
                bad_output_left -= 1
                feedback = _BAD_OUTPUT_FEEDBACK
        return CallResult(None, attempts, failure)
