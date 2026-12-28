"""One model call with the failure ladder (docs/decisions/model-timeouts-and-fallback.md).

    main model ─(SDK: 1 retry on network, timeout, 429, 5xx)─► fallback model once ─► give up
       ├ bad output (bad JSON, schema miss): 1 retry, told what was wrong
       ├ ran out of output tokens: 1 retry with llm_retry_max_tokens
       ├ refusal: straight to the fallback model
       └ 400, 401, 402, 403, 404: give up with an alert, a retry fails the same way

A call named in ``llm_schema_in_prompt_calls`` sends its schema to the main model as
instructions and checks the reply in code, since the schema is too complex to enforce there. The
fallback model always gets the schema enforced.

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
    # Read-only callables rather than methods, so the SDK's (explicit keyword parameters)
    # and the test fakes (**kwargs) both fit.
    @property
    def parse(self) -> Callable[..., Awaitable[Any]]: ...

    @property
    def create(self) -> Callable[..., Awaitable[Any]]: ...


class AnthropicLike(Protocol):
    @property
    def messages(self) -> MessagesAPI: ...


def _cached(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def schema_in_prompt(output_type: type[BaseModel]) -> str:
    """The schema as instructions, for a call whose schema is too complex to enforce.

    Haiku 5.5's enforced JSON outputs cap how complex a schema can be (16 nullable fields, and a
    compiled grammar size limit), and the extraction schema is over both. So the main model
    reads the schema here and ``read_json`` checks the reply with the same Pydantic model.
    """
    schema = json.dumps(output_type.model_json_schema(), ensure_ascii=False)
    return (
        "\n\nReply with one JSON object and nothing else: no prose, no code fence. It must match"
        " this JSON schema exactly, with every field present and null when not stated:\n" + schema
    )


def read_json[T: BaseModel](message: Any, output_type: type[T]) -> T:
    """The reply's text as ``output_type``. Raises ValidationError if it doesn't match."""
    text = "".join(
        block.text for block in message.content if getattr(block, "type", None) == "text"
    ).strip()
    if text.startswith("```"):  # tolerated, though the prompt asks for none
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return output_type.model_validate_json(text)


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

                usage: list[Any] = [None]  # filled once a reply arrives, for its token counts

                def record(
                    result: Any,
                    model: str = model,
                    n: int = number,
                    t: float = started,
                    usage: list[Any] = usage,
                ):
                    ms = int((stopwatch.elapsed() - t) * 1000)
                    tokens_in = getattr(usage[0], "input_tokens", None)
                    tokens_out = getattr(usage[0], "output_tokens", None)
                    cache_read = getattr(usage[0], "cache_read_input_tokens", None)
                    cache_write = getattr(usage[0], "cache_creation_input_tokens", None)
                    attempts.append(
                        Attempt(name, model, n, ms, result, tokens_in, tokens_out,  # type: ignore[arg-type]
                                cache_read, cache_write)
                    )  # fmt: skip

                request: dict[str, Any] = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": user_message(feedback)}],
                    "output_config": {"effort": s.llm_effort},
                    "timeout": anthropic.Timeout(
                        min(s.llm_timeout_seconds, remaining),
                        connect=s.llm_connect_timeout_seconds,
                    ),
                }
                try:
                    if name in s.llm_schema_in_prompt_calls and model == s.llm_model:
                        message = await self._client.messages.create(
                            system=_cached(system + schema_in_prompt(output_type)), **request
                        )
                        usage[0] = getattr(message, "usage", None)
                        stop = getattr(message, "stop_reason", None)
                        parsed = read_json(message, output_type) if stop == _STOP_OK else None
                    else:
                        message = await self._client.messages.parse(
                            system=_cached(system), output_format=output_type, **request
                        )
                        usage[0] = getattr(message, "usage", None)
                        stop = getattr(message, "stop_reason", None)
                        parsed = getattr(message, "parsed_output", None)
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
