"""The upload page and the photos behind it. These are ID photos, so most of this is about what
must not work: guessed, expired, closed and swapped links, files that aren't photos, and anyone
who isn't logged in. Every image here is drawn by the test; none is a real document."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sqlite3
import stat
import struct
import zlib
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from PIL import Image, PngImagePlugin
from sqlmodel import Session, select
from starlette.testclient import TestClient

from conftest import ex, make_settings
from fakes import FakeGateway
from screening import after_upload, storage
from screening.agent.documents import required_documents
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.clock import FixedClock
from screening.conversation import InboundResult, handle_inbound
from screening.db import make_engine, session_scope
from screening.models import Candidate, Document, DueItem, Event, Message, UploadLink
from screening.photos import PhotoRefused, clean_photo
from screening.scheduler import run_tick
from screening.sending import RecordingSender, Senders, SimulatedTemplateSender
from screening.settings import REPO_ROOT, Settings, SettingsError, with_public_base_url
from screening.store import candidates as store
from screening.store import uploads
from screening.upload_token import UPLOAD_PATH, hide_upload_links
from screening.vocab import Country, RightToWorkBasis, Status
from screening.web.app import create_app
from test_turn import _at_the_read_back
from test_web import SECRET, log_in, portal_client, token_from

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
BASE = "https://jobs.example.test"
PHONE = "whatsapp:+34600000013"
OTHER_PHONE = "whatsapp:+34600000014"
LINK_RE = re.compile(rf"{BASE}{UPLOAD_PATH}([\w-]+)")


# --- Synthetic images ---------------------------------------------------------------------------


def photo(size: tuple[int, int] = (640, 400), form: str = "JPEG", **save) -> bytes:
    out = BytesIO()
    Image.effect_noise(size, 40).convert("RGB").save(out, form, **save)
    return out.getvalue()


def photo_with_secrets() -> bytes:
    """A photo carrying what a phone adds, and things nobody should keep."""
    exif = Image.Exif()
    exif[0x010F] = "SecretPhoneMaker"
    exif[0x0112] = 6  # turned 90 degrees
    exif.get_ifd(0x8825)[1] = "N"  # a GPS block
    data = photo(exif=exif, comment=b"SecretComment", icc_profile=b"SecretProfile")
    return data + b"<script>SecretScript</script>"


def png_bomb(side: int = 60_000) -> bytes:
    """A tiny PNG that says it's 3,600 megapixels."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    header = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"\0" * 1_000_000, 9)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")
    )


# --- The world: two qualified candidates and the app --------------------------------------------


@pytest.fixture
def upload_settings(tmp_path: Path) -> Settings:
    from argon2 import PasswordHasher

    return make_settings(
        public_base_url=BASE,
        uploads_dir=str(tmp_path / "uploads"),
        recruiters=[{"username": "ana", "name": "Ana", "admin": True,
                     "password_hash": PasswordHasher().hash("ana-test-password")}],
    )  # fmt: skip


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(T0)


@pytest.fixture
def senders(upload_settings: Settings) -> Senders:
    return Senders(text=RecordingSender(), template=SimulatedTemplateSender(upload_settings))


@pytest.fixture
def app(upload_settings, engine, clock, senders) -> FastAPI:
    return create_app(upload_settings, engine, clock, session_secret=SECRET, senders=senders)


@pytest.fixture
def phone(app: FastAPI) -> Iterator[TestClient]:
    """The candidate's browser."""
    with portal_client(app) as client:
        yield client


def qualified(engine, settings: Settings, clock: FixedClock, phone: str = PHONE, **fields) -> str:
    """A qualified candidate who was sent a link. Returns the page's path."""
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, phone, settings, clock)
        assert row.id is not None
        for name, value in ({"right_to_work_basis": "citizen"} | fields).items():
            setattr(state.fields, name, value)
        state.status = Status.QUALIFIED
        state.progress.outcome_told = True
        state.progress.upload_link_sent = True
        state.last_step = "upload"
        row.last_inbound_at = clock.now()
        store.save_state(session, row, state, settings, clock)
        link = uploads.link_for(session, row.id, settings, clock)
        assert link is not None
        uploads.keep_link(session, link, settings, clock)
        return uploads.link_url(link, settings).removeprefix(BASE)


def send(
    client: TestClient, path: str, data: bytes, kind: str = "licence", name: str = "photo.jpg"
):
    token = token_from(client.get(path).text)
    return client.post(f"{path}/{kind}", data={"csrf_token": token},
                       files={"photo": (name, data, "image/jpeg")},
                       follow_redirects=False)  # fmt: skip


def stored_files(settings: Settings) -> list[Path]:
    folder = Path(settings.uploads_dir)
    return sorted(folder.iterdir()) if folder.exists() else []


def candidate(engine, phone: str = PHONE) -> Candidate:
    with Session(engine) as session:
        return session.exec(select(Candidate).where(Candidate.phone == phone)).one()


# --- The whole way through ----------------------------------------------------------------------


async def test_from_qualified_to_verified_and_back_in_the_chat(
    engine, upload_settings, clock, senders, app, caplog
):
    """The link goes out in WhatsApp, the photo goes in, and the chat carries on."""
    caplog.set_level(logging.DEBUG)
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, PHONE, upload_settings, clock)
        state = _at_the_read_back(upload_settings)
        state.phone = PHONE
        state.fields.right_to_work_basis = "citizen"
        store.save_state(session, row, state, upload_settings, clock)
    result = await handle_inbound(
        engine, phone=PHONE, inbound=Inbound(text="sí"), twilio_sid="SM1",
        gateway=FakeGateway(extractions=[ex(confirmation="yes")], replies=[None]),
        senders=senders, settings=upload_settings, clock=clock,
    )  # fmt: skip
    assert result is not None
    match = LINK_RE.search(result.reply)
    assert match, result.reply
    path = UPLOAD_PATH + match.group(1)

    with portal_client(app) as browser:
        page = browser.get(path)
        assert page.status_code == 200
        assert "Carnet de conducir" in page.text
        assert "No envíes documentos por WhatsApp." in page.text
        assert "Lucía" not in page.text  # whoever has the link learns nothing about them
        assert send(browser, path, photo()).status_code == 303
        done = browser.get(path).text
        assert "¡Listo!" in done
        assert "Volver a WhatsApp" in done

    assert candidate(engine).status == "verified"
    assert isinstance(senders.text, RecordingSender)
    assert senders.text.sent[-1].text.startswith("¡Gracias!")
    # The secret stays out of the transcript, which recruiters and the model read, and the logs.
    with Session(engine) as session:
        bodies = [m.body for m in session.exec(select(Message)).all()]
        assert any("[secure link]" in b for b in bodies)
        assert not any(match.group(1) in b for b in bodies)
        assert match.group(1) not in str([e.detail for e in session.exec(select(Event)).all()])
        links = session.exec(select(UploadLink)).all()
        assert not any(match.group(1) in (link.nonce, link.token_hash) for link in links)
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("screening")]
    assert not any(match.group(1) in line or "photo.jpg" in line for line in ours)


def test_the_message_still_goes_when_the_app_stopped_after_the_photo(
    engine, upload_settings, clock, senders
):
    """The page answered and then the app went away: the next tick carries on, once."""
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())
    assert candidate(engine).status == "qualified"
    for expected in (["sent"], []):
        ticks = asyncio.run(run_tick(engine, upload_settings, clock, senders))
        assert [t.outcome for t in ticks if t.kind == "uploads_done"] == expected
    assert candidate(engine).status == "verified"
    assert len(senders.text.sent) == 1


def test_finishing_after_the_window_closed_sends_a_template(
    engine, upload_settings, clock, senders, phone
):
    path = qualified(engine, upload_settings, clock)
    clock.advance(timedelta(hours=30))
    send(phone, path, photo())
    assert senders.text.sent == []
    assert [m.template for m in senders.template.sent] == ["book_call"]


async def says(
    engine, settings: Settings, clock: FixedClock, senders: Senders, text: str, **extracted
) -> InboundResult:
    clock.advance(timedelta(minutes=1))
    result = await handle_inbound(
        engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=f"SM{clock.now():%d%H%M%S}",
        gateway=FakeGateway(extractions=[ex(**extracted)], replies=[None]),
        senders=senders, settings=settings, clock=clock,
    )  # fmt: skip
    assert result is not None
    return result


async def test_an_answer_that_leaves_nothing_to_upload_moves_them_on(
    engine, upload_settings, clock, senders, phone
):
    """The licence is in and the permit isn't, then they say they're a citizen after all."""
    path = qualified(engine, upload_settings, clock, right_to_work="yes",
                     right_to_work_basis="permit")  # fmt: skip
    send(phone, path, photo())
    assert candidate(engine).status == "qualified"
    result = await says(engine, upload_settings, clock, senders, "Perdona, tengo nacionalidad",
                        right_to_work="yes", right_to_work_basis="citizen")  # fmt: skip
    assert result.step_id == "booking"
    assert UPLOAD_PATH not in result.reply  # nothing left to do there
    assert candidate(engine).status == "verified"
    assert "¡Listo!" in phone.get(path).text
    sent = len(senders.text.sent)
    await run_tick(engine, upload_settings, clock, senders)
    assert len(senders.text.sent) == sent  # and the booking message doesn't go twice


async def test_writing_before_we_carry_on_still_moves_them_on_once(
    engine, upload_settings, clock, senders
):
    """The last photo is in, the message about it hasn't gone yet, and they write first."""
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())
    result = await says(engine, upload_settings, clock, senders, "ya la he subido")
    assert result.step_id == "booking"
    ticks = await run_tick(engine, upload_settings, clock, senders)
    assert [t.outcome for t in ticks if t.kind == "uploads_done"] == ["not_wanted"]
    assert len(senders.text.sent) == 1


@pytest.mark.parametrize("failures", [1, 99])
async def test_carrying_on_is_tried_again_after_an_error_then_left_to_a_recruiter(
    engine, upload_settings, clock, senders, monkeypatch, failures
):
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())
    real, calls = after_upload.question_text, 0

    def sometimes(*args):
        nonlocal calls
        calls += 1
        if calls <= failures:
            raise RuntimeError("something broke")
        return real(*args)

    monkeypatch.setattr(after_upload, "question_text", sometimes)
    outcomes = []
    for _ in range(6):
        ticks = await run_tick(engine, upload_settings, clock, senders)
        outcomes += [t.outcome for t in ticks if t.kind == "uploads_done"]
        clock.advance(timedelta(minutes=1))
    row = candidate(engine)
    if failures == 1:
        assert outcomes == ["retry", "sent"]
        assert row.status == "verified"
        assert row.flags == []
        return
    assert outcomes == ["retry"] * (upload_settings.uploads_done_max_attempts - 1) + ["error"]
    assert row.flags == ["uploads_done_failed"]
    with Session(engine) as session:
        summary = store.get_summary(session, 1)
        assert summary is not None
        assert "Their photos are in" in summary.text
    # They write anyway and get the times, so there's nothing left to chase.
    monkeypatch.setattr(after_upload, "question_text", real)
    result = await says(engine, upload_settings, clock, senders, "hola, ya las he subido")
    assert result.step_id == "booking"
    assert candidate(engine).flags == []


async def test_a_locked_database_never_sends_the_call_times_twice(
    engine, upload_settings, clock, senders
):
    """Someone else holds the database through the page's own try and two ticks. Nothing can be
    saved, so nothing may be sent. Once it's free the times go out, once."""
    quick = upload_settings.model_copy(update={"sqlite_busy_timeout_ms": 20})
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())
    impatient = make_engine(quick, engine.url.render_as_string())
    with closing(sqlite3.connect(engine.url.database, isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        await after_upload.carry_on_soon(impatient, 1, quick, clock, senders)
        for _ in range(2):
            ticks = await run_tick(impatient, quick, clock, senders)
            assert [t.outcome for t in ticks if t.kind == "uploads_done"] == ["retry"]
        assert senders.text.sent == []
        other.execute("ROLLBACK")
    for _ in range(3):
        await run_tick(impatient, quick, clock, senders)
    impatient.dispose()
    assert len(senders.text.sent) == 1
    assert "Responde con su número" in senders.text.sent[0].text
    assert candidate(engine).status == "verified"


async def test_a_message_that_went_is_never_sent_again_when_its_record_fails(
    engine, upload_settings, clock, senders, monkeypatch
):
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())

    def broken(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(store, "record_delivery", broken)
    for _ in range(3):
        await run_tick(engine, upload_settings, clock, senders)
    assert len(senders.text.sent) == 1
    assert candidate(engine).flags == []


async def test_every_try_counts_even_when_giving_up_cant_be_saved(
    engine, upload_settings, clock, senders, monkeypatch
):
    path = qualified(engine, upload_settings, clock)
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)  # no senders
    with portal_client(app) as browser:
        send(browser, path, photo())

    def broken(*args, **kwargs):
        raise RuntimeError("database is locked")

    with monkeypatch.context() as patch:
        patch.setattr(store, "save_state", broken)
        for _ in range(upload_settings.uploads_done_max_attempts + 1):
            await run_tick(engine, upload_settings, clock, senders)
    ticks = await run_tick(engine, upload_settings, clock, senders)
    assert [t.outcome for t in ticks if t.kind == "uploads_done"] == ["error"]
    assert candidate(engine).flags == ["uploads_done_failed"]
    assert senders.text.sent == []


def test_someone_who_said_stop_gets_no_message(engine, upload_settings, clock, senders, phone):
    path = qualified(engine, upload_settings, clock)
    with session_scope(engine) as session:
        row = store.get_candidate(session, 1)
        state = CandidateState.model_validate(row.state)
        state.progress.opted_out = True
        store.save_state(session, row, state, upload_settings, clock)
    assert send(phone, path, photo()).status_code == 303
    assert senders.text.sent == []
    assert candidate(engine).status == "verified"
    done = phone.get(path).text
    assert "no te enviaremos más mensajes" in done
    assert "seguimos por ahí" not in done


def test_two_documents_are_saved_one_at_a_time(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock, right_to_work_basis="permit")
    assert "0 de 2 listos" in phone.get(path).text
    send(phone, path, photo())
    page = phone.get(path).text
    assert "1 de 2" in page
    assert "Recibido" in page
    assert candidate(engine).status == "qualified"
    # A better photo replaces the first one, and the first is really gone.
    before = stored_files(upload_settings)
    send(phone, path, photo())
    after = stored_files(upload_settings)
    assert len(after) == 1
    assert before != after
    send(phone, path, photo(), kind="work_permit")
    assert candidate(engine).status == "verified"


@pytest.mark.parametrize(
    ("number", "language", "said"),
    [("+34600000013", "es", "Carnet de conducir"), ("+525500000013", "es", "Licencia de manejo"),
     ("+34600000013", "en", "Driving licence")],
)  # fmt: skip
def test_the_page_speaks_their_language(
    engine, upload_settings, clock, phone, number, language, said
):
    path = qualified(engine, upload_settings, clock, f"whatsapp:{number}")
    with session_scope(engine) as session:
        row = store.get_candidate(session, 1)
        state = CandidateState.model_validate(row.state)
        state.language = language
        store.save_state(session, row, state, upload_settings, clock)
    page = phone.get(path).text
    assert said in page
    assert f'lang="{language}"' in page


# --- Links that must not work -------------------------------------------------------------------


def refused(client: TestClient, path: str) -> bool:
    """Neither the page nor a photo gets in. The session's token is real, so it's the link that
    stops it and not the CSRF check."""
    token = token_from(client.get("/login").text)
    page = client.get(path)
    sent = client.post(f"{path}/licence", data={"csrf_token": token},
                       files={"photo": ("a.jpg", photo((40, 40)), "image/jpeg")})  # fmt: skip
    assert "csrf_token" not in page.text
    return page.status_code == sent.status_code == 404


def test_a_guessed_link_opens_nothing(engine, upload_settings, clock, phone):
    good = qualified(engine, upload_settings, clock)
    last = "A" if good[-1] != "A" else "B"
    for path in (good[:-1] + last, UPLOAD_PATH + "A" * 43, UPLOAD_PATH + "1", good + "x"):
        assert refused(phone, path), path
    assert stored_files(upload_settings) == []


def test_what_is_in_the_database_is_not_enough_to_open_a_link(
    engine, upload_settings, clock, phone
):
    qualified(engine, upload_settings, clock)
    with Session(engine) as session:
        link = session.exec(select(UploadLink)).one()
    assert refused(phone, UPLOAD_PATH + link.nonce)
    assert refused(phone, UPLOAD_PATH + link.token_hash)


def test_an_expired_link_stops_working(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    clock.advance(timedelta(days=upload_settings.upload_link_valid_days, seconds=-1))
    assert phone.get(path).status_code == 200
    clock.advance(timedelta(seconds=1))
    assert refused(phone, path)
    assert stored_files(upload_settings) == []


def test_a_finished_link_takes_nothing_more(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    form = token_from(phone.get(path).text)
    send(phone, path, photo())
    files = stored_files(upload_settings)
    again = phone.post(f"{path}/licence", data={"csrf_token": form},
                       files={"photo": ("a.jpg", photo((50, 50)), "image/jpeg")})  # fmt: skip
    assert "¡Listo!" in again.text
    assert stored_files(upload_settings) == files
    with Session(engine) as session:
        assert len(session.exec(select(DueItem).where(DueItem.kind == "uploads_done")).all()) == 1


def test_sending_the_link_again_does_not_reopen_one_that_was_just_finished(
    engine, upload_settings, clock, phone
):
    """A turn picks the link, the last photo arrives while the model thinks, then the turn sends."""
    path = qualified(engine, upload_settings, clock)
    with session_scope(engine) as session:
        picked = uploads.link_for(session, 1, upload_settings, clock)
    assert picked is not None
    send(phone, path, photo())
    clock.advance(timedelta(minutes=1))
    with session_scope(engine) as session:
        uploads.keep_link(session, picked, upload_settings, clock)
    with Session(engine) as session:
        link = session.exec(select(UploadLink)).one()
    assert link.completed_at == T0
    assert link.expires_at == clock.now() + timedelta(days=upload_settings.upload_link_valid_days)
    assert "¡Listo!" in phone.get(path).text


def test_the_days_start_again_each_time_the_link_is_sent(engine, upload_settings, clock, senders):
    """The 72 hour reminder sends a link that then lives its full time from there."""
    from screening.agent.nudges import plan_nudges
    from screening.store import due

    path = qualified(engine, upload_settings, clock)
    with session_scope(engine) as session:
        state = store.load_state(session, 1)
        due.replace_nudges(session, 1, plan_nudges(state, T0, upload_settings), T0)
    clock.advance(timedelta(hours=72))
    asyncio.run(run_tick(engine, upload_settings, clock, senders))
    clock.advance(timedelta(days=upload_settings.upload_link_valid_days, seconds=-1))
    app = create_app(upload_settings, engine, clock, session_secret=SECRET)
    with portal_client(app) as browser:
        assert browser.get(path).status_code == 200


@pytest.mark.parametrize("broken", ["the link closed meanwhile", "the database failed"])
def test_a_photo_we_could_not_record_is_not_kept(
    engine, upload_settings, clock, app, monkeypatch, broken
):
    path = qualified(engine, upload_settings, clock)

    def while_opening(data: bytes, settings: Settings) -> bytes:
        clean = clean_photo(data, settings)
        if broken == "the link closed meanwhile":
            clock.advance(timedelta(days=settings.upload_link_valid_days))
        else:
            monkeypatch.setattr(uploads, "add_document", fail)
        return clean

    def fail(*_args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("screening.web.uploads.clean_photo", while_opening)
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as browser:
        send(browser, path, photo())
    assert stored_files(upload_settings) == []
    with Session(engine) as session:
        assert session.exec(select(Document)).all() == []


def test_a_photo_that_only_half_reached_the_disk_is_deleted(upload_settings, monkeypatch):
    real = os.fdopen

    def half(descriptor: int, mode: str):
        file = real(descriptor, mode)

        class Full:
            def __enter__(self):
                return self

            def __exit__(self, *_exc: object) -> None:
                file.close()

            def write(self, data: bytes) -> None:
                file.write(data[:10])
                raise OSError("no space left on device")

        return Full()

    monkeypatch.setattr(storage.os, "fdopen", half)
    with pytest.raises(OSError, match="no space"):
        storage.save_photo(upload_settings, photo())
    assert stored_files(upload_settings) == []


def test_a_link_can_stay_open_for_a_better_photo(engine, upload_settings, clock, senders):
    """``upload_link_single_use`` off: they can change it, and hear from us only once."""
    settings = upload_settings.model_copy(update={"upload_link_single_use": False})
    path = qualified(engine, settings, clock)
    with portal_client(
        create_app(settings, engine, clock, session_secret=SECRET, senders=senders)
    ) as browser:
        send(browser, path, photo())
        assert "Cambiar la foto" in browser.get(path).text
        first = stored_files(settings)
        send(browser, path, photo())
    assert len(stored_files(settings)) == 1
    assert stored_files(settings) != first
    assert len(senders.text.sent) == 1


def test_a_link_closes_when_the_candidate_is_no_longer_waiting_to_upload(
    engine, upload_settings, clock, phone
):
    path = qualified(engine, upload_settings, clock)
    with session_scope(engine) as session:
        row = store.get_candidate(session, 1)
        state = CandidateState.model_validate(row.state)
        state.status = Status.NOT_ELIGIBLE
        store.save_state(session, row, state, upload_settings, clock)
    assert refused(phone, path)


def test_each_link_only_reaches_its_own_candidate(engine, upload_settings, clock, phone):
    """Two people with two links on one phone, such as flatmates applying together."""
    mine = qualified(engine, upload_settings, clock)
    theirs = qualified(engine, upload_settings, clock, OTHER_PHONE, right_to_work_basis="permit")
    # A document I was never asked for doesn't get in through my link either.
    assert phone.get(f"{mine}/work_permit").status_code in (404, 405)
    send(phone, mine, photo(), kind="work_permit")
    assert stored_files(upload_settings) == []
    send(phone, theirs, photo())
    with Session(engine) as session:
        rows = [(d.candidate_id, d.kind) for d in session.exec(select(Document)).all()]
    assert rows == [(2, "licence")]
    assert "Recibido" not in phone.get(mine).text


def test_a_photo_needs_the_forms_own_token(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    phone.get(path)
    sent = phone.post(f"{path}/licence", files={"photo": ("a.jpg", photo(), "image/jpeg")})
    assert sent.status_code == 403
    assert stored_files(upload_settings) == []


def test_the_page_is_never_cached_or_passed_on(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    for page in (phone.get(path), phone.get(UPLOAD_PATH + "x"), send(phone, path, photo())):
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["referrer-policy"] == "no-referrer"
        assert "noindex" in page.headers["x-robots-tag"]
        assert "default-src 'self'" in page.headers["content-security-policy"]


# --- Files that must not get in -----------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        b"%PDF-1.7 not a photo",
        b"<html><script>alert(1)</script></html>",
        b"\xff\xd8\xff\xe0" + b"junk" * 50,  # starts like a JPEG
        photo()[:2000],  # cut off half way
        photo(form="GIF"),
        photo(form="TIFF"),
        photo(form="WEBP"),
    ],
    ids=["pdf", "html", "fake-jpeg", "cut-off", "gif", "tiff", "webp"],
)
def test_a_file_that_is_not_a_photo_is_refused_whatever_its_name(
    engine, upload_settings, clock, phone, data
):
    path = qualified(engine, upload_settings, clock)
    answer = send(phone, path, data, name="carnet.jpg")
    assert answer.status_code == 422
    assert "Tiene que ser una foto" in answer.text
    assert stored_files(upload_settings) == []


def test_no_file_at_all_says_so(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    assert "No ha llegado ninguna foto" in send(phone, path, b"").text


def test_a_picture_that_unpacks_into_gigabytes_is_never_opened(upload_settings):
    bomb = png_bomb()
    assert len(bomb) < 5000
    with pytest.raises(PhotoRefused) as refused:
        clean_photo(bomb, upload_settings)
    assert refused.value.problem == "too_many_pixels"
    small = upload_settings.model_copy(update={"upload_max_megapixels": 0.2})
    with pytest.raises(PhotoRefused, match="too_many_pixels"):
        clean_photo(photo((640, 400)), small)


def flat(size: tuple[int, int], form: str = "JPEG", **save) -> bytes:
    """One colour, so a huge picture is a small file and quick to make."""
    out = BytesIO()
    Image.new("RGB", size, "grey").save(out, form, **save)
    return out.getvalue()


def one_colour_per_scan(size: tuple[int, int]) -> bytes:
    """A plain JPEG that says its picture comes in several scans, which makes the decoder keep
    all of it in memory just like a progressive one."""
    data = bytearray(flat(size))
    data[data.index(b"\xff\xda") + 4] = 1
    return bytes(data)


def test_a_picture_that_has_to_be_opened_whole_may_have_fewer_pixels(upload_settings):
    """A plain JPEG is opened at a reduced size. A PNG or a progressive JPEG isn't, so a 200 KB
    one could take 700 MB of memory."""
    most = upload_settings.upload_max_megapixels_whole
    side = int((most * 1_000_000) ** 0.5) + 1
    for data in (
        flat((side, side), "PNG"),
        flat((side, side), progressive=True),
        one_colour_per_scan((side, side)),
    ):
        assert len(data) < 1_000_000
        with pytest.raises(PhotoRefused, match="too_many_pixels"):
            clean_photo(data, upload_settings)
    assert clean_photo(flat((side - 100, side - 100), "PNG"), upload_settings)
    assert clean_photo(flat((side - 100, side - 100), progressive=True), upload_settings)


@pytest.mark.parametrize(
    "size", [(4032, 3024), (4656, 3492), (5712, 4284), (8064, 6048), (7071, 7071), (12000, 3000)]
)
def test_a_normal_phone_photo_up_to_50_megapixels_works(upload_settings, size):
    exif = Image.Exif()
    exif[0x0112] = 6  # held upright
    with Image.open(BytesIO(clean_photo(flat(size, exif=exif), upload_settings))) as image:
        assert max(image.size) <= upload_settings.upload_photo_max_side_px
        assert image.width <= image.height


def two_pictures_in_one(size: tuple[int, int]) -> bytes:
    """The JPEG many phones write, with a small second picture for HDR or depth."""
    out = BytesIO()
    second = Image.new("RGB", (size[0] // 4, size[1] // 4), "blue")
    Image.new("RGB", size, "grey").save(out, "MPO", save_all=True, append_images=[second])
    return out.getvalue()


@pytest.mark.parametrize("size", [(4032, 3024), (5712, 4284), (8064, 6048)])
def test_a_phone_photo_with_a_second_picture_inside_works_and_loses_it(upload_settings, size):
    data = two_pictures_in_one(size)
    with Image.open(BytesIO(data)) as before:
        assert before.format == "MPO"
    clean = clean_photo(data, upload_settings)
    with Image.open(BytesIO(clean)) as image:
        assert (image.format, getattr(image, "n_frames", 1)) == ("JPEG", 1)
        assert max(image.size) <= upload_settings.upload_photo_max_side_px
        assert image.getpixel((9, 9)) == (128, 128, 128)
    with pytest.raises(PhotoRefused, match="too_many_pixels"):
        clean_photo(two_pictures_in_one((9248, 6936)), upload_settings)


def test_too_many_pixels_says_what_really_helps(engine, upload_settings, clock, phone):
    """Not a new photo, which the same camera makes just as big, and not megabytes."""
    path = qualified(engine, upload_settings, clock)
    answer = send(phone, path, png_bomb())
    assert answer.status_code == 422
    assert "resolución" in answer.text
    assert "captura de pantalla" in answer.text
    assert clean_photo(flat((1440, 3200), "PNG"), upload_settings)  # a big phone's screenshot
    assert 'role="alert">Esa foto pesa' not in answer.text


def test_a_png_with_a_packed_text_bomb_is_refused(upload_settings):
    info = PngImagePlugin.PngInfo()
    info.add_text("a", "x" * 80_000_000, zip=True)
    out = BytesIO()
    Image.new("RGB", (10, 10)).save(out, "PNG", pnginfo=info)
    with pytest.raises(PhotoRefused, match="not_a_photo"):
        clean_photo(out.getvalue(), upload_settings)


def test_the_size_limit_on_a_photo(engine, upload_settings, clock, senders):
    settings = upload_settings.model_copy(update={"upload_max_mb": 0.2})
    path = qualified(engine, settings, clock)
    limit = int(0.2 * 1024 * 1024)
    with portal_client(
        create_app(settings, engine, clock, session_secret=SECRET, senders=senders)
    ) as browser:
        # Just over: the page explains it. Far over: cut off before it's all read.
        over = send(browser, path, b"\xff" * (limit + 1))
        assert over.status_code == 422
        assert "0.2 MB" in over.text
        assert send(browser, path, b"\xff" * (limit * 2)).status_code == 413
        assert stored_files(settings) == []
        assert send(browser, path, photo((300, 200))).status_code == 303


def test_only_a_working_link_may_send_a_big_file(engine, upload_settings, clock, phone):
    """Otherwise anyone could make the app hold 10 MB per request."""
    path = qualified(engine, upload_settings, clock)
    big = b"\xff" * (upload_settings.max_request_body_bytes + 1)
    assert send(phone, path, big).status_code == 422  # read, and found not to be a photo
    for closed in (UPLOAD_PATH + "A" * 43 + "/licence", "/login", "/logout", "/twilio/whatsapp"):
        assert phone.post(closed, content=big).status_code == 413
    send(phone, path, photo())
    finished = phone.post(f"{path}/licence", content=big)
    assert finished.status_code == 413
    assert "¡Listo!" in finished.text


def test_a_refused_upload_is_explained_on_a_page_in_their_language(
    engine, upload_settings, clock, phone
):
    """The two checks that answer before the page does: too much sent, and an old form."""
    path = qualified(engine, upload_settings, clock)
    huge = b"\xff" * int(upload_settings.upload_max_mb * 1024 * 1024 * 2)
    too_big = send(phone, path, huge)
    assert too_big.status_code == 413
    assert "El máximo son 10 MB" in too_big.text
    old_form = phone.post(f"{path}/licence", data={"csrf_token": "x"},
                          files={"photo": ("a.jpg", photo(), "image/jpeg")})  # fmt: skip
    assert old_form.status_code == 403
    for page in (too_big, old_form):
        assert f'href="{path}"' in page.text  # back to the form
        assert 'lang="es"' in page.text
        assert "Request too large" not in page.text
        assert "CSRF" not in page.text
        assert page.headers["cache-control"] == "no-store"
    # The link ran out while the page was open.
    clock.advance(timedelta(days=upload_settings.upload_link_valid_days))
    expired = phone.post(f"{path}/licence", content=huge)
    assert expired.status_code == 413
    assert "Este enlace ya no funciona" in expired.text


# --- What is kept -------------------------------------------------------------------------------


def test_the_saved_photo_carries_nothing_but_the_picture(engine, upload_settings, clock, phone):
    path = qualified(engine, upload_settings, clock)
    original = photo_with_secrets()
    for secret in (b"SecretPhoneMaker", b"SecretComment", b"SecretProfile", b"SecretScript"):
        assert secret in original
    send(phone, path, original, name="../../etc/Lucia Ferrer DNI 00000000T.php")
    (saved,) = stored_files(upload_settings)
    data = saved.read_bytes()
    assert b"Secret" not in data
    with Image.open(saved) as image:
        assert image.format == "JPEG"
        assert not image.getexif()
        assert "comment" not in image.info
        assert "icc_profile" not in image.info
        assert image.size == (400, 640)  # turned the way it was taken
    # A random name, in the uploads folder, that only this app's user can read.
    assert re.fullmatch(r"[0-9a-f]{32}\.jpg", saved.name)
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    assert stat.S_IMODE(saved.parent.stat().st_mode) == 0o700


def test_a_big_photo_is_made_smaller_and_a_see_through_one_gets_a_white_background(upload_settings):
    with Image.open(BytesIO(clean_photo(photo((4000, 3000)), upload_settings))) as image:
        assert image.size == (2400, 1800)
    out = BytesIO()
    Image.new("RGBA", (20, 20), (255, 0, 0, 0)).save(out, "PNG")
    with Image.open(BytesIO(clean_photo(out.getvalue(), upload_settings))) as image:
        assert image.getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.parametrize(
    "name", ["../secrets.jpg", "/etc/passwd", "a.jpg", "", "0" * 32, "0" * 32 + ".jpg\n",
             "0" * 32 + ".jpg/../x"],
)  # fmt: skip
def test_only_our_own_file_names_reach_the_disk(upload_settings, name):
    for touch in (storage.read_photo, storage.delete_photo):
        with pytest.raises(ValueError, match="not a stored photo"):
            touch(upload_settings, name)


def test_only_the_storage_module_knows_where_photos_are():
    """So moving them to a bucket is one file (docs/decisions/document-upload-storage.md)."""
    src = REPO_ROOT / "src" / "screening"
    users = {p.name for p in src.rglob("*.py") if "uploads_dir" in p.read_text(encoding="utf-8")}
    # The eval runner only points it at a temporary folder; it saves through storage.py too.
    assert users == {"storage.py", "settings.py", "runner.py"}
    # Nothing in the static folder's address space can reach them.
    folder = REPO_ROOT / make_settings().uploads_dir
    assert (src / "web" / "static") not in [folder, *folder.parents]
    ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/data/" in ignored


# --- The recruiter's side -----------------------------------------------------------------------


@pytest.fixture
def recruiter(app: FastAPI) -> Iterator[TestClient]:
    with portal_client(app) as client:
        log_in(client, "ana", "ana-test-password")
        yield client


def test_a_recruiter_sees_the_photo_and_nobody_else_does(
    engine, upload_settings, clock, phone, recruiter
):
    path = qualified(engine, upload_settings, clock)
    qualified(engine, upload_settings, clock, OTHER_PHONE)
    assert "Documents" not in recruiter.get("/candidates/1").text
    send(phone, path, photo())
    url = "/candidates/1/documents/1"
    assert f'src="{url}"' in recruiter.get("/candidates/1").text
    seen = recruiter.get(url)
    assert seen.status_code == 200
    assert seen.headers["content-type"] == "image/jpeg"
    assert seen.headers["cache-control"] == "no-store, private"
    assert seen.headers["x-content-type-options"] == "nosniff"
    assert Image.open(BytesIO(seen.content)).format == "JPEG"
    # The candidate's own browser, which holds a session but no login.
    blocked = phone.get(url, follow_redirects=False)
    assert (blocked.status_code, blocked.headers["location"]) == (303, "/login")
    # The right photo at the wrong person's address.
    assert recruiter.get("/candidates/2/documents/1").status_code == 404
    with Session(engine) as session:
        views = session.exec(select(Event).where(Event.kind == "document_viewed")).all()
    assert [(v.actor, v.candidate_id, v.detail) for v in views] == [("ana", 1, {"kind": "licence"})]


def test_a_missing_file_is_a_404_not_a_crash(engine, upload_settings, clock, phone, recruiter):
    send(phone, qualified(engine, upload_settings, clock), photo())
    stored_files(upload_settings)[0].unlink()
    assert recruiter.get("/candidates/1/documents/1").status_code == 404


# --- Reminders and settings ---------------------------------------------------------------------


def test_someone_who_has_not_uploaded_is_reminded_with_the_same_link(
    engine, upload_settings, clock, senders
):
    """Twice for free inside the window, then paid templates 24 and 72 hours after they wrote."""
    from screening.agent.nudges import plan_nudges
    from screening.store import due

    path = qualified(engine, upload_settings, clock)
    with session_scope(engine) as session:
        state = store.load_state(session, 1)
        due.replace_nudges(session, 1, plan_nudges(state, T0, upload_settings), T0)
    hours = []
    for _ in range(80):
        ticks = asyncio.run(run_tick(engine, upload_settings, clock, senders))
        hours += [round((clock.now() - T0) / timedelta(hours=1)) for _ in ticks]
        clock.advance(timedelta(hours=1))
    assert hours == [1, 22, 24, 72]
    assert [m.template for m in senders.template.sent] == ["upload_reminder"] * 2
    everything = [*senders.text.sent, *senders.template.sent]
    assert all(m.text.endswith(BASE + path) for m in everything)


def test_with_no_public_address_nothing_changes(engine, clock):
    settings = make_settings()
    assert settings.public_base_url is None
    with session_scope(engine) as session:
        store.get_or_create(session, PHONE, settings, clock)
        assert uploads.link_for(session, 1, settings, clock) is None


def test_the_public_address_comes_from_the_environment():
    settings = make_settings()
    assert with_public_base_url(settings, None) is settings
    assert with_public_base_url(settings, "https://a.example/").public_base_url == (
        "https://a.example"
    )
    assert with_public_base_url(settings, "http://localhost:8000").public_base_url
    for bad in ("http://a.example", "a.example", "https://a.example/path", "javascript:alert(1)"):
        with pytest.raises(SettingsError):
            with_public_base_url(settings, bad)


def test_not_sure_about_right_to_work_never_blocks_on_a_permit_photo(settings):
    """They may have no permit to photograph. The flag sends them to a recruiter instead
    (docs/decisions/right-to-work-and-age.md)."""
    state = CandidateState(phone="+34600000001", country="ES", language="es")
    state.fields.right_to_work = "not_sure"
    state.fields.right_to_work_basis = "permit"  # a guess of theirs doesn't change that
    assert required_documents(state, settings) == ["licence"]


def test_which_documents_are_asked_for_follows_the_settings():
    def asked(
        country: Country = "ES", own: bool = True, basis: RightToWorkBasis = "citizen", **settings
    ) -> list[str]:
        state = CandidateState(phone="+34600000001", country=country, language="es")
        state.fields.own_vehicle = own
        state.fields.vehicle_type = "motorbike" if own else None
        state.fields.right_to_work_basis = basis
        return list(required_documents(state, make_settings(**settings)))

    everything: dict[str, Any] = {
        f"require_{name}_upload": True for name in ("insurance", "registration")
    }
    everything["require_dgt_proof_upload"] = True
    assert asked() == ["licence"]
    assert asked(basis="permit") == ["licence", "work_permit"]
    assert asked(require_licence_upload=False) == []
    assert asked(**everything) == ["licence", "insurance", "registration", "dgt_proof"]
    assert asked("MX", **everything) == ["licence", "insurance", "registration"]
    assert asked(own=False, **everything) == ["licence", "dgt_proof"]  # the store's vehicle


def test_a_link_is_hidden_wherever_text_is_kept():
    token = "a" * 43
    assert hide_upload_links(f"Aquí: {BASE}/u/{token}. Gracias") == "Aquí: [secure link]. Gracias"
    assert hide_upload_links("https://example.com/about") == "https://example.com/about"
