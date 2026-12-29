"""A recruiter's decisions in the portal: the To review list, and on a candidate's page Confirm,
Overturn and Keep, plus Try again and I've told them for a notice that failed
(docs/decisions/human-sign-off-on-outcomes.md).

The buttons are plain form posts that answer with a redirect back to the candidate, so reloading
the page never repeats a decision. HTMX follows the same redirect and swaps the page's content.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.responses import RedirectResponse, Response

from screening import sign_off
from screening.after_outcome import answers_of
from screening.agent.state import CandidateState
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate, SignOff
from screening.store import candidates as store
from screening.store import portal as portal_store
from screening.store import sign_offs
from screening.vocab import WHATSAPP, Status
from screening.web.auth import current_recruiter
from screening.web.context import Portal, get_portal, render
from screening.web.labels import FLAG_LABELS, STATUS_LABELS, answer_changes, waiting_label

router = APIRouter()
PortalDep = Annotated[Portal, Depends(get_portal)]

# Why a click didn't go through, by ``sign_off.Result``. The page never shows anything else, so a
# made-up ``?problem=`` in a link does nothing.
PROBLEMS: dict[str, str] = {
    "already_decided": "This one was already decided, so your click changed nothing. "
    "The decision is below.",
    "not_a_draft": "This candidate isn't waiting for a review.",
    "wrote_since": "They wrote after you opened this page. Read their last message, then decide.",
    "answers_updated": "Their answers were updated after you opened this page. "
    "Check them, then decide.",
    "unread_message": "The agent hasn't been able to read their last message yet and will try "
    "again. Wait a few minutes, then decide.",
    "notice_changed": "The message, or how it goes out, changed after you opened this page. "
    "Check it below first.",
    "already_retried": "This message was already dealt with. What happened is below.",
    "decision_replaced": "This candidate has changed since, so that message no longer applies.",
    "reason_needed": "Fill in the reason, up to "
    f"{SIGN_OFF_NOTE_MAX_LENGTH} characters, and pick a status if you're moving them.",
}


# What Twilio's log said about a notice that was cut off, by ``sign_off.Arrival``. "unknown" has its
# own wording in send_again.html, since someone then has to look by hand.
ARRIVALS: dict[str, str] = {
    "arrived": "it was delivered. Mark it below, and nothing more is sent.",
    "on_its_way": "it has the message, and it isn't confirmed as delivered yet. It can still "
    "arrive, for example when their phone is back on. Look again later, or mark it below.",
    "did_not_arrive": "it couldn't be delivered.",
    "not_there": "it has no record of the message, so it never went out.",
    "sample": "This is a sample candidate, so nothing was ever sent.",
}


def review_context(session: Session, portal: Portal, row: Candidate) -> dict[str, Any] | None:
    """The sign-off box on a candidate's page: what to decide, and every decision made. None for a
    candidate who never needed one."""
    assert row.id is not None
    made = sign_offs.history(session, row.id)
    review = sign_off.open_review(session, row, portal.settings, portal.clock)
    if review is None and not made:
        return None
    tries = sign_off.tries(session, row.id)
    past = [_shown_decision(portal, row, d, tries.get(d.id or 0, [])) for d in made]
    # While a review is open every decision is in the past; otherwise the last one is on top.
    context: dict[str, Any] = {
        "open": None,
        "decision": None,
        "earlier": past,
        "untold": None,
        "recorded_only": row.channel == WHATSAPP and portal.senders.text.name == "recorded",
        "seen": sign_off.seen_now(session, row),
    }
    if review is None:
        untold = sign_off.open_retry(session, row, portal.settings, portal.clock)
        return context | {
            "untold": untold,
            "window_closes": _window_closes(portal, row, untold.notice if untold else None),
            "decision": past[-1],
            "earlier": past[:-1],
            "wrote_since": row.last_inbound_at is not None
            and row.last_inbound_at > made[-1].decided_at,
        }
    return context | {
        "open": review,
        **_waiting(portal, row),
        "changes": _changes(row, made),
        "back": _why_back(row),
        "reasons": [r.value for r in review.reasons],
        "notice": review.notice,
        "window_closes": _window_closes(portal, row, review.notice),
        "moves": {s.value: STATUS_LABELS[s] for s in review.moves},
        "note_max": SIGN_OFF_NOTE_MAX_LENGTH,
    }


def _window_closes(portal: Portal, row: Candidate, notice: sign_off.Notice | None) -> str:
    return portal.local_time(notice.window_closes_at, row.country) if notice else ""


def _name(portal: Portal, username: str) -> str:
    recruiter = portal.authenticator.recruiter(username)
    return recruiter.name if recruiter is not None else username


def _shown_decision(
    portal: Portal, row: Candidate, made: SignOff, tries: list[sign_off.Try]
) -> dict[str, Any]:
    return {
        "row": made,
        "sending": made.notice == sign_offs.NOT_KNOWN and sign_offs.is_sending(made.candidate_id),
        "by": _name(portal, made.decided_by),
        "at": portal.local_time(made.decided_at, row.country),
        "tries": [
            {
                "by": _name(portal, t.by),
                "at": portal.local_time(t.at, row.country),
                "status": t.status,
            }
            for t in tries
        ],
    }


def _changes(row: Candidate, made: list[SignOff]) -> list[str]:
    """What they changed since the last decision, or since the draft, as "Licence: none, now B"."""
    state = CandidateState.model_validate(row.state)
    before = made[-1].answers if made else state.progress.answers_before_change
    return answer_changes(before, answers_of(state)) if before else []


def _why_back(row: Candidate) -> str:
    """Why someone is waiting again, or a draft reads differently now. "" for an ordinary draft."""
    return next((FLAG_LABELS[f] for f in sign_offs.REVIEW_FLAGS if f in row.flags), "")


def _waiting(portal: Portal, row: Candidate) -> dict[str, Any]:
    waited = portal.clock.now() - row.waiting_since
    target = timedelta(hours=portal.settings.rejection_confirm_target_hours)
    return {"waiting": waiting_label(waited), "overdue": waited > target}


@router.get("/review")
def review_list(request: Request, portal: PortalDep) -> Response:
    limit = portal.settings.portal_list_limit
    with session_scope(portal.engine) as session:
        items = []
        for row in sign_offs.waiting(session, limit):
            assert row.id is not None
            made = sign_offs.history(session, row.id)
            back = _why_back(row)
            untold = sign_offs.untold(session, row.id)
            items.append(
                {
                    "row": row,
                    "back": back,
                    "changes": _changes(row, made) if back else [],
                    "untold": untold.notice if untold is not None else None,
                    **_waiting(portal, row),
                }
            )
        context = {
            "waiting": items,
            "to_review": sign_offs.count_waiting(session),
            "review_flags": sign_offs.REVIEW_FLAGS,
            "target_hours": f"{portal.settings.rejection_confirm_target_hours:g}",
        }
    return render(request, portal, "review.html", context)


def _username(request: Request) -> str:
    recruiter = current_recruiter(request)
    assert recruiter is not None  # the login middleware lets nobody else in
    return recruiter.username


def _require_candidate(portal: Portal, candidate_id: int) -> None:
    with session_scope(portal.engine) as session:
        if portal_store.get_candidate(session, candidate_id) is None:
            raise HTTPException(status_code=404, detail="No such candidate")


def _back(candidate_id: int, result: sign_off.Result) -> Response:
    if result in ("check_first", "it_arrived"):  # that page asks Twilio and says what it found
        return RedirectResponse(f"/candidates/{candidate_id}/send-again", status_code=303)
    query = "" if result == "done" else "?" + urlencode({"problem": result})
    return RedirectResponse(f"/candidates/{candidate_id}{query}", status_code=303)


def _seen(
    seen_message: Annotated[int, Form()], seen_answers: Annotated[str, Form()]
) -> sign_off.Seen:
    """What the page showed. Without it, the click is refused: nobody opened the candidate."""
    return sign_off.Seen(seen_message, seen_answers)


SeenDep = Annotated[sign_off.Seen, Depends(_seen)]


@router.post("/candidates/{candidate_id:int}/confirm")
async def confirm(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen: SeenDep,
    shown_notice: Annotated[str, Form()],
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.confirm(
        portal.engine, candidate_id, recruiter=_username(request), seen=seen,
        shown_notice=shown_notice, senders=portal.senders, settings=portal.settings,
        clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.post("/candidates/{candidate_id:int}/retry-notice")
async def retry_notice(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen: SeenDep,
    shown_try: Annotated[str, Form()],
    shown_notice: Annotated[str, Form()],
    checked: Annotated[str, Form()] = "",
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.retry_notice(
        portal.engine, candidate_id, recruiter=_username(request), seen=seen, shown_try=shown_try,
        shown_notice=shown_notice, checked=checked == "yes", senders=portal.senders,
        settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.get("/candidates/{candidate_id:int}/send-again")
async def send_again(request: Request, portal: PortalDep, candidate_id: int) -> Response:
    """The check before a notice that was cut off goes again. Sends nothing."""
    _require_candidate(portal, candidate_id)
    with session_scope(portal.engine) as session:
        row = store.get_candidate(session, candidate_id)
        untold = sign_off.open_retry(session, row, portal.settings, portal.clock)
        if untold is None or not untold.not_known:
            return RedirectResponse(f"/candidates/{candidate_id}", status_code=303)
        review = review_context(session, portal, row)
        # Real times, since Twilio's log doesn't follow the test clock.
        tried = [
            portal.local_time(datetime.fromisoformat(e.detail["started"]), row.country)
            for e in sign_offs.sends(session, candidate_id, untold.decision_id)
        ]
        sent_at = " and ".join(dict.fromkeys(tried))
    arrival = await sign_off.find_arrival(
        portal.engine, candidate_id, untold.decision_id, portal.senders, portal.settings
    )
    context = {
        "candidate": row,
        "phone": row.phone.removeprefix("whatsapp:"),
        "review": review,
        "arrival": arrival,
        "answer": ARRIVALS.get(arrival, ""),
        "sent_at": sent_at,
    }
    return render(request, portal, "send_again.html", context)


@router.post("/candidates/{candidate_id:int}/arrived")
async def arrived(
    request: Request, portal: PortalDep, candidate_id: int, shown_try: Annotated[str, Form()]
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.mark_arrived(
        portal.engine, candidate_id, recruiter=_username(request), shown_try=shown_try,
        settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.post("/candidates/{candidate_id:int}/contacted")
async def contacted(
    request: Request, portal: PortalDep, candidate_id: int, shown_try: Annotated[str, Form()]
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.mark_contacted(
        portal.engine, candidate_id, recruiter=_username(request), shown_try=shown_try,
        settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.post("/candidates/{candidate_id:int}/overturn")
async def overturn(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen: SeenDep,
    new_status: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
) -> Response:
    _require_candidate(portal, candidate_id)
    if new_status not in sign_off.OVERTURN_TO:
        return _back(candidate_id, "reason_needed")
    result = await sign_off.overturn(
        portal.engine, candidate_id, recruiter=_username(request), seen=seen,
        new_status=Status(new_status), note=note, settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.post("/candidates/{candidate_id:int}/keep")
async def keep(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen: SeenDep,
    note: Annotated[str, Form()] = "",
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.keep(
        portal.engine, candidate_id, recruiter=_username(request), seen=seen, note=note,
        settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)
