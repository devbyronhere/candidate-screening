"""The model call ladder, against a fake SDK client (gate item 6: no crash on timeouts or bad
output)."""

from __future__ import annotations

import asyncio

import anthropic
import pytest
from pydantic import BaseModel

import screening.llm.caller as caller_module
from conftest import make_settings
from fakes import FakeClient, message, status_error, text_message, timeout_error
from screening.agent.extraction import Extraction
from screening.agent.reply import Reply
from screening.llm.caller import CallName, ModelCaller, enforced_schema, make_client

SETTINGS = make_settings()
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-6"
# ``reply`` gets its schema enforced on both models; ``extract`` sends it in the prompt on the
# main model. The ladder must be the same for both.
BOTH_CALLS = pytest.mark.parametrize("name", ["extract", "reply"])


class Answer(BaseModel):
    value: str


class FakeTime:
    """A clock that only moves when a call or a wait says so."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def time(monkeypatch) -> FakeTime:
    fake = FakeTime()

    class FakeStopwatch:
        def __init__(self) -> None:
            self.started = fake.now

        def elapsed(self) -> float:
            return fake.now - self.started

    monkeypatch.setattr(caller_module, "Stopwatch", FakeStopwatch)
    return fake


def _prompt(feedback: str | None) -> str:
    return "hola" + (f" [{feedback}]" if feedback else "")


async def _run(outcomes, budget=60.0, settings=SETTINGS, name: CallName = "reply", time=None):
    client = FakeClient(outcomes)
    if time is not None:  # a timeout takes as long as the timeout it was given
        play = client.messages.create

        async def create(**kwargs):
            try:
                return await play(**kwargs)
            except anthropic.APITimeoutError:
                time.now += kwargs["timeout"].read
                raise

        client.messages.create = create
    sleep = time.sleep if time is not None else FakeTime().sleep
    caller = ModelCaller(client, settings, sleep=sleep)
    result = await caller.call(name, Answer, "sys", _prompt, budget)
    assert not client.messages.outcomes, "not every scripted outcome was used"
    return result, client.messages.calls


def _models(calls) -> list[str]:
    return [c["model"] for c in calls]


# --- What is sent ---------------------------------------------------------------------------


async def test_a_schema_in_the_prompt_is_read_and_checked_in_code():
    result, calls = await _run([text_message('{"value": "x"}')], name="extract")
    assert result.value == Answer(value="x")
    call = calls[0]
    assert call["output_config"] == {"effort": "medium"}  # nothing enforced
    assert call["system"][0]["text"].startswith("sys")
    assert '"value"' in call["system"][0]["text"]  # the schema itself


async def test_first_try_ok_sends_the_settings():
    result, calls = await _run([message(Answer(value="x"))])
    assert result.value == Answer(value="x")
    assert [a.result for a in result.attempts] == ["ok"]
    call = calls[0]
    assert call["model"] == HAIKU
    assert call["max_tokens"] == SETTINGS.llm_max_tokens
    assert call["output_config"] == {"effort": "medium", "format": enforced_schema(Answer)}
    assert call["system"] == [
        {"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}
    ]
    assert "temperature" not in call


@pytest.mark.parametrize("output_type", [Extraction, Reply])
def test_the_enforced_schemas_close_every_object(output_type):
    """The API refuses an enforced schema with an open object, so the fallback would 400."""

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for value in node.values():
                yield from objects(value)
        elif isinstance(node, list):
            for value in node:
                yield from objects(value)

    schema = enforced_schema(output_type)
    assert schema["type"] == "json_schema"
    found = list(objects(schema["schema"]))
    assert found
    assert all(node["additionalProperties"] is False for node in found)


async def test_the_extraction_is_sent_in_the_prompt_by_default():
    assert SETTINGS.llm_schema_in_prompt_calls == ["extract"]


def test_the_sdk_never_retries_on_its_own(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    assert make_client(SETTINGS).max_retries == 0


async def test_each_attempt_records_its_tokens_when_a_reply_arrived():
    reply = text_message("not json", tokens_in=900, tokens_out=40)
    outcomes = [reply, timeout_error(), timeout_error(), timeout_error()]
    result, _ = await _run(outcomes, name="extract")
    tokens = [(a.input_tokens, a.output_tokens) for a in result.attempts]
    assert tokens == [(900, 40), (None, None), (None, None), (None, None)]
    assert [(a.model, a.attempt) for a in result.attempts] == [
        (HAIKU, 1), (HAIKU, 2), (HAIKU, 3), (SONNET, 1),
    ]  # fmt: skip


async def test_a_code_fence_around_the_json_is_tolerated():
    result, _ = await _run([text_message('```json\n{"value": "x"}\n```')], name="extract")
    assert result.value == Answer(value="x")


# --- Each kind of failure reaches its own rung ----------------------------------------------


@BOTH_CALLS
async def test_bad_output_retries_once_with_feedback_then_falls_back_enforced(name):
    outcomes = [
        text_message("Sure! Here you go"),
        text_message('{"wrong": 1}'),
        message(Answer(value="z")),
    ]
    result, calls = await _run(outcomes, name=name)
    assert result.value == Answer(value="z")
    assert _models(calls) == [HAIKU, HAIKU, SONNET]
    assert "did not match" in calls[1]["messages"][0]["content"]
    assert calls[2]["output_config"]["format"] == enforced_schema(Answer)
    assert calls[2]["system"][0]["text"] == "sys"
    assert [a.result for a in result.attempts] == ["bad_output", "bad_output", "ok"]


@BOTH_CALLS
async def test_a_reply_cut_off_by_max_tokens_retries_with_a_bigger_budget(name):
    cut_off = text_message('{"value": "x', "max_tokens")
    result, calls = await _run([cut_off, message(Answer(value="ok"))], name=name)
    assert result.value == Answer(value="ok")
    assert [a.result for a in result.attempts] == ["max_tokens", "ok"]
    assert _models(calls) == [HAIKU, HAIKU]
    assert [c["max_tokens"] for c in calls] == [
        SETTINGS.llm_max_tokens,
        SETTINGS.llm_retry_max_tokens,
    ]
    assert "did not match" not in calls[1]["messages"][0]["content"]


@BOTH_CALLS
async def test_running_out_of_tokens_twice_goes_to_the_fallback_with_the_bigger_budget(name):
    cut_off = text_message("", "max_tokens")  # all of it went on thinking
    result, calls = await _run([cut_off, cut_off, message(Answer(value="ok"))], name=name)
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, HAIKU, SONNET]
    assert calls[2]["max_tokens"] == SETTINGS.llm_retry_max_tokens


@BOTH_CALLS
@pytest.mark.parametrize("text", ["", "I can't help with that."])
async def test_a_refusal_goes_straight_to_the_fallback(name, text):
    outcomes = [text_message(text, "refusal"), message(Answer(value="ok"))]
    result, calls = await _run(outcomes, name=name)
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, SONNET]
    assert [a.result for a in result.attempts] == ["refusal", "ok"]


@BOTH_CALLS
async def test_a_timeout_retries_once_and_leaves_the_fallback_half_the_time_left(name, time):
    outcomes = [timeout_error(), timeout_error(), message(Answer(value="y"))]
    result, calls = await _run(outcomes, name=name, time=time)
    assert result.value == Answer(value="y")
    assert _models(calls) == [HAIKU, HAIKU, SONNET]
    assert [c["timeout"].read for c in calls] == [30, 15, 15]  # 60 in all
    assert [a.result for a in result.attempts] == ["timeout", "timeout", "ok"]
    assert [a.ms for a in result.attempts] == [30_000, 15_000, 0]


async def test_an_overloaded_api_goes_straight_to_the_fallback():
    overloaded = status_error(anthropic.InternalServerError, 529)
    result, calls = await _run([overloaded, message(Answer(value="ok"))])
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, SONNET]


async def test_a_rate_limit_waits_as_asked_then_retries(time):
    limited = status_error(anthropic.RateLimitError, 429, {"retry-after": "3"})
    result, calls = await _run([limited, message(Answer(value="ok"))], time=time)
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, HAIKU]
    assert time.slept == [3]


@pytest.mark.parametrize("headers", [{}, {"retry-after": "45"}, {"retry-after": "soon"}])
async def test_a_rate_limit_with_no_wait_or_a_long_one_goes_to_the_fallback(headers, time):
    limited = status_error(anthropic.RateLimitError, 429, headers)
    result, calls = await _run([limited, message(Answer(value="ok"))], time=time)
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, SONNET]
    assert time.slept == []


@pytest.mark.parametrize(
    ("outcome", "failure"),
    [
        (text_message("not json"), "bad_output"),
        (text_message("{", "max_tokens"), "max_tokens"),
        (text_message("", "refusal"), "refusal"),
        (timeout_error(), "timeout"),
        (status_error(anthropic.RateLimitError, 429, {"retry-after": "1"}), "rate_limited"),
    ],
)
async def test_the_fallback_model_gets_one_try(outcome, failure):
    overloaded = status_error(anthropic.InternalServerError, 529)
    result, calls = await _run([overloaded, outcome])
    assert _models(calls) == [HAIKU, SONNET]
    assert (result.value, result.failure, result.alert) == (None, failure, False)


async def test_auth_error_alerts_and_does_not_try_the_fallback():
    result, calls = await _run([status_error(anthropic.AuthenticationError, 401)])
    assert result.value is None
    assert (result.failure, result.alert) == ("client_error", True)
    assert len(calls) == 1


async def test_a_missing_api_key_alerts_instead_of_crashing(monkeypatch):
    """The SDK raises its own TypeError for this, on the first call."""
    client = make_client(SETTINGS)
    monkeypatch.setattr(client, "api_key", None)
    monkeypatch.setattr(client, "auth_token", None)
    monkeypatch.setattr(client, "_token_cache", None)
    result = await ModelCaller(client, SETTINGS).call("reply", Answer, "sys", _prompt, 60.0)
    assert (result.value, result.failure, result.alert) == (None, "client_error", True)
    assert [a.result for a in result.attempts] == ["client_error"]


async def test_an_unexpected_error_goes_down_the_ladder(caplog):
    outcomes = [RuntimeError("secret words"), RuntimeError("secret words"),
                message(Answer(value="ok"))]  # fmt: skip
    result, calls = await _run(outcomes)
    assert result.value == Answer(value="ok")
    assert _models(calls) == [HAIKU, HAIKU, SONNET]
    assert "secret words" not in caplog.text


async def test_a_reply_that_trickles_in_is_cut_at_the_timeout():
    """The SDK's own timeout starts again with every piece, so it never fires here."""
    settings = make_settings(llm_timeout_seconds=0.05)
    client = FakeClient([])

    async def endless(**_):
        await asyncio.sleep(5)

    client.messages.create = endless
    result = await ModelCaller(client, settings).call("reply", Answer, "sys", _prompt, 60.0)
    assert result.failure == "timeout"
    assert {a.result for a in result.attempts} == {"timeout"}


# --- The budget -----------------------------------------------------------------------------


async def test_spent_budget_stops_before_calling():
    client = FakeClient([message(Answer(value="x"))])
    result = await ModelCaller(client, SETTINGS).call("reply", Answer, "sys", _prompt, 0.5)
    assert result.failure == "budget_spent"
    assert client.messages.calls == []


async def test_a_nearly_spent_budget_goes_to_the_fallback_alone():
    _, calls = await _run([message(Answer(value="x"))], budget=1.5)
    assert _models(calls) == [SONNET]


async def test_a_main_model_try_never_gets_more_than_its_share():
    _, calls = await _run([message(Answer(value="x"))], budget=12.0)
    timeout = calls[0]["timeout"]
    assert timeout.read <= 6.0
    assert timeout.connect == 5
