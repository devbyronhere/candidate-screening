"""The model call ladder, against a fake SDK client (gate item 6: no crash on timeouts or bad
output)."""

from __future__ import annotations

import anthropic
from pydantic import BaseModel

from conftest import make_settings
from fakes import FakeClient, message, status_error, timeout_error
from screening.llm.caller import ModelCaller

SETTINGS = make_settings()


class Answer(BaseModel):
    value: str


def _prompt(feedback: str | None) -> str:
    return "hola" + (f" [{feedback}]" if feedback else "")


async def _run(outcomes, budget=60.0, settings=SETTINGS):
    client = FakeClient(outcomes)
    result = await ModelCaller(client, settings).call("extract", Answer, "sys", _prompt, budget)
    return result, client.messages.calls


async def test_first_try_ok_sends_the_settings():
    result, calls = await _run([message(Answer(value="x"))])
    assert result.value == Answer(value="x")
    assert [a.result for a in result.attempts] == ["ok"]
    call = calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["max_tokens"] == 1024
    assert call["output_format"] is Answer
    assert call["output_config"] == {"effort": "medium"}
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "temperature" not in call


async def test_timeout_falls_back_to_sonnet():
    result, calls = await _run([timeout_error(), message(Answer(value="y"))])
    assert result.value == Answer(value="y")
    assert [c["model"] for c in calls] == ["claude-haiku-5-5", "claude-sonnet-5-6"]
    assert [a.result for a in result.attempts] == ["timeout", "ok"]


async def test_bad_output_retries_once_with_feedback_then_falls_back():
    result, calls = await _run(
        [message(None, "schema_enforcement_failed"), message(None), message(Answer(value="z"))]
    )
    assert result.value == Answer(value="z")
    assert [c["model"] for c in calls] == ["claude-haiku-5-5"] * 2 + ["claude-sonnet-5-6"]
    assert "did not match" in calls[1]["messages"][0]["content"]


async def test_max_tokens_retries_with_a_bigger_budget():
    result, calls = await _run([message(None, "max_tokens"), message(Answer(value="ok"))])
    assert result.value is not None
    assert [c["max_tokens"] for c in calls] == [1024, 2048]


async def test_refusal_goes_straight_to_the_fallback():
    result, calls = await _run([message(None, "refusal"), message(Answer(value="ok"))])
    assert result.value is not None
    assert [c["model"] for c in calls] == ["claude-haiku-5-5", "claude-sonnet-5-6"]


async def test_overloaded_then_fallback_fails_too_gives_up_without_crashing():
    errors = [
        status_error(anthropic.InternalServerError, 529),
        status_error(anthropic.RateLimitError, 429),
    ]
    result, _ = await _run(errors)
    assert result.value is None
    assert result.failure == "rate_limited"
    assert not result.alert


async def test_auth_error_alerts_and_does_not_try_the_fallback():
    result, calls = await _run([status_error(anthropic.AuthenticationError, 401)])
    assert result.value is None
    assert (result.failure, result.alert) == ("client_error", True)
    assert len(calls) == 1


async def test_spent_budget_stops_before_calling():
    result, calls = await _run([message(Answer(value="x"))], budget=0.5)
    assert result.failure == "budget_spent"
    assert calls == []


async def test_per_try_timeout_never_exceeds_what_is_left_of_the_budget():
    _, calls = await _run([message(Answer(value="x"))], budget=12.0)
    timeout = calls[0]["timeout"]
    assert timeout.read <= 12.0
    assert timeout.connect == 5
