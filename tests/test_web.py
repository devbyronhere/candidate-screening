"""The recruiter portal (gate item 7): login, CSRF, the list and its filters, a candidate's card,
the test clock banner and admin panel, and the security headers."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import threading
import time
from base64 import b64decode
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from itsdangerous import TimestampSigner
from sqlmodel import Session, select
from starlette.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from screening import run
from screening.agent.geo import StoreDistance
from screening.clock import FixedClock
from screening.db import session_scope
from screening.models import Booking, Candidate, Event, PortalSession
from screening.settings import Settings, load_settings
from screening.store import candidates as store
from screening.store.clock_offset import set_offset
from screening.vocab import Reason, Status, VehicleType
from screening.web.app import SESSION_COOKIE, create_app, session_secret_from_env
from screening.web.app import main as app_main
from screening.web.auth import LoginThrottle
from screening.web.security import SECURITY_HEADERS, BodyLimitMiddleware
from screening.web.webhook import WEBHOOK_PATH

CLOCK = FixedClock(datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
SECRET = "test-session-secret-" + "x" * 32
ADMIN, ADMIN_PW = "ana", "ana-test-password"
RECRUITER, RECRUITER_PW = "rui", "rui-test-password"
TOKEN_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture(scope="module")
def recruiters() -> list[dict[str, Any]]:
    hasher = PasswordHasher()
    return [
        {"username": ADMIN, "name": "Ana Admin", "password_hash": hasher.hash(ADMIN_PW),
         "admin": True},
        {"username": RECRUITER, "name": "Rui Recruiter", "password_hash": hasher.hash(RECRUITER_PW),
         "admin": False},
    ]  # fmt: skip


@pytest.fixture
def web_settings(recruiters) -> Settings:
    return load_settings(overrides={"recruiters": recruiters, "test_clock_enabled": True})


class FakePanel:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float | None]] = []

    async def next_event(self) -> str:
        self.calls.append(("next", None))
        return "Ran the next event"

    async def jump(self, hours: float) -> str:
        self.calls.append(("jump", hours))
        return f"Jumped {hours:g} h"

    async def reset(self) -> str:
        self.calls.append(("reset", None))
        return "Clock reset"


@pytest.fixture
def panel() -> FakePanel:
    return FakePanel()


@pytest.fixture
def app(web_settings, engine, panel) -> FastAPI:
    return create_app(web_settings, engine, CLOCK, session_secret=SECRET, clock_panel=panel)


def portal_client(app: FastAPI, cookies: dict[str, str] | None = None) -> TestClient:
    """A test browser on an HTTPS address, since the session cookie is Secure."""
    return TestClient(app, base_url="https://testserver", cookies=cookies)


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with portal_client(app) as c:
        yield c


def token_from(html: str) -> str:
    match = TOKEN_RE.search(html)
    assert match, "page has no CSRF token"
    return match.group(1)


CARDS = '<ul class="candidate-cards">'


def table_in(html: str) -> str:
    """The page up to the phone cards, which repeat every value in the table."""
    return html.partition(CARDS)[0]


def cards_in(html: str) -> list[tuple[str, dict[str, str]]]:
    """Each phone card: what it always shows, and what's under More information by label."""
    cards = html.partition(CARDS)[2].partition("</ul>")[0].split("<li>")[1:]
    return [
        (
            card.partition("<details")[0],
            dict(re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", card, re.DOTALL)),
        )
        for card in cards
    ]


def rows_in(html: str) -> list[dict[str, str]]:
    """Each table row by column heading."""
    head, _, body = table_in(html).partition("<tbody>")
    headings = re.findall(r'<th scope="col">(.*?)</th>', head)
    rows = body.split("<tr>")[1:]
    return [dict(zip(headings, re.findall(r"<td>(.*?)</td>", row, re.DOTALL), strict=True))
            for row in rows]  # fmt: skip


def _try_login(client: TestClient, username: str, password: str) -> int:
    """Post the login form with a fresh CSRF token and return the status code."""
    token = token_from(client.get("/login").text)
    data = {"username": username, "password": password, "csrf_token": token}
    return client.post("/login", data=data, follow_redirects=False).status_code


def log_in(client: TestClient, username: str = ADMIN, password: str = ADMIN_PW) -> str:
    """Log in and return the new session's CSRF token."""
    assert _try_login(client, username, password) == 303
    return token_from(client.get("/").text)


def seed(
    engine,
    settings: Settings,
    phone: str,
    *,
    name: str | None,
    status: Status = Status.IN_PROGRESS,
    reason: Reason | None = None,
    flags: tuple[str, ...] = (),
    postcode: str | None = None,
    vehicle: VehicleType | None = None,
    ready_by: date | None = None,
) -> int:
    """A synthetic candidate saved the way the agent saves one."""
    with session_scope(engine) as session:
        row, state = store.get_or_create(session, phone, settings, CLOCK)
        state.status = status
        state.reason = reason
        state.ready_by = ready_by
        state.flags = list(flags)
        state.fields.full_name = name
        state.fields.postcode = postcode
        if vehicle:
            state.fields.own_vehicle = True
            state.fields.vehicle_type = vehicle
        store.save_state(session, row, state, settings, CLOCK)
        assert row.id is not None
        return row.id


@pytest.fixture
def people(engine, web_settings) -> dict[str, int]:
    return {
        "lucia": seed(engine, web_settings, "whatsapp:+34600000001", name="Lucía Ferrer",
                      status=Status.VERIFIED, postcode="28010", vehicle="moped"),
        "marco": seed(engine, web_settings, "whatsapp:+34600000002", name="Marco Ruiz",
                      status=Status.NOT_NOW, reason=Reason.NO_LICENCE,
                      ready_by=date(2027, 3, 1), flags=("asked_about_pay",)),
        "sofia": seed(engine, web_settings, "whatsapp:+5215500000003", name="Sofía Herrera",
                      status=Status.NOT_ELIGIBLE, reason=Reason.UNDER_AGE),
        "nameless": seed(engine, web_settings, "whatsapp:+34600000004", name=None),
    }  # fmt: skip


# Login and sessions


def test_healthz_needs_no_login(client):
    response = client.get("/healthz")
    assert (response.status_code, response.text) == (200, "ok")


@pytest.mark.parametrize("path", ["/", "/candidates/table", "/candidates/1", "/nope"])
def test_every_page_needs_a_login(client, path):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_htmx_requests_without_a_login_redirect_the_whole_page(client):
    response = client.get("/candidates/table", headers={"HX-Request": "true"})
    assert response.status_code == 401
    assert response.headers["HX-Redirect"] == "/login"


@pytest.mark.parametrize("path", ["/admin/clock/reset", "/logout", "/logout-everywhere"])
def test_posts_without_a_login_are_refused(client, path):
    assert client.post(path).status_code == 401


@pytest.mark.parametrize(
    ("username", "password"),
    [(ADMIN, "wrong-password"), ("nobody", ADMIN_PW), ("", "typed-in-wrong-box")],
)
def test_wrong_login_is_refused_and_logged_without_the_password(client, engine, username,
                                                                 password):  # fmt: skip
    token = token_from(client.get("/login").text)
    response = client.post(
        "/login", data={"username": username, "password": password, "csrf_token": token}
    )
    assert response.status_code == 401
    assert "Wrong username or password." in response.text
    assert client.get("/", follow_redirects=False).status_code == 303
    with Session(engine) as session:
        event = session.exec(select(Event).where(Event.kind == "login_failed")).one()
    assert event.actor == "anonymous"
    assert password not in str(event.detail)


def test_too_many_wrong_passwords_lock_the_username(client, engine, web_settings):
    for _ in range(web_settings.login_max_failures):
        assert _try_login(client, ADMIN, "wrong-password") == 401
    # Locked now, so even the right password is refused without being checked.
    assert _try_login(client, ADMIN, ADMIN_PW) == 429
    # Another username is unaffected.
    assert _try_login(client, RECRUITER, RECRUITER_PW) == 303
    with Session(engine) as session:
        locked = session.exec(select(Event).where(Event.kind == "login_locked")).one()
    assert locked.actor == "anonymous"


def test_a_good_login_clears_the_failure_count(client, web_settings):
    for _ in range(web_settings.login_max_failures - 1):
        assert _try_login(client, ADMIN, "wrong-password") == 401
    assert _try_login(client, ADMIN, ADMIN_PW) == 303
    client.post("/logout", data={"csrf_token": token_from(client.get("/").text)})
    assert _try_login(client, ADMIN, "wrong-password") == 401
    assert _try_login(client, ADMIN, ADMIN_PW) == 303


class _MovingClock:
    def __init__(self) -> None:
        self.moment = datetime(2027, 1, 13, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.moment


def test_a_lockout_ends_after_its_minutes():
    clock = _MovingClock()
    throttle = LoginThrottle(clock, max_failures=2, lockout=timedelta(minutes=15))
    assert throttle.try_attempt("ana")
    assert throttle.try_attempt("ana")
    assert not throttle.try_attempt("ana")
    clock.moment += timedelta(minutes=14)
    assert not throttle.try_attempt("ana")
    clock.moment += timedelta(minutes=2)
    assert throttle.try_attempt("ana")


def test_a_burst_of_logins_gets_no_more_guesses_than_the_limit(app, client, monkeypatch,
                                                                web_settings):  # fmt: skip
    """All of them arrive before the first slow password check is done."""
    authenticator = app.state.portal.authenticator
    real, checked = authenticator.check, []

    def slow_check(username: str, password: str):
        checked.append(password)
        time.sleep(0.2)
        return real(username, password)

    monkeypatch.setattr(authenticator, "check", slow_check)
    token = token_from(client.get("/login").text)

    def guess(n: int) -> int:
        data = {"username": ADMIN, "password": f"guess-{n}", "csrf_token": token}
        return client.post("/login", data=data, follow_redirects=False).status_code

    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(guess, range(20)))
    assert len(checked) == web_settings.login_max_failures
    assert codes.count(429) == 20 - web_settings.login_max_failures


def test_only_a_few_passwords_are_checked_at_once(app, client, monkeypatch, web_settings):
    """Each check takes 64 MiB, and made-up usernames never lock, so a flood has to queue."""
    lock = threading.Lock()
    running = peak = 0

    def slow_check(_username: str, _password: str) -> None:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1

    monkeypatch.setattr(app.state.portal.authenticator, "check", slow_check)
    token = token_from(client.get("/login").text)

    def guess(n: int) -> int:
        data = {"username": f"made-up-{n}", "password": "x", "csrf_token": token}
        return client.post("/login", data=data, follow_redirects=False).status_code

    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(guess, range(12)))
    assert codes == [401] * 12
    assert peak == web_settings.login_max_parallel_checks


def test_a_test_clock_jump_does_not_end_a_lockout(web_settings, engine, panel):
    demo, real = _MovingClock(), _MovingClock()
    app = create_app(web_settings, engine, demo, session_secret=SECRET, clock_panel=panel,
                     session_clock=real)  # fmt: skip
    with portal_client(app) as client:
        for _ in range(web_settings.login_max_failures):
            assert _try_login(client, ADMIN, "wrong-password") == 401
        demo.moment += timedelta(hours=25)
        assert _try_login(client, ADMIN, ADMIN_PW) == 429
        real.moment += timedelta(minutes=web_settings.login_lockout_minutes + 1)
        assert _try_login(client, ADMIN, ADMIN_PW) == 303


def test_good_login_opens_the_list_and_is_logged(client, engine):
    log_in(client)
    response = client.get("/")
    assert response.status_code == 200
    assert "Ana Admin" in response.text
    with Session(engine) as session:
        event = session.exec(select(Event).where(Event.kind == "login")).one()
    assert event.actor == ADMIN


def test_session_cookie_is_secure_httponly_and_samesite_lax(client, web_settings):
    token = token_from(client.get("/login").text)
    response = client.post(
        "/login",
        data={"username": ADMIN, "password": ADMIN_PW, "csrf_token": token},
        follow_redirects=False,
    )
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "; secure" in cookie
    assert "; httponly" in cookie
    assert "; samesite=lax" in cookie
    days = timedelta(days=web_settings.session_cookie_days)
    assert f"max-age={int(days.total_seconds())}" in cookie


def test_login_starts_a_fresh_session_with_a_new_csrf_token(client):
    before = token_from(client.get("/login").text)
    after = log_in(client)
    assert before != after


def test_logout_ends_the_session(client, engine):
    token = log_in(client)
    response = client.post("/logout", data={"csrf_token": token}, follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/login")
    assert client.get("/", follow_redirects=False).status_code == 303
    with Session(engine) as session:
        assert session.exec(select(Event).where(Event.kind == "logout")).one().actor == ADMIN


def test_a_recruiter_removed_from_config_loses_access(client, engine, web_settings, panel,
                                                      recruiters):  # fmt: skip
    log_in(client)
    cookies = dict(client.cookies)
    trimmed = load_settings(overrides={"recruiters": recruiters[1:], "test_clock_enabled": True})
    app = create_app(trimmed, engine, CLOCK, session_secret=SECRET, clock_panel=panel)
    with portal_client(app, cookies) as other:
        assert other.get("/", follow_redirects=False).status_code == 303


# Server-side sessions, so a copied cookie can be cut off


def _cookie_session(client: TestClient) -> dict[str, Any]:
    """What the signed session cookie holds, read the way Starlette reads it."""
    signed = client.cookies[SESSION_COOKIE].encode()
    return json.loads(b64decode(TimestampSigner(SECRET).unsign(signed)))


def _logged_in(client: TestClient) -> bool:
    return client.get("/", follow_redirects=False).status_code == 200


def test_a_copied_cookie_stops_working_after_logout(app, client):
    token = log_in(client)
    with portal_client(app, dict(client.cookies)) as copy:
        assert _logged_in(copy)
        client.post("/logout", data={"csrf_token": token})
        assert not _logged_in(copy)


def test_a_copied_cookie_stops_working_after_logging_in_again(app, client):
    log_in(client)
    with portal_client(app, dict(client.cookies)) as copy:
        assert _logged_in(copy)
        log_in(client, RECRUITER, RECRUITER_PW)
        assert not _logged_in(copy)
        assert _logged_in(client)


def test_log_out_everywhere_ends_every_session_of_that_recruiter_only(app, client, engine):
    with portal_client(app) as laptop, portal_client(app) as colleague:
        log_in(laptop)
        log_in(colleague, RECRUITER, RECRUITER_PW)
        token = log_in(client)
        page = client.get("/").text
        assert 'action="/logout-everywhere"' in page
        response = client.post(
            "/logout-everywhere", data={"csrf_token": token}, follow_redirects=False
        )
        assert (response.status_code, response.headers["location"]) == (303, "/login")
        assert not _logged_in(client)
        assert not _logged_in(laptop)
        assert _logged_in(colleague)
    with Session(engine) as session:
        event = session.exec(select(Event).where(Event.kind == "logout_everywhere")).one()
    assert (event.actor, event.detail) == (ADMIN, {"sessions": 2})


def test_log_out_everywhere_needs_the_csrf_token(client):
    log_in(client)
    assert client.post("/logout-everywhere").status_code == 403
    assert _logged_in(client)


def test_an_expired_session_is_refused(web_settings, engine, panel):
    clock = _MovingClock()
    app = create_app(web_settings, engine, clock, session_secret=SECRET, clock_panel=panel)
    with portal_client(app) as client:
        log_in(client)
        lifetime = timedelta(days=web_settings.session_cookie_days)
        clock.moment += lifetime - timedelta(minutes=1)
        assert _logged_in(client)
        clock.moment += timedelta(minutes=1)
        assert not _logged_in(client)


def test_sessions_follow_their_own_clock_not_the_test_clock(web_settings, engine, panel):
    """A test clock jump past the session lifetime doesn't log the recruiter out."""
    test_clock, real_clock = _MovingClock(), _MovingClock()
    app = create_app(web_settings, engine, test_clock, session_secret=SECRET, clock_panel=panel,
                     session_clock=real_clock)  # fmt: skip
    with portal_client(app) as client:
        log_in(client)
        test_clock.moment += timedelta(days=web_settings.session_cookie_days * 2)
        assert _logged_in(client)
        real_clock.moment += timedelta(days=web_settings.session_cookie_days)
        assert not _logged_in(client)


def test_the_session_id_is_stored_hashed(client, engine):
    log_in(client)
    cookie = _cookie_session(client)
    assert set(cookie) == {"session_id", "csrf_token"}
    session_id = cookie["session_id"]
    with Session(engine) as session:
        row = session.exec(select(PortalSession)).one()
    assert row.id_hash == hashlib.sha256(session_id.encode()).hexdigest()
    assert session_id not in row.id_hash
    assert (row.username, row.created_at, row.revoked_at) == (ADMIN, CLOCK.now(), None)


def test_logout_marks_the_session_revoked(client, engine):
    token = log_in(client)
    client.post("/logout", data={"csrf_token": token})
    with Session(engine) as session:
        row = session.exec(select(PortalSession)).one()
    assert row.revoked_at == CLOCK.now()


# CSRF


def test_posts_without_the_csrf_token_are_refused(client):
    log_in(client)
    assert client.post("/logout").status_code == 403
    assert client.post("/logout", data={"csrf_token": "forged"}).status_code == 403
    assert client.post("/logout", headers={"X-CSRF-Token": "forged"}).status_code == 403
    assert client.get("/", follow_redirects=False).status_code == 200  # still logged in


def test_login_form_needs_the_csrf_token_too(client):
    client.get("/login")
    response = client.post("/login", data={"username": ADMIN, "password": ADMIN_PW})
    assert response.status_code == 403


def test_the_csrf_header_is_accepted_as_htmx_sends_it(client):
    token = log_in(client)
    response = client.post("/logout", headers={"X-CSRF-Token": token}, follow_redirects=False)
    assert response.status_code == 303


def test_pages_put_the_csrf_header_on_body_for_htmx(client):
    token = log_in(client)
    assert f'hx-headers=\'{{"X-CSRF-Token": "{token}"}}\'' in client.get("/").text


# The list


def test_list_shows_every_candidate_with_its_columns(client, people):
    log_in(client)
    html = client.get("/").text
    for text in ("Lucía Ferrer", "Marco Ruiz", "Sofía Herrera", "Name not given"):
        assert text in html
    assert "Verified" in html
    assert "Not now" in html
    assert "Not eligible" in html
    assert "No licence" in html  # reason
    assert "01 Mar 2027" in html  # ready by
    assert "Asked about pay" in html  # flag
    assert "Moped" in html
    assert "28010" in html
    assert f'href="/candidates/{people["lucia"]}"' in html


def test_a_booked_call_shows_in_the_list_and_on_the_candidate(client, engine, people):
    starts = datetime(2027, 1, 14, 9, 0, tzinfo=UTC)  # 10:00 in Madrid
    with session_scope(engine) as session:
        lucia = session.exec(select(Candidate).where(Candidate.full_name == "Lucía Ferrer")).one()
        assert lucia.id is not None
        session.add(Booking(candidate_id=lucia.id, country="ES", starts_at=starts,
                            created_at=starts))  # fmt: skip
        page = f"/candidates/{lucia.id}"
    log_in(client)
    html = client.get("/").text
    assert table_in(html).count("14 Jan 2027, 10:00") == 1
    assert [more["Call"] for _, more in cards_in(html) if "Call" in more] == [
        "14 Jan 2027, 10:00 CET"
    ]
    assert "Call booked" in client.get(page).text


def test_empty_list_says_so(client):
    log_in(client)
    assert "No candidates yet" in client.get("/").text


@pytest.mark.parametrize(
    ("query", "shown", "hidden"),
    [
        ("status=verified", ["Lucía Ferrer"], ["Marco Ruiz", "Sofía Herrera"]),
        ("status=not_now&status=not_eligible", ["Marco Ruiz", "Sofía Herrera"], ["Lucía Ferrer"]),
        ("country=MX", ["Sofía Herrera"], ["Lucía Ferrer", "Marco Ruiz"]),
        ("q=marco", ["Marco Ruiz"], ["Lucía Ferrer", "Sofía Herrera"]),
        ("status=verified&country=MX", [], ["Lucía Ferrer", "Sofía Herrera"]),
        ("status=bogus&country=XX", ["Lucía Ferrer", "Sofía Herrera"], []),  # unknown ignored
    ],
)
def test_filters(client, people, query, shown, hidden):
    log_in(client)
    html = client.get(f"/?{query}").text
    for name in shown:
        assert name in html
    for name in hidden:
        assert name not in html
    if not shown:
        assert "No candidates match these filters" in html


def test_filters_stay_selected_on_the_page(client, people):
    log_in(client)
    html = client.get("/?status=not_now&country=ES&q=mar").text
    assert 'value="not_now" checked' in html
    assert 'value="ES" selected' in html
    assert 'value="mar"' in html


def test_table_partial_for_htmx_pushes_the_list_url(client, people):
    log_in(client)
    response = client.get(
        "/candidates/table?status=not_now&q=marco", headers={"HX-Request": "true"}
    )
    assert response.status_code == 200
    assert "<html" not in response.text
    assert response.text.lstrip().startswith('<div id="candidate-table">')
    assert "Marco Ruiz" in response.text
    assert response.headers["HX-Push-Url"] == "/?status=not_now&q=marco"


def test_list_is_capped_by_the_setting(client, engine, recruiters, panel, people):
    capped = load_settings(overrides={"recruiters": recruiters, "portal_list_limit": 2})
    app = create_app(capped, engine, CLOCK, session_secret=SECRET, clock_panel=panel)
    with portal_client(app) as other:
        log_in(other)
        html = other.get("/").text
    assert table_in(html).count('href="/candidates/') == len(cards_in(html)) == 2
    assert "narrow the filters" in html


def test_candidate_text_is_escaped(client, engine, web_settings):
    seed(engine, web_settings, "whatsapp:+34600000009", name="<script>alert(1)</script>")
    log_in(client)
    html = client.get("/").text
    assert "<script>alert(1)</script>" not in html
    escaped = "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert escaped in table_in(html)
    assert escaped in cards_in(html)[0][0]
    assert f'More information<span class="visually-hidden"> about {escaped}</span>' in html


@pytest.mark.parametrize("path", ["/", "/candidates/table"])
def test_a_card_shows_name_and_status_and_the_rest_under_more_information(client, people, path):
    log_in(client)
    shown = cards_in(client.get(path).text)
    names = ("Lucía Ferrer", "Marco Ruiz", "Name not given")
    cards = {name: card for card in shown for name in names if name in card[0]}
    face, more = cards["Marco Ruiz"]
    assert f'<a href="/candidates/{people["marco"]}">Marco Ruiz</a>' in face
    assert "Not now</span>" in face
    assert "To review" not in face  # nothing for a recruiter to decide
    assert "No licence" not in face
    assert more["Reason"] == "No licence"
    assert more["Ready by"] == "01 Mar 2027"
    assert "Asked about pay" in more["Flags"]
    assert more.keys() == {"Reason", "Country", "Ready by", "Flags", "Last activity"}
    # Nobody gets an empty label.
    assert cards["Name not given"][1].keys() == {"Country", "Last activity"}
    assert cards["Lucía Ferrer"][1].keys() == {"Country", "Vehicle", "Postcode", "Last activity"}


def test_a_card_and_its_table_row_show_the_same_values(client, people):
    log_in(client)
    html = client.get("/").text
    rows, cards = rows_in(html), cards_in(html)
    assert len(rows) == len(cards) == len(people)
    for row, (face, more) in zip(rows, cards, strict=True):
        assert row.pop("Name") in face
        assert row.pop("Status") in face
        assert {heading: value for heading, value in row.items() if value} == more


# A candidate's card


def test_detail_shows_summary_stores_and_the_transcript_in_order(client, engine, web_settings,
                                                                 people):  # fmt: skip
    candidate_id = people["lucia"]
    with session_scope(engine) as session:
        row = store.get_or_create(session, "whatsapp:+34600000001", web_settings, CLOCK)[0]
        state = store.load_state(session, candidate_id)
        state.fields.stores_in_reach = [
            StoreDistance(store_id="es-chamberi", name="Sazón Chamberí", km=0.4,
                          vehicle_supplied=False),
            StoreDistance(store_id="es-centro", name="Sazón Centro", km=2.1,
                          vehicle_supplied=False),
        ]  # fmt: skip
        state.fields.stores_chosen = ["es-chamberi"]
        store.save_state(session, row, state, web_settings, CLOCK)
        store.record_inbound(session, row, "Hola, quiero trabajar", CLOCK, twilio_sid="SM1")
        store.record_outbound(session, row, "¡Hola! ¿Cómo te llamas?", CLOCK, sent_via="recorded",
                              status="recorded")  # fmt: skip
        store.record_outbound(session, row, "¿Sigues ahí?", CLOCK, sent_via="simulated_template",
                              status="simulated", template="nudge_24h", cost_usd=0.02)  # fmt: skip
    log_in(client)
    html = client.get(f"/candidates/{candidate_id}").text
    assert "Lucía Ferrer" in html
    assert "Status: verified" in html  # the stored summary text
    assert "Sazón Chamberí, 0.4 km" in html
    assert "Chosen" in html
    assert "Sazón Centro, 2.1 km" in html
    assert 'href="tel:+34600000001"' in html
    first, second, third = (html.index(t) for t in ("quiero trabajar", "Cómo te llamas", "Sigues"))
    assert first < second < third
    assert "msg-in" in html
    assert "msg-out" in html
    assert "Recorded" in html
    assert "Simulated: Nudge 24h" in html
    assert "$0.02" in html


def test_a_failed_send_shows_as_not_sent_in_the_transcript(client, engine, people):
    candidate_id = people["lucia"]
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        store.record_outbound(session, row, "¿Tienes moto?", CLOCK, sent_via="twilio",
                              status="failed")  # fmt: skip
        store.record_outbound(session, row, "¿Y coche?", CLOCK, sent_via="twilio",
                              status="sent")  # fmt: skip
    log_in(client)
    html = client.get(f"/candidates/{candidate_id}").text
    failed_at, delivered_at = html.index("¿Tienes moto?"), html.index("¿Y coche?")
    failed_item = html[html.rindex("<li", 0, failed_at) : failed_at]
    delivered_item = html[html.rindex("<li", 0, delivered_at) : delivered_at]
    assert "msg-failed" in failed_item
    assert "Not sent" in failed_item
    assert "msg-failed" not in delivered_item
    assert "Not sent" not in delivered_item
    assert "WhatsApp" in delivered_item


def test_pins_and_files_are_named_in_the_transcript_not_blank(client, engine, people):
    with session_scope(engine) as session:
        row = store.get_candidate(session, people["lucia"])
        store.record_inbound(session, row, "", CLOCK, twilio_sid="SMpin", pin=(40.4188, -3.7074),
                             attachment="pin")  # fmt: skip
        store.record_inbound(session, row, "", CLOCK, twilio_sid="SMvoice", media_count=1,
                             attachment="voice")  # fmt: skip
    log_in(client)
    html = client.get(f"/candidates/{people['lucia']}").text
    assert '<div class="body">[location pin]</div>' in html
    assert '<div class="body">[voice note]</div>' in html
    assert "40.4188" not in html


def test_unknown_candidate_is_404(client):
    log_in(client)
    assert client.get("/candidates/999").status_code == 404
    page = client.get("/candidates/999", headers={"Accept": "text/html"})
    assert page.status_code == 404
    assert "Not found" in page.text


# The test clock


def test_banner_shows_the_offset_on_every_page(client, engine):
    with session_scope(engine) as session:
        set_offset(session, timedelta(hours=25))
    assert "Test clock: <strong>+25 h</strong>" in client.get("/login").text
    log_in(client)
    assert "Test clock: <strong>+25 h</strong>" in client.get("/").text


def test_no_banner_when_the_test_clock_is_off(engine, recruiters, panel):
    settings = load_settings(overrides={"recruiters": recruiters, "test_clock_enabled": False})
    app = create_app(settings, engine, CLOCK, session_secret=SECRET, clock_panel=panel)
    with portal_client(app) as other:
        log_in(other)
        html = other.get("/").text
        token = token_from(html)
        assert "Test clock" not in html
        assert other.post("/admin/clock/reset", data={"csrf_token": token}).status_code == 404


def test_panel_shows_for_admins_only(client):
    log_in(client)
    assert "Test clock panel" in client.get("/").text
    client.cookies.clear()
    log_in(client, RECRUITER, RECRUITER_PW)
    html = client.get("/").text
    assert "Test clock: " in html  # everyone sees the banner
    assert "Test clock panel" not in html


@pytest.mark.parametrize("path", ["/admin/clock/next", "/admin/clock/jump", "/admin/clock/reset"])
def test_panel_routes_refuse_non_admins(client, panel, path):
    token = log_in(client, RECRUITER, RECRUITER_PW)
    response = client.post(path, data={"csrf_token": token, "hours": "1"})
    assert response.status_code == 403
    assert panel.calls == []


def test_panel_routes_need_the_csrf_token(client, panel):
    log_in(client)
    assert client.post("/admin/clock/jump", data={"hours": "25"}).status_code == 403
    assert panel.calls == []


def test_panel_buttons_call_the_test_clock_and_are_audited(client, engine, panel):
    token = log_in(client)
    htmx = {"HX-Request": "true", "X-CSRF-Token": token}
    response = client.post("/admin/clock/next", headers=htmx)
    assert "Ran the next event" in response.text
    assert response.text.lstrip().startswith('<div id="test-clock">')
    assert "Jumped 25 h" in client.post("/admin/clock/jump", data={"hours": "25"},
                                        headers=htmx).text  # fmt: skip
    assert "Jumped 1.5 h" in client.post("/admin/clock/jump", data={"hours": "1.5"},
                                         headers=htmx).text  # fmt: skip
    assert "Clock reset" in client.post("/admin/clock/reset", headers=htmx).text
    assert panel.calls == [("next", None), ("jump", 25.0), ("jump", 1.5), ("reset", None)]
    with Session(engine) as session:
        kinds = [e.kind for e in session.exec(select(Event).where(Event.actor == ADMIN))]
    assert kinds.count("test_clock_jump") == 2
    assert {"test_clock_next", "test_clock_reset"} <= set(kinds)


def test_panel_without_htmx_goes_back_to_the_list(client, panel):
    token = log_in(client)
    response = client.post("/admin/clock/reset", data={"csrf_token": token},
                           follow_redirects=False)  # fmt: skip
    assert (response.status_code, response.headers["location"]) == (303, "/")
    assert panel.calls == [("reset", None)]


@pytest.mark.parametrize("hours", ["0", "-1", "169", "nan", "soon"])
def test_jump_refuses_amounts_outside_the_limit(client, panel, hours):
    token = log_in(client)
    response = client.post("/admin/clock/jump", data={"hours": hours},
                           headers={"HX-Request": "true", "X-CSRF-Token": token})  # fmt: skip
    assert "up to 168" in response.text
    assert panel.calls == []


def test_panel_hidden_without_a_test_clock(engine, web_settings):
    app = create_app(web_settings, engine, CLOCK, session_secret=SECRET)
    with portal_client(app) as other:
        token = log_in(other)
        assert "Test clock panel" not in other.get("/").text
        assert other.post("/admin/clock/reset", data={"csrf_token": token}).status_code == 404


# Headers and start-up


@pytest.mark.parametrize("path", ["/healthz", "/login", "/"])
def test_security_headers_on_every_response(client, path, web_settings):
    response = client.get(path, follow_redirects=False)
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value
    days = web_settings.hsts_max_age_days
    assert response.headers["Strict-Transport-Security"] == f"max-age={int(days * 86400)}"
    csp = response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp
    assert "'unsafe-inline'" not in csp


@pytest.mark.parametrize("path", ["/login", WEBHOOK_PATH])
def test_a_body_over_the_limit_is_refused_before_it_is_all_read(client, web_settings, path):
    limit = web_settings.max_request_body_bytes
    assert client.post(path, content=b"x" * limit).status_code != 413
    refused = client.post(path, content=b"x" * (limit + 1))
    assert refused.status_code == 413
    assert "Content-Security-Policy" in refused.headers


def test_the_body_limit_counts_what_arrives_and_stops_reading():
    """No Content-Length to trust, as with a chunked upload."""
    read = 0
    statuses: list[int] = []

    async def receive() -> Message:
        nonlocal read
        read += 1
        return {"type": "http.request", "body": b"x" * 10, "more_body": True}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    async def never(_scope: Scope, _receive: Receive, _send: Send) -> None:
        raise AssertionError("the app was called")

    limited = BodyLimitMiddleware(never, max_bytes=25)
    asyncio.run(limited({"type": "http", "method": "POST", "headers": []}, receive, send))
    assert statuses == [413]
    assert read == 3


def test_the_server_logs_no_query_strings_and_no_twilio_urls(monkeypatch):
    """The portal's search puts a name in the query; Twilio's URLs hold the account SID."""
    served: dict[str, Any] = {}
    monkeypatch.setattr(run, "upgrade_database", lambda: None)
    monkeypatch.setattr(run.uvicorn, "run", lambda *_args, **kwargs: served.update(kwargs))
    run.main()
    assert served["access_log"] is False
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


def test_pages_load_pinned_assets_with_integrity(client):
    html = client.get("/login").text
    assert html.count('integrity="sha384-') == 2
    assert "@2.1.1" in html
    assert "@2.0.4" in html


def test_create_app_refuses_a_short_session_secret(engine, web_settings):
    with pytest.raises(ValueError, match="at least"):
        create_app(web_settings, engine, CLOCK, session_secret="short")


def test_the_app_refuses_to_start_without_a_phone_hash_key(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", SECRET)
    monkeypatch.delenv("PHONE_HASH_KEY")
    with pytest.raises(RuntimeError, match="PHONE_HASH_KEY"):
        app_main()
    with pytest.raises(RuntimeError, match="PHONE_HASH_KEY"):
        store.hash_phone("whatsapp:+34600000001")


def test_session_secret_must_be_set(monkeypatch):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        session_secret_from_env()
    monkeypatch.setenv("SESSION_SECRET", SECRET)
    assert session_secret_from_env() == SECRET
