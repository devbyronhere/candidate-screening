"""The cost of model calls, and the spend limit per screening
(docs/decisions/claude-calls-json-outputs-two-step.md, cost limit per screening)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlmodel import Session, SQLModel, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.cost import attempt_cost_usd, cost_usd, over_limit
from screening.agent.extraction import Extraction
from screening.agent.gateway import Attempt, CallResult, ExtractRequest, ReplyRequest
from screening.agent.machine import Inbound
from screening.agent.reply import Reply
from screening.agent.wording import Wording
from screening.clock import FixedClock
from screening.conversation import handle_inbound
from screening.db import make_engine
from screening.models import Event
from screening.sending import RecordingSender, Senders, SimulatedTemplateSender
from screening.settings import SettingsError
from screening.store import candidates as store

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
PHONE = "whatsapp:+34600000077"
MILLION = 1_000_000


def _attempt(model: str, tokens_in: int | None, tokens_out: int | None, **cache: int) -> Attempt:
    return Attempt("extract", model, 1, 100, "ok", tokens_in, tokens_out, **cache)


def test_dollars_come_from_tokens_and_each_models_price(settings):
    haiku = _attempt("claude-haiku-5-5", MILLION, MILLION)
    sonnet = _attempt("claude-sonnet-5-6", MILLION, MILLION)
    assert attempt_cost_usd(haiku, settings) == pytest.approx(0.10 + 0.50)
    assert attempt_cost_usd(sonnet, settings) == pytest.approx(2.00 + 10.00)
    small = _attempt("claude-haiku-5-5", 3_000, 200)
    assert attempt_cost_usd(small, settings) == pytest.approx(0.0003 + 0.0001)


def test_cache_reads_and_writes_have_their_own_price(settings):
    cached = _attempt("claude-haiku-5-5", 0, 0, cache_read_tokens=MILLION,
                      cache_write_tokens=MILLION)  # fmt: skip
    assert attempt_cost_usd(cached, settings) == pytest.approx(0.01 + 0.125)


def test_no_token_counts_cost_nothing_and_an_unpriced_model_pays_the_dearest_price(settings):
    assert attempt_cost_usd(_attempt("claude-haiku-5-5", None, None), settings) == 0.0
    assert attempt_cost_usd(_attempt("replay", None, None), settings) == 0.0
    unknown = _attempt("some-new-model", MILLION, 0)
    assert attempt_cost_usd(unknown, settings) == pytest.approx(2.00)


def test_cost_adds_attempts_given_as_traces_store_them(settings):
    old_trace = {"call": "reply", "model": "claude-sonnet-5-6", "attempt": 1, "ms": 5,
                 "result": "ok", "input_tokens": 0, "output_tokens": MILLION}  # fmt: skip
    attempts: list[Any] = [_attempt("claude-haiku-5-5", MILLION, 0), old_trace]
    assert cost_usd(attempts, settings) == pytest.approx(0.10 + 10.00)
    assert not over_limit(1.0, settings)  # the limit itself is allowed
    assert over_limit(1.01, settings)


def test_the_main_and_fallback_models_must_have_a_price():
    only_haiku = {"claude-haiku-5-5": {"input": 0.1, "output": 0.5, "cache_read": 0.01,
                                       "cache_write": 0.125}}  # fmt: skip
    with pytest.raises(SettingsError, match="no price"):
        make_settings(llm_price_usd_per_million_tokens=only_haiku)


# --- At runtime: flag once, never stop -----------------------------------------------------------


@dataclasses.dataclass
class PricedGateway(FakeGateway):
    """The fake model, with every call reporting token counts on the main model."""

    model: str = "claude-haiku-5-5"
    tokens_in: int = 1_000
    tokens_out: int = 200

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        return self._priced(await super().extract(request, budget_seconds))

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return self._priced(await super().reply(request, budget_seconds))

    def _priced[T](self, result: CallResult[T]) -> CallResult[T]:
        result.attempts = [
            dataclasses.replace(a, model=self.model, input_tokens=self.tokens_in,
                                output_tokens=self.tokens_out)
            for a in result.attempts
        ]  # fmt: skip
        return result


@pytest.fixture
def engine(settings, tmp_path: Path):
    engine = make_engine(settings, f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)  # tests only; the app uses Alembic
    yield engine
    engine.dispose()


def _cost_events(engine) -> list[Event]:
    with Session(engine) as session:
        return list(session.exec(select(Event).where(Event.kind == store.COST_LIMIT_FLAG)).all())


async def test_passing_the_limit_flags_the_candidate_once_and_the_chat_goes_on(engine):
    # Each turn is two calls of 1,000 in and 200 out on Haiku: $0.0004 a turn.
    # A $0.001 limit is passed on the third turn.
    settings = make_settings(max_cost_per_screening_usd=0.001)
    gateway = PricedGateway()
    clock = FixedClock(T0)
    senders = Senders(text=RecordingSender(), template=SimulatedTemplateSender(settings))

    async def turn(n: int, extraction: Extraction):
        gateway.extractions.append(extraction)
        clock.advance(timedelta(minutes=1))
        result = await handle_inbound(
            engine, phone=PHONE, inbound=Inbound(text=f"message {n}"), twilio_sid=f"SMcost{n}",
            gateway=gateway, senders=senders, settings=settings, clock=clock,
        )  # fmt: skip
        assert result is not None
        return result

    def flags(candidate_id: int) -> tuple[list[str], list[str]]:
        with Session(engine) as session:
            row = store.get_candidate(session, candidate_id)
            return list(row.flags), store.load_state(session, candidate_id).flags

    first = await turn(1, ex())
    await turn(2, ex(full_name="Lucía Ferrer Gil"))
    assert _cost_events(engine) == []

    await turn(3, ex(age_18_plus=True))
    events = _cost_events(engine)
    assert len(events) == 1
    assert events[0].detail == {"spent_usd": 0.0012, "limit_usd": 0.001}
    row_flags, state_flags = flags(first.candidate_id)
    assert store.COST_LIMIT_FLAG in row_flags
    assert store.COST_LIMIT_FLAG in state_flags

    hold = Wording.default().text("hold", "es", "ES")
    for n in (4, 5):
        later = await turn(n, ex())
        assert later.reply != hold  # never a dead end
        assert not later.stalled
    assert len(_cost_events(engine)) == 1  # fires once, not on every later turn
    assert flags(first.candidate_id)[0].count(store.COST_LIMIT_FLAG) == 1


async def test_spend_is_summed_from_the_stored_turn_traces(engine):
    settings = make_settings()
    gateway = PricedGateway(tokens_in=10_000, tokens_out=1_000)
    senders = Senders(text=RecordingSender(), template=SimulatedTemplateSender(settings))
    gateway.extractions.append(ex())
    result = await handle_inbound(
        engine, phone=PHONE, inbound=Inbound(text="hola"), twilio_sid="SMspend1",
        gateway=gateway, senders=senders, settings=settings, clock=FixedClock(T0),
    )  # fmt: skip
    assert result is not None
    with Session(engine) as session:
        spent = store.spend_usd(session, result.candidate_id, settings)
    assert spent == pytest.approx(2 * (10_000 * 0.10 + 1_000 * 0.50) / MILLION)
    assert _cost_events(engine) == []
