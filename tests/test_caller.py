"""The model call ladder, against a fake SDK client (gate item 6: no crash on timeouts or bad
output)."""

from __future__ import annotations

from types import SimpleNamespace

import anthropic
from pydantic import BaseModel

from conftest import make_settings
from fakes import FakeClient, message, status_error, text_message, timeout_error
from screening.llm.caller import ModelCaller

SETTINGS = make_settings()


class Answer(BaseModel):
    value: str


def _prompt(feedback: str | None) -> str:
    return "hola" + (f" [{feedback}]" if feedback else "")


async def _run(outcomes, budget=60.0, settings=SETTINGS, name="reply"):
    """``reply`` gets its schema enforced on both models; ``extract`` sends it in the prompt."""
    client = FakeClient(outcomes)
    result = await ModelCaller(client, settings).call(name, Answer, "sys", _prompt, budget)
    return result, client.messages.calls


async def test_a_schema_in_the_prompt_is_read_and_checked_in_code():
    result, calls = await _run([text_message('{"value": "x"}')], name="extract")
    assert result.value == Answer(value="x")
    call = calls[0]
    assert call["method"] == "create"
    assert "output_format" not in call
    assert call["system"][0]["text"].startswith("sys")
    assert '"value"' in call["system"][0]["text"]  # the schema itself
    assert call["output_config"] == {"effort": "medium"}


async def test_each_attempt_records_its_tokens_when_a_reply_arrived():
    reply = text_message("not json")
    reply.usage = SimpleNamespace(input_tokens=900, output_tokens=40)
    result, _ = await _run([reply, timeout_error(), timeout_error()], name="extract")
    tokens = [(a.input_tokens, a.output_tokens) for a in result.attempts]
    assert tokens[0] == (900, 40)
    assert tokens[1:] == [(None, None), (None, None)]


async def test_a_code_fence_around_the_json_is_tolerated():
    result, _ = await _run([text_message('```json\n{"value": "x"}\n```')], name="extract")
    assert result.value == Answer(value="x")


async def test_prompted_bad_json_retries_with_feedback_then_falls_back_enforced():
    outcomes = [
        text_message("Sure! Here you go"),
        text_message('{"wrong": 1}'),
        message(Answer(value="z")),
    ]
    result, calls = await _run(outcomes, name="extract")
    assert result.value == Answer(value="z")
    assert [(c["method"], c["model"]) for c in calls] == [
        ("create", "claude-haiku-5-5"),
        ("create", "claude-haiku-5-5"),
        ("parse", "claude-sonnet-5-6"),
    ]
    assert "did not match" in calls[1]["messages"][0]["content"]
    assert calls[2]["output_format"] is Answer
    assert [a.result for a in result.attempts] == ["bad_output", "bad_output", "ok"]


async def test_prompted_refusal_still_goes_to_the_fallback():
    result, calls = await _run(
        [text_message("", "refusal"), message(Answer(value="ok"))], name="extract"
    )
    assert result.value is not None
    assert [c["method"] for c in calls] == ["create", "parse"]


async def test_the_extraction_is_sent_in_the_prompt_by_default():
    assert SETTINGS.llm_schema_in_prompt_calls == ["extract"]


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
