"""The database layer: migrations, round trips, idempotent inbound, the recruiter queries."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import StatementError
from sqlmodel import Session, select

from conftest import Chat, ex
from fakes import FakeGateway
from screening.agent.machine import Inbound
from screening.agent.steps import FIELD_OF_STEP
from screening.agent.summary import summary_text
from screening.agent.turn import run_turn
from screening.clock import FixedClock
from screening.db import make_engine, session_scope
from screening.models import Candidate, Event, TurnTrace
from screening.settings import REPO_ROOT
from screening.store import candidates as store
from screening.store.clock_offset import get_offset, set_offset
from screening.vocab import Reason, Status

CLOCK = FixedClock(datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
PHONE = "whatsapp:+34600000001"


def test_migrations_build_the_same_schema_as_the_models(tmp_path: Path):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    for args in (["upgrade", "head"], ["check"], ["downgrade", "base"]):
        _alembic(url, *args)
    assert (tmp_path / "migrated.db").exists()  # the scratch file, not the app's database


def _alembic(url: str, *args: str) -> None:
    done = subprocess.run(  # noqa: S603  (fixed arguments, our own tool)
        [sys.executable, "-m", "alembic", "-x", f"url={url}", *args],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr


def test_sqlite_runs_in_wal_mode_with_foreign_keys(engine):
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_new_candidate_gets_country_from_the_phone_and_a_hashed_phone(engine, settings):
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, "whatsapp:+5215512345678", settings, CLOCK)
        assert (state.country, row.country) == ("MX", "MX")
        assert row.phone_hash != row.phone
        assert len(row.phone_hash) == 64
        again, _ = store.get_or_create(session, "whatsapp:+5215512345678", settings, CLOCK)
        assert again.id == row.id


def test_a_pin_or_a_file_shows_as_a_label_never_blank_or_as_coordinates(engine, settings):
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
        assert row.id is not None
        store.record_inbound(session, row, "", CLOCK, twilio_sid="SM1", pin=(40.4188, -3.7074),
                             attachment="pin")  # fmt: skip
        store.record_inbound(session, row, "", CLOCK, twilio_sid="SM2", media_count=1,
                             attachment="voice")  # fmt: skip
        store.record_inbound(session, row, "mi carnet", CLOCK, twilio_sid="SM3", media_count=1,
                             attachment="document")  # fmt: skip
        store.record_inbound(session, row, "28010", CLOCK, twilio_sid="SM4")
        texts = [m.text for m in store.history(session, row.id, 10)]
        assert texts == ["[location pin]", "[voice note]", "mi carnet [photo or document]",
                         "28010"]  # fmt: skip
        assert [store.shown(m) for m in store.transcript(session, row.id)] == texts


def test_state_round_trips_and_fills_the_filter_columns_and_summary(engine, settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil")
    chat.say(age_18_plus=True)
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    chat.say(location_text="28010")
    chat.say(button="store_all")
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
        store.save_state(session, row, chat.state, settings, CLOCK)
        candidate_id = row.id
    assert candidate_id is not None
    with Session(engine) as session:
        loaded = store.load_state(session, candidate_id)
        assert loaded == chat.state
        row = session.get(Candidate, candidate_id)
        assert row is not None
        assert (row.full_name, row.postcode, row.status) == ("Lucía Ferrer Gil", "28010",
                                                             "in_progress")  # fmt: skip
        assert row.updated_at.tzinfo is not None
        summary = store.get_summary(session, candidate_id)
        assert summary is not None
        assert "Lucía Ferrer Gil" in summary.text
        assert summary.data["fields"]["postcode"] == "28010"


def test_the_summary_has_every_line_a_recruiter_needs(settings):
    state = Chat(settings).state
    f = state.fields
    f.full_name, f.postcode, f.stores_chosen = "Lucía Ferrer Gil", "28010", ["es-chamberi"]
    f.own_vehicle, f.vehicle_type, f.licence_class = True, "moped", "AM"
    f.availability, f.preferred_schedule = "part_time", "evening"
    f.start_date, f.experience_years = date(2027, 4, 5), 2
    f.experience_platforms, f.keep_me = ["glovo"], "yes"
    state.status, state.reason = Status.NOT_NOW, Reason.START_DATE_TOO_FAR
    state.ready_by = date(2027, 3, 6)
    state.flags = ["reasked:full_name", "insurance_not_sure", "incomplete:shift_grid"]
    state.memory.deferred_questions = ["¿Cuánto se cobra?"]
    assert summary_text(state, settings).splitlines() == [
        "Lucía Ferrer Gil (Spain, speaks Spanish)",
        "Status: not now, start date too far, ready by 6 Mar 2027",
        "Vehicle: Moped, licence AM (moped)",
        "Area: 28010, stores: Sazón Chamberí",
        "Availability: Part time, evening",
        "Start: 5 Apr 2027",
        "Experience: 2 years (Glovo)",
        "Still missing, ask on the call: days and shifts",
        "They aren't sure their insurance covers deliveries. Check the policy.",
        "Questions: ¿Cuánto se cobra?",
        "Keep for future openings: yes",
    ]


def test_the_summary_never_shows_a_stored_id(settings):
    state = Chat(settings).state
    f = state.fields
    f.own_vehicle, f.vehicle_type = False, "bicycle"
    f.experience_years, f.experience_platforms = 1, ["other", "uber_eats"]
    f.availability = "full_time"
    state.language = "en"
    state.flags = [f"incomplete:{name}" for name in FIELD_OF_STEP.values()]
    text = summary_text(state, settings)
    assert "Experience: 1 year (another app, Uber Eats)" in text
    assert "Vehicle: Bicycle, not one they can deliver with" in text
    assert "Spain, speaks English" in text
    assert "_" not in text


def test_the_summary_is_plain_with_nothing_answered_or_no_experience(settings):
    state = Chat(settings).state
    assert summary_text(state, settings).splitlines()[1] == "Status: in progress"
    state.fields.experience_years = 0
    assert "Experience: None" in summary_text(state, settings)


def test_a_retried_webhook_is_stored_once(engine, settings):
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
        first = store.record_inbound(session, row, "hola", CLOCK, twilio_sid="SM123")
        second = store.record_inbound(session, row, "hola", CLOCK, twilio_sid="SM123")
        assert first is not None
        assert second is None
        assert row.id is not None
        assert len(store.transcript(session, row.id)) == 1


def test_history_is_oldest_first_and_limited(engine, settings):
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
        for i in range(5):
            store.record_inbound(session, row, f"in {i}", CLOCK, twilio_sid=f"SM{i}")
            store.record_outbound(session, row, f"out {i}", CLOCK, sent_via="test", status="sent")
        assert row.id is not None
        recent = store.history(session, row.id, 3)
        assert [(m.role, m.text) for m in recent] == [
            ("agent", "out 3"), ("candidate", "in 4"), ("agent", "out 4"),
        ]  # fmt: skip


def test_a_test_clock_reset_does_not_scramble_the_chat(engine, settings):
    ahead = FixedClock(CLOCK.now() + timedelta(hours=25))
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
        assert row.id is not None
        for body, clock in [("one", CLOCK), ("two", ahead), ("three", CLOCK)]:
            message = store.record_inbound(session, row, body, clock, twilio_sid=body)
        assert message is not None
        session.flush()
        assert [m.body for m in store.transcript(session, row.id)] == ["one", "two", "three"]
        assert [m.text for m in store.history(session, row.id, 2)] == ["two", "three"]
        assert [m.text for m in store.history_before(session, message, 1)] == ["two"]


def test_an_inbound_message_and_its_time_are_saved_together_or_not_at_all(engine, settings):
    """For a returning candidate nothing is written before the message, and SQLite commits a
    savepoint that comes first: the message would stay with nobody to answer it."""
    with session_scope(engine) as session:
        store.get_or_create(session, PHONE, settings, CLOCK)

    def store_then_fail() -> None:
        with session_scope(engine) as session:
            row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
            assert store.record_inbound(session, row, "hola", CLOCK, twilio_sid="SM1")
            raise RuntimeError("the app died here")

    with pytest.raises(RuntimeError, match="died"):
        store_then_fail()
    with Session(engine) as session:
        assert not store.sid_stored(session, "SM1")


def test_a_full_turn_is_saved_with_its_trace_and_status_event(engine, settings):
    gateway = FakeGateway(extractions=[ex(full_name="Lucía Ferrer Gil")])
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, PHONE, settings, CLOCK)
        state.last_step = "full_name"
        message = store.record_inbound(session, row, "Lucía Ferrer Gil", CLOCK, twilio_sid="SM9")
        assert message is not None
        result = asyncio.run(
            run_turn(state, Inbound(text="Lucía Ferrer Gil"), [], gateway, settings, CLOCK)
        )
        store.save_state(session, row, result.state, settings, CLOCK)
        store.save_trace(session, row, result, step_before="full_name", prompt_version="test",
                         message_id=message.id, clock=CLOCK)  # fmt: skip
    with Session(engine) as session:
        trace = session.exec(select(TurnTrace)).one()
        assert (trace.step_before, trace.step_after) == ("full_name", "age_18_plus")
        assert trace.learned == ["full_name"]
        assert [a["result"] for a in trace.attempts] == ["ok", "ok"]


def test_status_change_is_logged_as_an_event(engine, settings):
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, PHONE, settings, CLOCK)
        state.status = Status.NOT_NOW
        store.save_state(session, row, state, settings, CLOCK)
    with Session(engine) as session:
        kinds = [e.kind for e in session.exec(select(Event)).all()]
        assert kinds == ["candidate_created", "status_changed"]


def test_recruiter_list_filters_by_status_country_and_name(engine, settings):
    with session_scope(engine) as session:
        for phone, name, status in [
            ("whatsapp:+34600000001", "Lucía Ferrer Gil", Status.QUALIFIED),
            ("whatsapp:+34600000002", "Andrés Pérez Mora", Status.NOT_NOW),
            ("whatsapp:+5215500000003", "Sofía Herrera Luna", Status.QUALIFIED),
        ]:
            row, state = store.get_or_create(session, phone, settings, CLOCK)
            state.fields.full_name = name
            state.status = status
            store.save_state(session, row, state, settings, CLOCK)
    with Session(engine) as session:
        qualified = store.list_candidates(session, statuses=["qualified"])
        assert {c.full_name for c in qualified} == {"Lucía Ferrer Gil", "Sofía Herrera Luna"}
        assert [c.full_name for c in store.list_candidates(session, country="MX")] == [
            "Sofía Herrera Luna"
        ]
        assert [c.full_name for c in store.list_candidates(session, search="pérez")] == [
            "Andrés Pérez Mora"
        ]


@pytest.mark.parametrize("query", ["Álvaro", "alvaro", "ALVARO", "peña", "pena", "álv", "o  pe"])
def test_name_search_ignores_accents_and_case(engine, settings, query):
    with session_scope(engine) as session:
        for phone, name in [(PHONE, "Álvaro Peña Gil"), ("whatsapp:+34600000002", "Alba Pérez")]:
            row, state = store.get_or_create(session, phone, settings, CLOCK)
            state.fields.full_name = name
            store.save_state(session, row, state, settings, CLOCK)
    with Session(engine) as session:
        assert [c.full_name for c in store.list_candidates(session, search=query)] == [
            "Álvaro Peña Gil"
        ]
        assert store.list_candidates(session, search="%") == []  # a wildcard is just a character


def test_the_name_search_migration_fills_in_existing_candidates(tmp_path: Path, settings):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    _alembic(url, "upgrade", "a9a85a1728a8")  # the schema before the search column
    engine = make_engine(settings, url)
    old_row = {
        "phone_hash": "h", "country": "ES", "language": "es", "status": "in_progress",
        "flags": "[]", "state": "{}", "created_at": "2027-01-13", "updated_at": "2027-01-13",
    }  # fmt: skip
    names = {"+34600000001": "Álvaro Peña Gil", "+34600000002": None}
    with engine.begin() as connection:
        for phone, name in names.items():
            row = {**old_row, "phone": phone, "full_name": name}
            columns = ", ".join(row)
            values = ", ".join(f":{c}" for c in row)
            sql = f"INSERT INTO candidate ({columns}) VALUES ({values})"  # noqa: S608
            connection.execute(text(sql), row)
    _alembic(url, "upgrade", "head")
    with engine.connect() as connection:
        found = connection.execute(text("SELECT full_name_search FROM candidate ORDER BY phone"))
        assert found.scalars().all() == ["alvaro pena gil", None]
    engine.dispose()


def test_the_sign_off_migration_marks_samples_and_dates_the_last_status_change(
    tmp_path: Path, settings
):
    url = f"sqlite:///{tmp_path / 'seeded.db'}"
    _alembic(url, "upgrade", "e58b3c7d9a04")  # the schema before sign-off
    engine = make_engine(settings, url)
    inserts = [
        "INSERT INTO candidate (id, phone, phone_hash, country, language, status, flags, state,"
        " created_at, updated_at) VALUES"
        " (1, 'a', 'h', 'ES', 'es', 'not_eligible', '[]', '{}', '2027-01-13', '2027-01-13'),"
        " (2, 'b', 'h', 'ES', 'es', 'in_progress', '[]', '{}', '2027-01-14', '2027-01-14')",
        "INSERT INTO message (candidate_id, direction, body, status, sent_via, media_count,"
        " created_at) VALUES (1, 'out', 'hola', 'recorded', 'sample', 0, '2027-01-13'),"
        " (2, 'out', 'hola', 'sent', 'twilio', 0, '2027-01-14')",
        "INSERT INTO event (candidate_id, actor, kind, detail, created_at)"
        " VALUES (1, 'agent', 'status_changed', '{}', '2027-01-15')",
    ]
    with engine.begin() as connection:
        for sql in inserts:
            connection.execute(text(sql))
    _alembic(url, "upgrade", "head")
    with engine.connect() as connection:
        sql = "SELECT is_sample, waiting_since FROM candidate ORDER BY id"
        rows = connection.execute(text(sql)).all()
    assert [tuple(r) for r in rows] == [(1, "2027-01-15"), (0, "2027-01-14")]
    engine.dispose()


def test_the_sign_off_migration_is_not_undone_once_there_are_decisions(tmp_path: Path, settings):
    """Without them every rejected candidate would look like a draft nobody has told."""
    url = f"sqlite:///{tmp_path / 'decided.db'}"
    _alembic(url, "upgrade", "head")
    engine = make_engine(settings, url)
    inserts = [
        "INSERT INTO candidate (id, phone, phone_hash, country, language, status, flags, state,"
        " created_at, updated_at, waiting_since, is_sample) VALUES (1, 'a', 'h', 'ES', 'es',"
        " 'not_eligible', '[]', '{}', '2027-01-13', '2027-01-13', '2027-01-13', 0)",
        "INSERT INTO sign_off (candidate_id, round, decision, decided_by, decided_at, old_status,"
        " new_status, answers, notice) VALUES (1, 1, 'confirmed', 'ana', '2027-01-13',"
        " 'not_eligible', 'not_eligible', '{}', 'sent')",
    ]
    with engine.begin() as connection:
        for sql in inserts:
            connection.execute(text(sql))
    with pytest.raises(AssertionError, match="holds recruiter decisions"):
        _alembic(url, "downgrade", "e58b3c7d9a04")
    with engine.connect() as connection:
        sql = "SELECT count(*) FROM sign_off JOIN candidate ON is_sample = 0"
        assert connection.execute(text(sql)).scalar() == 1
    engine.dispose()


def test_photos_already_there_get_the_country_their_candidate_is_in(tmp_path: Path, settings):
    url = f"sqlite:///{tmp_path / 'photos.db'}"
    _alembic(url, "upgrade", "f2a6c91e47d8")  # the schema before a photo had a country
    engine = make_engine(settings, url)
    with engine.begin() as connection:
        for id_, country in ((1, "ES"), (2, "MX")):
            connection.execute(text(
                "INSERT INTO candidate (id, phone, phone_hash, country, language, status, flags,"
                " state, created_at, updated_at, waiting_since, is_sample) VALUES (:id, :id, :id,"
                " :country, 'es', 'qualified', '[]', '{}', '2027-01-13', '2027-01-13',"
                " '2027-01-13', 0)"), {"id": id_, "country": country})  # fmt: skip
            connection.execute(text(
                "INSERT INTO document (candidate_id, kind, stored_name, uploaded_at)"
                " VALUES (:id, 'licence', :id, '2027-01-13')"), {"id": id_})  # fmt: skip
    _alembic(url, "upgrade", "head")
    _alembic(url, "check")
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT candidate_id, country FROM document ORDER BY 1"))
        assert [tuple(row) for row in rows] == [(1, "ES"), (2, "MX")]


def test_migrations_run_on_a_database_with_a_conversation_in_it(tmp_path: Path, settings):
    """Rebuilding a table drops the old one, which SQLite refuses while a trace points at a
    message and foreign keys are on."""
    url = f"sqlite:///{tmp_path / 'used.db'}"
    _alembic(url, "upgrade", "ce78c62797ad")  # the first schema
    engine = make_engine(settings, url)
    rows = {
        "candidate": {"id": 1, "phone": PHONE, "phone_hash": "h", "country": "ES",
                      "language": "es", "status": "in_progress", "flags": "[]", "state": "{}",
                      "created_at": "2027-01-13", "updated_at": "2027-01-13"},
        "message": {"id": 1, "candidate_id": 1, "direction": "in", "body": "hola",
                    "status": "received", "created_at": "2027-01-13"},
        "turn_trace": {"candidate_id": 1, "message_id": 1, "prompt_version": "v", "stalled": 0,
                       "used_fallback": 0, "alert": 0, "problems": "[]", "shadow": "[]",
                       "attempts": "[]", "steps": "[]", "learned": "[]",
                       "created_at": "2027-01-13"},
    }  # fmt: skip
    with engine.begin() as connection:
        for table, row in rows.items():
            columns, values = ", ".join(row), ", ".join(f":{c}" for c in row)
            connection.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({values})"), row)  # noqa: S608

    def bodies() -> Sequence[str]:
        with engine.connect() as connection:
            joined = "SELECT body FROM message m JOIN turn_trace t ON t.message_id = m.id"
            return connection.execute(text(joined)).scalars().all()

    for step in (["upgrade", "head"], ["downgrade", "ce78c62797ad"]):
        _alembic(url, *step)
        assert bodies() == ["hola"]


def test_test_clock_offset_persists_and_only_moves_forward(engine):
    with session_scope(engine) as session:
        assert get_offset(session) == timedelta(0)
        set_offset(session, timedelta(hours=25))
    with Session(engine) as session:
        assert get_offset(session) == timedelta(hours=25)
    with session_scope(engine) as session, pytest.raises(ValueError, match="forward"):
        set_offset(session, timedelta(hours=-1))


def test_naive_datetimes_are_refused(engine, settings):
    naive = datetime(2027, 1, 13, 10, 0)  # noqa: DTZ001  (the point of the test)
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, settings, CLOCK)
    row.updated_at = naive
    with Session(engine) as session:
        session.add(row)
        with pytest.raises(StatementError, match="naive"):
            session.flush()
