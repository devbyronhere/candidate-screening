"""``screening-seed``: the portal shows the made-up candidates, and nothing ever writes to them."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from fakes import FakeGateway
from screening.clock import FixedClock
from screening.db import session_scope
from screening.scheduler import run_tick
from screening.seed import seed
from screening.sending import RecordingSender, Senders
from screening.store import candidates as store
from screening.store.due import next_due
from screening.web.app import create_app
from test_web import SECRET, log_in, portal_client, recruiters, web_settings  # noqa: F401

# A midweek day, a month end, a leap day and new year's eve: the chats use dates like "in 8 weeks".
DAYS = ["2027-01-13", "2027-01-31", "2028-02-29", "2026-12-31"]
EXPECTED = {
    "Omar Ficticio Vega": "in_progress",
    "Inés Ejemplo Gil": "qualified",
    "Andrés Muestra Soto": "qualified",
    "Bruno": "not_eligible",
    "Nuria Modelo Rey": "not_eligible",
    "Sam Sample Price": "not_now",
    "Valeria Prueba Luna": "not_now",
}


def at(day: str) -> datetime:
    return datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC)


def message_counts(engine) -> list[int]:
    with session_scope(engine) as session:
        ids = [row.id for row in store.list_candidates(session) if row.id is not None]
        return [len(store.transcript(session, i)) for i in ids]


@pytest.mark.parametrize("day", DAYS)
def test_the_statuses_are_the_same_whatever_day_it_runs(engine, settings, day):
    assert asyncio.run(seed(engine, settings, at(day))) == len(EXPECTED)
    with session_scope(engine) as session:
        rows = store.list_candidates(session)
        assert {r.full_name: r.status for r in rows} == EXPECTED
        flags = {r.full_name: r.flags for r in rows}
    assert "reasked:insured_for_rider" in flags["Omar Ficticio Vega"]
    assert "incomplete:full_name" in flags["Bruno"]


def test_it_shows_in_the_portal(engine, web_settings):  # noqa: F811
    now = at(DAYS[0])
    asyncio.run(seed(engine, web_settings, now))
    app = create_app(web_settings, engine, FixedClock(now), session_secret=SECRET)
    with portal_client(app) as client:
        log_in(client)
        page = client.get("/").text
        assert all(name in page for name in EXPECTED)
        with session_scope(engine) as session:
            ines = store.list_candidates(session, search="ines")[0].id
        card = client.get(f"/candidates/{ines}").text
    assert "Status: qualified" in card
    assert "Todo bien" in card
    assert "¿Cuánto se cobra?" in card


def test_no_nudge_retry_or_send_ever_follows(engine, settings):
    now = at(DAYS[0])
    asyncio.run(seed(engine, settings, now))
    with session_scope(engine) as session:
        assert next_due(session) is None
        assert store.unanswered_inbound(session, now - timedelta(days=30)) == []
    before = message_counts(engine)
    sender = RecordingSender()
    for hours in (0, 2, 30, 200):
        clock = FixedClock(now + timedelta(hours=hours))
        senders = Senders(text=sender, template=sender)
        asyncio.run(run_tick(engine, settings, clock, senders, FakeGateway()))
    assert sender.sent == []
    assert message_counts(engine) == before


def test_it_refuses_when_there_are_candidates_already(engine, settings):
    asyncio.run(seed(engine, settings, at(DAYS[0])))
    with pytest.raises(SystemExit, match="already has candidates"):
        asyncio.run(seed(engine, settings, at(DAYS[0])))
    with session_scope(engine) as session:
        assert len(store.list_candidates(session)) == len(EXPECTED)
