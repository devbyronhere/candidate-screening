"""A made-up sample candidate is never messaged, even with a Twilio account connected. Each way out
is walked twice: for a real candidate it must reach the fake Twilio, or the test proves nothing."""

from __future__ import annotations

import ast
import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlmodel import Session, select

from fakes import FakeGateway
from screening import sign_off
from screening.clock import FixedClock
from screening.db import session_scope
from screening.models import Candidate, Event, Message
from screening.scheduler import make_senders
from screening.seed import seed
from screening.sending import Outbound, SendResult, send_safely
from screening.settings import REPO_ROOT, load_settings
from screening.store import candidates as store
from screening.store import sign_offs
from screening.vocab import Status
from test_scheduler import NAME, PHONE, T0, World
from test_twilio import FakeTwilio

both = pytest.mark.parametrize("is_sample", [True, False], ids=["sample", "real"])


class Phone(FakeTwilio):
    """A Twilio account that fails the test if a sample candidate is ever messaged."""

    def __init__(self, is_sample: bool) -> None:
        super().__init__()
        self.is_sample = is_sample

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.is_sample:
            # Not an Exception, which the senders would turn into a failed send.
            pytest.fail(f"Twilio was called for a sample candidate: {request.url}")
        if request.method == "GET":
            return httpx.Response(200, json={"messages": []})
        return httpx.Response(201, json={"sid": "SMout"})


class Connected(World):
    """One candidate, with the senders the live app runs with."""

    def __init__(self, engine, is_sample: bool, **overrides) -> None:
        settings = load_settings(overrides={"text_sender": "twilio", **overrides})
        super().__init__(engine, settings)
        self.is_sample = is_sample
        self.twilio = Phone(is_sample)
        self.senders = make_senders(settings, self.twilio.client(settings))
        with session_scope(engine) as session:
            store.get_or_create(session, PHONE, settings, self.clock, is_sample=is_sample)

    def check(self, new: list[Message]) -> None:
        """Every new message is stored, and labelled by whether it could go."""
        assert new
        if self.is_sample:
            assert {(m.status, m.sent_via, m.cost_usd) for m in new} == {("sample", "sample", None)}
            assert self.twilio.requests == []
        else:
            assert {m.status for m in new} <= {"sent", "simulated"}


@both
async def test_replies_and_nudges(engine, is_sample):
    world = Connected(engine, is_sample)
    await world.start()
    world.check(world.outbound())
    before = len(world.outbound())
    outcomes = await world.wait(timedelta(days=10))
    assert {o.phase for o in outcomes if o.outcome == "sent"} == {"in_window", "outside_window"}
    world.check(world.outbound()[before:])
    assert bool(world.twilio.requests) != is_sample


@both
async def test_retries_and_the_giving_up_message(engine, is_sample):
    world = Connected(engine, is_sample)
    await world.say("hola")
    calls = len(world.twilio.requests)
    delays = world.settings.stalled_turn_retry_minutes
    world.gateway.extractions.extend([None] * (len(delays) + 1))
    await world.inbound(NAME, "SM-stall")
    await world.wait(timedelta(minutes=max(delays) + 1))
    hold_and_gave_up = world.outbound()[1:]
    assert len(hold_and_gave_up) == 2
    world.check(hold_and_gave_up)
    assert (len(world.twilio.requests) > calls) != is_sample


@both
async def test_the_holding_message_of_a_slow_turn(engine, is_sample):
    world = Connected(engine, is_sample, holding_message_after_seconds=0.01)

    class Slow(FakeGateway):
        async def extract(self, request, budget_seconds):
            await asyncio.sleep(0.1)
            return await super().extract(request, budget_seconds)

    world.gateway = Slow()
    await world.say("hola")
    assert len(world.outbound()) == 2
    world.check(world.outbound())
    assert bool(world.twilio.requests) != is_sample


async def press_confirm(engine, candidate_id: int, senders, settings, clock) -> str:
    """Open the candidate and confirm what the page shows. Returns the way the notice went."""
    with Session(engine) as session:
        row = store.get_candidate(session, candidate_id)
        review = sign_off.open_review(session, row, settings, clock)
        seen = sign_off.seen_now(session, row)
    assert review is not None
    assert review.notice is not None
    result = await sign_off.confirm(
        engine, candidate_id, recruiter="ana", seen=seen, shown_notice=review.notice.fingerprint,
        senders=senders, settings=settings, clock=clock,
    )  # fmt: skip
    assert result == "done"
    return review.notice.route


@both
@pytest.mark.parametrize("hours", [1, 30], ids=["window-open", "window-closed"])
async def test_the_rejection_notice(engine, is_sample, hours):
    world = Connected(engine, is_sample)
    await world.say("hola")
    world.twilio.requests.clear()
    with session_scope(engine) as session:
        row = store.get_candidate(session, world.candidate_id)
        state = store.load_state(session, world.candidate_id)
        state.status = Status.NOT_ELIGIBLE
        store.save_state(session, row, state, world.settings, world.clock)
    world.advance(timedelta(hours=hours))
    route = await press_confirm(engine, world.candidate_id, world.senders, world.settings,
                                world.clock)  # fmt: skip
    assert route == ("message" if hours == 1 else "template")
    world.check(world.outbound()[1:])
    assert bool(world.twilio.requests) == (not is_sample and route == "message")
    if is_sample:
        with Session(engine) as session:
            made = sign_offs.latest(session, world.candidate_id)
        assert made is not None
        assert made.notice == "sample"


@both
@pytest.mark.parametrize("notice", ["failed", "sending"], ids=["failed", "cut-off"])
async def test_trying_a_notice_again(engine, is_sample, notice):
    """For one that was cut off, Twilio's log is asked first, but never about a sample."""
    world = Connected(engine, is_sample)
    await world.say("hola")
    with session_scope(engine) as session:
        row = store.get_candidate(session, world.candidate_id)
        state = store.load_state(session, world.candidate_id)
        state.status = Status.NOT_ELIGIBLE
        store.save_state(session, row, state, world.settings, world.clock)
    await press_confirm(engine, world.candidate_id, world.senders, world.settings, world.clock)
    world.twilio.requests.clear()
    with session_scope(engine) as session:
        made = sign_offs.latest(session, world.candidate_id)
        assert made is not None
        assert made.id is not None
        sign_offs.set_notice(session, made.id, notice)
        row = store.get_candidate(session, world.candidate_id)
        untold = sign_off.open_retry(session, row, world.settings, world.clock)
        seen = sign_off.seen_now(session, row)
    assert untold is not None
    result = await sign_off.retry_notice(
        engine, world.candidate_id, recruiter="ana", seen=seen, shown_try=untold.token,
        shown_notice=untold.notice.fingerprint, checked=True, senders=world.senders,
        settings=world.settings, clock=world.clock,
    )  # fmt: skip
    assert result == "done"
    world.check(world.outbound()[2:])
    methods = [r.method for r in world.twilio.requests]
    asked = ["GET"] if notice == "sending" else []
    assert methods == ([] if is_sample else [*asked, "POST"])
    if asked:
        with session_scope(engine) as session:
            events = sign_offs.notice_events(session, world.candidate_id)
            [arrival] = [e.detail["arrival"] for e in events if e.kind == sign_offs.NOTICE_RETRIED]
        assert arrival == ("sample" if is_sample else "not_there")


async def test_a_blocked_message_to_a_sample_is_not_sent_either():
    class Never:
        name = "twilio"

        async def send(self, message: Outbound) -> SendResult:
            pytest.fail("a sender was called for a sample candidate")

    delivery = await send_safely(Never(), Outbound(to=PHONE, text="{oops}"), is_sample=True,
                                 safe_text="Gracias.")  # fmt: skip
    assert (delivery.text, delivery.blocked, delivery.result.status) == ("Gracias.", True, "sample")


async def test_every_seeded_candidate_is_marked_and_confirming_their_drafts_is_safe(engine):
    settings = load_settings(overrides={"text_sender": "twilio"})
    clock = FixedClock(T0)
    await seed(engine, settings, clock.now())
    twilio = Phone(is_sample=True)
    senders = make_senders(settings, twilio.client(settings))
    with Session(engine) as session:
        rows = session.exec(select(Candidate)).all()
        assert all(r.is_sample for r in rows)
        # No number in Spain or Mexico starts with 0 after the country code.
        assert all(r.phone.startswith(("whatsapp:+340", "whatsapp:+520")) for r in rows)
        drafts = [r.id for r in sign_offs.waiting(session, limit=10) if r.id is not None]
    routes = {await press_confirm(engine, i, senders, settings, clock) for i in drafts}
    assert routes == {"message", "template"}
    assert twilio.requests == []
    with Session(engine) as session:
        sent = session.exec(select(Message).where(Message.direction == "out")).all()
        assert {m.sent_via for m in sent} == {"sample"}
        notices = session.exec(select(Event).where(Event.kind == "rejection_notice")).all()
        assert [e.detail["status"] for e in notices] == ["sample"] * len(drafts)


def test_nothing_calls_a_sender_except_send_safely():
    """The mark is checked in one place, so no other code may reach a sender or Twilio's send."""
    src = REPO_ROOT / "src" / "screening"
    allowed = {
        ("sending.py", "send"),  # send_safely
        ("evals/runner.py", "send"),  # a wrapper that counts, itself called by send_safely
        ("twilio_api.py", "send_message"),  # TwilioSender
    }
    found = {
        (path.relative_to(src).as_posix(), node.func.attr)
        for path in src.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ("send", "send_message")
    }
    assert found == allowed
