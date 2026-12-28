"""One model call with the failure ladder (docs/decisions/model-timeouts-and-fallback.md).

    main model ─(retries by kind of failure)─► fallback model, one try ─► give up
       ├ network or timeout: llm_max_retries
       ├ 429: llm_max_retries, after the wait the API asks for, if it fits
       ├ 529 or 5xx: none, straight to the fallback model
       ├ bad output (bad JSON, schema miss): llm_bad_output_retries, told what was wrong
       ├ ran out of output tokens: once, with llm_retry_max_tokens
       ├ refusal: none, straight to the fallback model
       └ 400, 401, 402, 403, 404 or no API key: give up with an alert, a retry fails the same way

Every retry happens here, never inside the SDK, so each one is counted, traced and kept inside
the budget the turn hands us. A main-model try never gets more than its share of the time left
(``llm_fallback_budget_share`` is kept back), so a slow main model can't starve the fallback.

A call named in ``llm_schema_in_prompt_calls`` sends its schema to the main model as
instructions, since the schema is too complex to enforce there. The fallback model always gets
the schema enforced. Either way the text is only read once the model finished it normally, so a
cut-off or refused reply reaches its own rung instead of looking like bad JSON.

Every try is recorded as an Attempt with a reason code, never message text.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from screening.agent.gateway import Attempt, CallResult, FailureKind
from screening.clock import Stopwatch
from screening.settings import Settings

# Refusals and cut-off replies arrive as a normal 200 with these stop reasons.
_STOP_OK = "end_turn"
_STOP_FAILURES: dict[str, FailureKind] = {"max_tokens": "max_tokens", "refusal": "refusal"}

_BAD_OUTPUT_FEEDBACK = "it did not match the JSON schema. Return every field, null if unknown."
_MIN_TRY_SECONDS = 1.0  # Below this a call can't finish, so don't start one.
# With no API key set the SDK raises a plain TypeError on the first call, not one of its own.
_NO_CREDENTIALS = "Could not resolve authentication method"

log = logging.getLogger(__name__)

CallName = Literal["extract", "reply"]
Sleep = Callable[[float], Awaitable[None]]


class MessagesAPI(Protocol):
    # A read-only callable rather than a method, so the SDK's (explicit keyword parameters)
    # and the test fake's (**kwargs) both fit.
    @property
    def create(self) -> Callable[..., Awaitable[Any]]: ...


class AnthropicLike(Protocol):
    @property
    def messages(self) -> MessagesAPI: ...


@dataclass(frozen=True)
class _Failed:
    kind: FailureKind
    alert: bool = False
    retry_after: float | None = None  # seconds the API asked us to wait, on a 429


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


def enforced_schema(output_type: type[BaseModel]) -> dict[str, Any]:
    """The schema in the form the API enforces while the model writes."""
    return {"type": "json_schema", "schema": anthropic.transform_schema(output_type)}


def read_json[T: BaseModel](message: Any, output_type: type[T]) -> T:
    """The reply's text as ``output_type``. Raises ValidationError if it doesn't match."""
    text = "".join(
        block.text for block in message.content if getattr(block, "type", None) == "text"
    ).strip()
    if text.startswith("```"):  # tolerated, though the prompt asks for none
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return output_type.model_validate_json(text)


def make_client(settings: Settings) -> anthropic.AsyncAnthropic:
    """The real client. Credentials come from the environment or ``ant auth login``.

    The SDK's own retries are off: they'd each get a fresh timeout, outside our budget, and never
    show in the trace."""
    return anthropic.AsyncAnthropic(
        max_retries=0,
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


def _retry_after(error: Exception) -> float | None:
    """How long a 429 asks us to wait. None when it doesn't say, or says it as a date."""
    if not isinstance(error, anthropic.RateLimitError):
        return None
    headers = error.response.headers
    for name, per_second in (("retry-after-ms", 1000), ("retry-after", 1)):
        try:
            return max(0.0, float(headers[name]) / per_second)
        except KeyError, ValueError:
            continue
    return None


class ModelCaller:
    def __init__(
        self, client: AnthropicLike, settings: Settings, *, sleep: Sleep = asyncio.sleep
    ) -> None:
        self._client = client
        self._settings = settings
        self._sleep = sleep

    async def call[T: BaseModel](
        self,
        name: CallName,
        output_type: type[T],
        system: str,
        user_message: Callable[[str | None], str],
        budget_seconds: float,
    ) -> CallResult[T]:
        """``user_message`` is a function from optional feedback text to the message text."""
        s = self._settings
        stopwatch = Stopwatch()
        attempts: list[Attempt] = []

        def main_share() -> float:
            """The most the main model may use now, leaving the fallback its part."""
            left = budget_seconds - stopwatch.elapsed()
            return left * (1 - s.llm_fallback_budget_share)

        async def attempt(
            model: str, timeout: float, max_tokens: int, feedback: str | None
        ) -> T | _Failed:
            return await self._try(name, output_type, system, user_message(feedback), model,
                                   timeout, max_tokens, attempts)  # fmt: skip

        retries = {
            "connection": s.llm_max_retries,
            "timeout": s.llm_max_retries,
            "rate_limited": s.llm_max_retries,
            "bad_output": s.llm_bad_output_retries,
            "max_tokens": 1,  # one try with the larger budget; a third would get the same one
        }
        max_tokens = s.llm_max_tokens
        feedback: str | None = None
        while (timeout := main_share()) >= _MIN_TRY_SECONDS:
            got = await attempt(s.llm_model, timeout, max_tokens, feedback)
            if not isinstance(got, _Failed):
                return CallResult(got, attempts)
            if got.alert:
                return CallResult(None, attempts, got.kind, alert=True)
            if retries.get(got.kind, 0) <= 0:
                break
            retries[got.kind] -= 1
            if got.kind == "rate_limited":
                # No wait given, or one that eats the main model's time: the fallback model has
                # its own limit, so go there instead.
                if got.retry_after is None or got.retry_after > main_share() - _MIN_TRY_SECONDS:
                    break
                await self._sleep(got.retry_after)
            elif got.kind == "bad_output":
                feedback = _BAD_OUTPUT_FEEDBACK
            elif got.kind == "max_tokens":
                max_tokens = s.llm_retry_max_tokens

        remaining = budget_seconds - stopwatch.elapsed()
        if remaining < _MIN_TRY_SECONDS:
            return CallResult(None, attempts, "budget_spent")
        # One try only, so it starts with the larger token budget.
        got = await attempt(s.llm_fallback_model, remaining, s.llm_retry_max_tokens, None)
        if isinstance(got, _Failed):
            return CallResult(None, attempts, got.kind, alert=got.alert)
        return CallResult(got, attempts)

    async def _try[T: BaseModel](
        self,
        name: CallName,
        output_type: type[T],
        system: str,
        user_text: str,
        model: str,
        timeout: float,
        max_tokens: int,
        attempts: list[Attempt],
    ) -> T | _Failed:
        """One request to one model, recorded in ``attempts``."""
        s = self._settings
        output_config: dict[str, Any] = {"effort": s.llm_effort}
        if name in s.llm_schema_in_prompt_calls and model == s.llm_model:
            system += schema_in_prompt(output_type)
        else:
            output_config["format"] = enforced_schema(output_type)
        stopwatch = Stopwatch()
        usage: Any = None
        got: T | _Failed
        limit = min(s.llm_timeout_seconds, timeout)
        try:
            # The SDK's timeout starts again with every piece of the answer that arrives, so a
            # reply that trickles in could outlast it. This one is for the whole try.
            async with asyncio.timeout(limit):
                message = await self._client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=_cached(system),
                    messages=[{"role": "user", "content": user_text}],
                    output_config=output_config,
                    timeout=anthropic.Timeout(
                        limit, connect=min(s.llm_connect_timeout_seconds, timeout)
                    ),
                )
            usage = message.usage
            if message.stop_reason == _STOP_OK:
                got = read_json(message, output_type)
            else:
                got = _Failed(_STOP_FAILURES.get(message.stop_reason, "bad_output"))
        except ValidationError:
            got = _Failed("bad_output")
        except anthropic.AnthropicError as error:
            kind, alert = classify(error)
            got = _Failed(kind, alert, _retry_after(error))
        except TimeoutError:
            got = _Failed("timeout")
        except Exception as error:
            # The last net: whatever breaks in here, the candidate still gets an answer. The type
            # only, since the text could hold part of a message.
            log.error("model call %s raised %s", name, type(error).__name__)
            no_key = isinstance(error, TypeError) and _NO_CREDENTIALS in str(error)
            got = _Failed("client_error", alert=True) if no_key else _Failed("bad_output")
        attempts.append(
            Attempt(
                call=name,
                model=model,
                attempt=1 + sum(a.model == model for a in attempts),
                ms=int(stopwatch.elapsed() * 1000),
                result=got.kind if isinstance(got, _Failed) else "ok",
                input_tokens=getattr(usage, "input_tokens", None),
                output_tokens=getattr(usage, "output_tokens", None),
                cache_read_tokens=getattr(usage, "cache_read_input_tokens", None),
                cache_write_tokens=getattr(usage, "cache_creation_input_tokens", None),
            )
        )
        return got
