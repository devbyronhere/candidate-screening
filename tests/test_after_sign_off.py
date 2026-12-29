"""What happens around a rejection notice: someone writes back, their answers changed before anyone
decided, or it isn't clear what they were told (docs/decisions/human-sign-off-on-outcomes.md)."""

from __future__ import annotations

import asyncio
import hashlib
import html
import re
from datetime import timedelta
from email.utils import format_datetime
from typing import Any

import httpx
import pytest

from conftest import ex, make_settings
from fakes import FakeGateway
from screening import sign_off
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.agent.wording import rejection_notice
from screening.clock import SystemClock
from screening.conversation import handle_inbound
from screening.db import session_scope
from screening.scheduler import run_tick
from screening.sending import LoggedMessage, Outbound, SendResult, may_have_gone
from screening.store import candidates as store
from screening.store import sign_offs
from screening.twilio_api import TwilioSender
from screening.vocab import Status
from screening.web.labels import NOTICE_LABELS, answer_changes
from test_sign_off import (  # noqa: F401
    NOTE,
    PHONE,
    Desk,
    check,
    check_form,
    cut_off,
    desk,
)
from test_twilio import MESSAGES_PATH, FakeTwilio
from test_web import recruiters, token_from  # noqa: F401

LOOK_AGAIN = "Un reclutador volverá a mirar tu solicitud"
WHO_TO_ASK = "escribe a seleccion@gruposazon.example y te responderá una persona"


@pytest.fixture
def told(desk) -> Desk:  # noqa: F811
    desk.post("confirm", desk.form())
    assert not desk.waiting()
    return desk


def says(at: Desk, text: str, **answers: Any) -> str:
    """The candidate writes. Returns what they hear."""
    before = len(at.outbound())
    at.candidate_changes(text, **answers)
    [reply] = at.outbound()[before:]
    return reply.body


# Writing after the notice


def test_writing_after_the_notice_gets_them_looked_at_again_and_they_hear_it_once(told):
    assert LOOK_AGAIN in says(told, "Ya tengo el carnet", licence_held=True)
    assert told.waiting()
    assert LOOK_AGAIN not in says(told, "Es el A2", licence_class="A2")
    assert told.waiting()


def test_a_message_with_no_new_answer_counts_too(told):
    assert LOOK_AGAIN in says(told, "Creo que os habéis equivocado conmigo")
    assert "Wrote after the message" in told.client.get("/review").text
    page = html.unescape(told.page())
    assert "Wrote after the message" in page
    # The recruiter can leave it as it is, and then a new message starts over.
    told.post("keep", told.form(note="Nothing new"))
    assert not told.waiting()
    assert LOOK_AGAIN in says(told, "Mirad otra vez, por favor")
    assert told.waiting()


@pytest.mark.parametrize("text", ["ok", "Gracias!", "Vale, muchas gracias 🙏", "👍", "Thank you"])
def test_a_bare_thanks_after_the_notice_changes_nothing(told, text):
    assert LOOK_AGAIN not in says(told, text)
    assert not told.waiting()


def test_stop_after_the_notice_changes_nothing(told):
    assert LOOK_AGAIN not in says(told, "STOP", opt_out=True)
    assert not told.waiting()


def test_why_after_the_notice_gets_the_contact_address_and_a_flag(told):
    question = {"questions": ["¿Por qué?"]}
    for _ in range(2):  # every time they ask
        reply = says(told, "¿Por qué?", **question)
        assert WHO_TO_ASK in reply
        assert "reclutador" not in reply
    assert told.waiting()
    assert "Asked about the decision" in told.client.get("/review").text
    # Something new after a question still gets them told.
    assert LOOK_AGAIN in says(told, "Ya tengo el A2", licence_held=True, licence_class="A2")


def test_an_answer_and_a_question_together_get_both_lines(told):
    reply = says(told, "Tengo el A2. ¿Y ahora?", licence_held=True, licence_class="A2",
                 questions=["¿Y ahora?"])  # fmt: skip
    assert LOOK_AGAIN in reply
    assert WHO_TO_ASK in reply


def test_our_line_is_never_followed_by_a_yes_to_an_older_question(told):
    with session_scope(told.engine) as session:
        state = store.load_state(session, told.id)
        state.fields.keep_me, state.progress.keep_me_pending = None, True
        store.save_state(session, store.get_candidate(session, told.id), state, told.settings,
                         told.clock)  # fmt: skip
    says(told, "Creo que os habéis equivocado")
    assert told.state().last_step == "done"


def test_the_id_number_warning_still_opens_the_reply(told):
    reply = says(told, "Mi DNI es 12345678Z, mirad otra vez")
    assert LOOK_AGAIN in reply
    assert not reply.startswith("Gracias por escribirnos")


@pytest.mark.parametrize("notice", ["off", "opted_out", "failed", "sending"])
def test_no_promise_when_they_may_not_have_had_the_notice(told, notice):
    told.set_notice(notice)
    assert LOOK_AGAIN not in says(told, "Creo que os habéis equivocado")


def test_someone_moved_on_by_a_recruiter_is_not_after_a_notice(desk):  # noqa: F811
    desk.post("overturn", desk.form(new_status="not_now", note=NOTE))
    assert LOOK_AGAIN not in says(desk, "Hola otra vez")
    assert not desk.waiting()


@pytest.mark.parametrize(
    ("text", "answers"),
    [("No, creo que os habéis equivocado, miradlo otra vez", {"keep_me": "no"}),
     ("Sí, y mirad mi solicitud otra vez por favor", {"keep_me": "yes"})],
)  # fmt: skip
def test_a_second_look_asked_for_with_the_keep_me_answer_counts(told, text, answers):
    says(told, "ok")  # which gets the keep-me question
    assert told.state().last_step == "keep_me"
    assert LOOK_AGAIN in says(told, text, **answers)
    assert told.waiting()
    assert told.state().fields.keep_me == answers["keep_me"]


@pytest.mark.parametrize("text", ["No", "no gracias", "No, gracias!"])
def test_a_plain_no_is_a_late_answer_but_no_look_again_is_a_request(told, text):
    assert LOOK_AGAIN not in says(told, text)
    assert not told.waiting()
    assert LOOK_AGAIN in says(told, "No, mirad otra vez")
    assert told.waiting()


def says_with_the_model_down(at: Desk, text: str) -> None:
    at.clock.advance(timedelta(minutes=5))
    asyncio.run(
        handle_inbound(at.engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=None,
                       gateway=FakeGateway(extractions=[None]), senders=at.senders,
                       settings=at.settings, clock=at.clock)
    )  # fmt: skip


def ticks(at: Desk, *readings: Any) -> None:
    """Every retry falls due, and the model answers with ``readings``, then is down again."""
    gateway = FakeGateway(extractions=[*readings, *[None] * 10])
    for _ in at.settings.stalled_turn_retry_minutes:
        at.clock.advance(timedelta(minutes=max(at.settings.stalled_turn_retry_minutes)))
        asyncio.run(run_tick(at.engine, at.settings, at.clock, at.senders, gateway))


def test_writing_back_with_the_model_down_still_gets_a_second_look(told):
    before = len(told.outbound())
    says_with_the_model_down(told, "Ya tengo el A2")
    assert told.waiting()  # straight away, not only once the retries have run out
    ticks(told)
    heard = [m.body for m in told.outbound()[before:]]
    assert LOOK_AGAIN in heard[-1]
    assert not any("seguir con tu solicitud" in text for text in heard)
    assert "Wrote after the message" in told.client.get("/review").text


def test_a_retry_that_works_says_a_recruiter_will_look_again(told):
    says_with_the_model_down(told, "Ya tengo el A2")
    ticks(told, ex(licence_held=True, licence_class="A2"))
    assert LOOK_AGAIN in told.outbound()[-1].body
    assert told.waiting()


def test_a_message_the_model_never_read_is_not_lost_behind_an_ok(told):
    says_with_the_model_down(told, "Creo que os habéis equivocado")
    says(told, "ok")
    assert told.waiting()


def test_a_bare_thanks_with_the_model_down_waits_for_the_retry(told):
    says_with_the_model_down(told, "Gracias")
    assert not told.waiting()
    ticks(told, ex())
    assert not told.waiting()
    assert LOOK_AGAIN not in told.outbound()[-1].body


@pytest.mark.parametrize("notice", ["failed", "sending", "off"])
def test_with_the_model_down_nobody_rejected_is_told_they_carry_on(told, notice):
    told.set_notice(notice)
    says_with_the_model_down(told, "¿Hola?")
    ticks(told)
    assert "seguir con tu solicitud" not in told.outbound()[-1].body
    assert told.waiting()


@pytest.mark.parametrize("action", ["arrived", "contacted"])
def test_someone_who_answered_a_cut_off_notice_stays_in_to_review(cut_off, action):  # noqa: F811
    says(cut_off, "Creo que os habéis equivocado, miradlo otra vez")
    cut_off.senders.log.status = "delivered"
    page = check(cut_off)
    assert "They've written since" in page
    assert "they stay in To review" in page
    [shown] = set(re.findall(r'name="shown_try" value="([^"]+)"', page))
    after = cut_off.post(action, {"csrf_token": token_from(page), "shown_try": shown})
    assert cut_off.decision().notice == ("sent" if action == "arrived" else "contacted")
    assert "Wrote after the message" in after
    assert cut_off.waiting()


@pytest.mark.parametrize("text", [None, "Vale, gracias"])
def test_it_arrived_settles_it_when_they_had_nothing_to_add(cut_off, text):  # noqa: F811
    if text:
        says(cut_off, text)
    cut_off.senders.log.status = "delivered"
    page = check(cut_off)
    assert ("They've written since" in page) is bool(text)
    [shown] = set(re.findall(r'name="shown_try" value="([^"]+)"', page))
    cut_off.post("arrived", {"csrf_token": token_from(page), "shown_try": shown})
    assert not cut_off.waiting()


def test_the_same_rejection_is_never_offered_twice(told):
    shown = told.decision().round
    first = rejection_notice(told.state(), told.settings, "licence")
    old_form = {"shown_notice": f"message-{hashlib.sha256(first.encode()).hexdigest()[:16]}"}
    says(told, "¿Por qué?", questions=["¿Por qué?"])
    page = html.unescape(told.page())
    assert "They already got this message" in page
    assert "Confirm and send" not in page
    assert "Keep the decision" in page
    assert "Move them" in page
    # Nor does a click made up to look like one send it.
    told.post("confirm", told.form(**old_form))
    assert len(told.text.sent) == 1
    assert told.decision().round == shown


def test_a_changed_answer_still_opens_a_new_notice(told):
    says(told, "Tengo el B", licence_held=True, licence_class="B", licence_years_held=1)
    page = html.unescape(told.page())
    assert "Confirm and send" in page
    assert "They already got this message" not in page


def test_an_answer_put_back_is_the_same_rejection(told):
    says(told, "Ya tengo el A2", licence_held=True, licence_class="A2")
    says(told, "Perdona, no tengo carnet", licence_held=False)
    page = html.unescape(told.page())
    assert "They already got this message" in page
    assert "Confirm and send" not in page


def test_someone_a_recruiter_told_is_not_said_to_have_got_a_message(told):
    told.set_notice("contacted")
    says(told, "¿Por qué?", questions=["¿Por qué?"])
    page = html.unescape(told.page())
    assert "They've already been told" in page
    assert "Confirm and send" not in page


# A draft whose answers changed before anyone decided


@pytest.fixture
def drafted(desk) -> Desk:  # noqa: F811
    """The draft with every other question answered, so a change leads to a new outcome."""
    with session_scope(desk.engine) as session:
        state = store.load_state(session, desk.id)
        f = state.fields
        f.availability, f.preferred_schedule = "part_time", "evening"
        f.shift_grid, f.experience_years = {"mon": ["dinner"]}, 1
        state.confirm("shift_grid")
        state.confirm("readback")
        store.save_state(session, store.get_candidate(session, desk.id), state, desk.settings,
                         desk.clock)  # fmt: skip
    return desk


def test_a_first_draft_that_no_longer_fails_opens_the_chat_and_cannot_be_confirmed(drafted):
    old = drafted.form()
    drafted.candidate_changes(licence_held=True, licence_class="A2")
    assert drafted.state().status is Status.QUALIFIED
    assert not drafted.waiting()
    after = html.unescape(drafted.post("confirm", old))
    assert "isn't waiting for a review" in after
    assert not drafted.decided()
    assert drafted.state().status is Status.QUALIFIED


def test_a_first_draft_is_out_of_to_review_until_its_new_outcome(drafted):
    old = drafted.form()
    drafted.candidate_changes(licence_held=True, licence_class="A2", insured_for_rider="no")
    assert drafted.state().status is Status.IN_PROGRESS
    assert not drafted.waiting()
    drafted.post("confirm", old)
    assert not drafted.decided()
    for _ in range(2):  # insurance is asked again in plain words, then if they plan to get it
        drafted.candidate_changes("no", insured_for_rider="no")
    drafted.candidate_changes("no", plan_has_plan=False)
    assert drafted.waiting()
    assert "un seguro que cubra los repartos" in html.unescape(drafted.page())
    drafted.post("confirm", drafted.form())
    assert drafted.decision().reason == "not_insured"


def test_a_first_draft_put_back_reads_as_before(drafted):
    drafted.candidate_changes(licence_held=True, licence_class="A2")
    drafted.candidate_changes("Que no, no tengo carnet", licence_held=False)
    drafted.candidate_changes("no", plan_has_plan=False)
    page = html.unescape(drafted.page())
    assert "Licence: none" not in page
    assert "Changed their answers" not in page
    assert "Confirm and send" in page


def test_a_first_draft_that_contradicts_a_document_stays_for_the_recruiter(drafted):
    old = drafted.form()
    drafted.holds("licence")
    drafted.candidate_changes(licence_held=True, licence_class="A2")
    assert drafted.state().status is Status.NOT_ELIGIBLE
    page = html.unescape(drafted.page())
    assert "Licence: none, now A2" in page
    assert "Confirm and send" not in page
    assert "No licence" not in page.split("Summary")[0].split("sign-off")[-1]
    assert "Licence: none, now A2" in drafted.client.get("/review").text
    drafted.post("confirm", drafted.form(shown_notice=old["shown_notice"]))
    assert not drafted.decided()
    drafted.post("overturn", drafted.form(new_status="qualified", note=NOTE))
    assert drafted.state().status is Status.QUALIFIED


def test_stop_before_the_new_outcome_leaves_the_draft_and_what_changed(drafted):
    drafted.candidate_changes(licence_held=True, licence_class="A2", insured_for_rider="no")
    drafted.candidate_changes("STOP")
    assert drafted.state().status is Status.NOT_ELIGIBLE
    assert drafted.waiting()
    page = html.unescape(drafted.page())
    assert "Licence: none, now A2" in page
    assert "Insurance covers deliveries: yes, now no" in page
    drafted.post("confirm", drafted.form())
    assert drafted.decision().notice == "opted_out"


# What the notice says


@pytest.mark.parametrize("name", ["{nombre}", "{x", "Marco {apellido}"])
def test_a_name_in_curly_braces_never_swaps_the_notice(desk, name):  # noqa: F811
    with session_scope(desk.engine) as session:
        state = store.load_state(session, desk.id)
        state.memory.preferred_name = name
        store.save_state(session, store.get_candidate(session, desk.id), state, desk.settings,
                         desk.clock)  # fmt: skip
    desk.post("confirm", desk.form())
    [sent] = desk.text.sent
    assert "no cumples los requisitos" in sent.text
    assert "{" not in sent.text


def test_a_notice_with_a_gap_in_it_is_held_back_and_says_so(desk, monkeypatch):  # noqa: F811
    monkeypatch.setattr("screening.sign_off.rejection_notice", lambda *_: "Hola {oops}")
    page = html.unescape(desk.page())
    assert "this message has a gap in it" in page
    assert "Confirm and send" not in page
    after = desk.post("confirm", desk.form())
    assert desk.text.sent == []
    assert desk.outbound() == []
    assert "Not sent" in after
    assert "had a gap in it" in after
    assert desk.waiting()
    assert "Not told" in desk.client.get("/review").text


def test_the_spanish_motorbike_reason_includes_b_held_for_years(settings):
    """Someone who has held a B for two and a half years only has to wait."""
    state = CandidateState(phone=PHONE, country="ES", language="es")
    state.fields.own_vehicle, state.fields.vehicle_type = True, "motorbike"
    state.fields.licence_held, state.fields.licence_class = True, "B"
    state.fields.licence_years_held = 2.5
    assert "(A1, A2, A o B con 3 años)" in rejection_notice(state, settings, "licence")


# What the recruiter reads


def test_sent_claims_no_more_than_we_know():
    assert NOTICE_LABELS["sent"] == "Sent on WhatsApp"


def test_an_answer_without_its_type_reads_properly():
    none = {"licence_held": False, "own_vehicle": False}
    yes = {"licence_held": True, "own_vehicle": True}
    assert answer_changes(none, yes) == [
        "Vehicle: none, now yes, type not given",
        "Licence: none, now yes, type not given",
    ]


def test_already_decided_is_true_for_the_same_recruiter_in_two_tabs(desk):  # noqa: F811
    form = desk.form(new_status="qualified", note=NOTE)
    desk.post("confirm", form)
    after = desk.post("overturn", form)
    assert "Someone else" not in after
    assert "This one was already decided" in after


@pytest.mark.parametrize("status", ["failed", None])
def test_the_check_does_not_say_we_do_not_know_when_twilio_does(cut_off, status):  # noqa: F811
    cut_off.senders.log.status = status
    page = check(cut_off)
    assert "We don't know" not in page
    assert "Twilio's log shows" in page


def test_the_time_to_look_for_is_the_real_one(cut_off):  # noqa: F811
    """The test clock says January 2027. Twilio's log doesn't follow it."""
    cut_off.senders.log.down = True
    page = check(cut_off)
    now = SystemClock().now()
    assert any(f"around {d:%d %b %Y}" in page for d in (now, now + timedelta(days=1)))


# Every try counts


def test_a_restart_before_the_send_was_logged_says_we_do_not_know(cut_off):  # noqa: F811
    """The decision is saved just before the event, so a restart between them leaves no event."""
    with session_scope(cut_off.engine) as session:
        for event in sign_offs.sends(session, cut_off.id, cut_off.decision().id):
            session.delete(event)
    assert "We don't know if the first message arrived" in check(cut_off)
    cut_off.post("retry-notice", check_form(cut_off))
    assert cut_off.decision().notice == "recorded"


def in_twilio_s_log(body: str, status: str) -> dict[str, Any]:
    """One message as Twilio's docs show it in the reply to "read multiple Message resources"."""
    made = format_datetime(SystemClock().now())
    return {
        "account_sid": "ACtest", "api_version": "2010-04-01", "body": body, "date_created": made,
        "date_sent": None if status == "queued" else made, "date_updated": made,
        "direction": "outbound-api", "error_code": None, "error_message": None,
        "from": make_settings().twilio_whatsapp_from, "messaging_service_sid": None,
        "num_media": "0", "num_segments": "1", "price": None, "price_unit": "USD",
        "sid": "SMlogged", "status": status, "subresource_uris": {}, "to": "whatsapp:+34600000001",
        "uri": f"{MESSAGES_PATH[:-5]}/SMlogged.json",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("status", "arrival", "sends"),
    [("delivered", "arrived", False), ("read", "arrived", False), ("queued", "on_its_way", False),
     ("undelivered", "did_not_arrive", True), (None, "not_there", True)],
)  # fmt: skip
def test_the_lookup_reads_twilio_s_own_reply(cut_off, status, arrival, sends):  # noqa: F811
    """Through the real client, with the notice on the second page: Twilio sorts by when a message
    went, and one still queued has no such date."""
    notice = cut_off.text.sent[0].text
    first = [in_twilio_s_log("Mensaje de antes", "read")]
    first[0]["date_created"] = "Wed, 13 May 2026 10:00:00 +0000"
    second = [in_twilio_s_log(notice, status)] if status else []

    def reply(request: httpx.Request) -> httpx.Response:
        more = "PageToken" not in request.url.params
        following = f"{MESSAGES_PATH}?Page=1&PageToken=PAMMc2" if more else None
        page = {"page_size": 1, "messages": first if more else second, "next_page_uri": following}
        return httpx.Response(200, json=page)

    twilio = FakeTwilio(routes={("GET", MESSAGES_PATH): reply})
    cut_off.senders.log = twilio.client(cut_off.settings)
    decided = cut_off.decision().id
    found = asyncio.run(
        sign_off.find_arrival(
            cut_off.engine, cut_off.id, decided, cut_off.senders, cut_off.settings
        )
    )
    assert found == arrival
    assert ("Yes, I checked and it didn't arrive" in check(cut_off)) is sends


def test_an_earlier_try_that_arrived_stops_the_next_one(cut_off):  # noqa: F811
    """10:00 got through unseen, 10:25 was cut off too. Twilio's log only has the first."""
    log = cut_off.senders.log
    form = check_form(cut_off)
    cut_off.text.dropping = True
    log.down = True
    cut_off.post("retry-notice", form)
    cut_off.text.dropping = False
    log.down = False
    with session_scope(cut_off.engine) as session:
        first, _ = [e for e in sign_offs.sends(session, cut_off.id, cut_off.decision().id)][:2]
        early = SystemClock().now() - timedelta(minutes=25)
        first.detail = first.detail | {"started": early.isoformat()}
        session.add(first)
    log.status, log.age = "delivered", timedelta(minutes=25)
    assert "it was delivered" in check(cut_off)
    assert "Send it</button>" not in check(cut_off)


def test_a_clear_failure_after_a_cut_off_try_still_needs_the_check(cut_off):  # noqa: F811
    async def refuse(_: Outbound) -> SendResult:
        return SendResult(status="failed", sent_via="twilio", error="twilio_63016")

    form = check_form(cut_off)
    cut_off.text.send = refuse
    after = cut_off.post("retry-notice", form)
    assert "/send-again" in after
    assert "Sent again" in after
    assert ", failed" in after


async def test_a_twilio_server_error_with_its_own_code_may_have_gone(settings):
    twilio = FakeTwilio()
    twilio.routes[("POST", MESSAGES_PATH)] = lambda _: httpx.Response(500, json={"code": 20500})
    sender = TwilioSender(twilio.client(settings), settings)
    result = await sender.send(Outbound(to=PHONE, text="hola"))
    assert result.status == "failed"
    assert may_have_gone(result)
    twilio.routes[("POST", MESSAGES_PATH)] = lambda _: httpx.Response(400, json={"code": 63016})
    assert not may_have_gone(await sender.send(Outbound(to=PHONE, text="hola")))


def test_an_older_try_that_failed_does_not_hide_an_unclear_later_one(cut_off):  # noqa: F811
    log = cut_off.senders.log
    form = check_form(cut_off)
    cut_off.text.dropping = True
    cut_off.post("retry-notice", form)
    now = SystemClock().now()
    with session_scope(cut_off.engine) as session:
        first = sign_offs.sends(session, cut_off.id, cut_off.decision().id)[0]
        first.detail = first.detail | {"started": (now - timedelta(minutes=25)).isoformat()}
        session.add(first)

    async def sent_to(_: str) -> list[LoggedMessage]:
        ours = cut_off.text.sent[0].text
        return [LoggedMessage("Some other message", "delivered", now),
                LoggedMessage(ours, "undelivered", now - timedelta(minutes=25))]  # fmt: skip

    log.sent_to = sent_to
    assert "couldn't get a clear answer" in check(cut_off)
