"""A recruiter's decisions in the portal: the To review list, and Confirm, Overturn and Keep on a
candidate's page (docs/decisions/human-sign-off-on-outcomes.md).

The buttons are plain form posts that answer with a redirect back to the candidate, so reloading
the page never repeats a decision. HTMX follows the same redirect and swaps the page's content.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.responses import RedirectResponse, Response

from screening import sign_off
from screening.agent.state import CandidateState
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate, SignOff
from screening.store import portal as portal_store
from screening.store import sign_offs
from screening.vocab import Status
from screening.web.auth import current_recruiter
from screening.web.context import Portal, get_portal, render
from screening.web.labels import STATUS_LABELS, answer_changes, waiting_label

router = APIRouter()
PortalDep = Annotated[Portal, Depends(get_portal)]

# Why a click didn't go through, by ``sign_off.Result``. The page never shows anything else, so a
# made-up ``?problem=`` in a link does nothing.
PROBLEMS: dict[str, str] = {
    "already_decided": "Someone else decided this one first. Their decision is below.",
    "not_a_draft": "This candidate isn't waiting for a review.",
    "wrote_since": "They wrote after you opened this page. Read their last message, then decide.",
    "answers_updated": "Their answers were updated after you opened this page. "
    "Check them, then decide.",
    "unread_message": "The agent hasn't been able to read their last message yet and will try "
    "again. Wait a few minutes, then decide.",
    "notice_changed": "The message, or how it goes out, changed after you opened this page. "
    "Check it below, then confirm.",
    "reason_needed": "Fill in the reason, up to "
    f"{SIGN_OFF_NOTE_MAX_LENGTH} characters, and pick a status if you're moving them.",
}


def review_context(session: Session, portal: Portal, row: Candidate) -> dict[str, Any] | None:
    """The sign-off box on a candidate's page: what to decide, and every decision made. None for a
    candidate who never needed one."""
    assert row.id is not None
    made = sign_offs.history(session, row.id)
    review = sign_off.open_review(session, row, portal.settings, portal.clock)
    if review is None and not made:
        return None
    past = [_shown_decision(portal, row, decision) for decision in made]
    # While a review is open every decision is in the past; otherwise the last one is on top.
    context: dict[str, Any] = {"open": None, "decision": None, "earlier": past}
    if review is None:
        return context | {
            "decision": past[-1],
            "earlier": past[:-1],
            "wrote_since": row.last_inbound_at is not None
            and row.last_inbound_at > made[-1].decided_at,
        }
    seen = sign_off.seen_now(session, row)
    notice = review.notice
    return context | {
        "open": review,
        **_waiting(portal, row),
        "changes": _changes(row, made),
        "reasons": [r.value for r in review.reasons],
        "notice": notice,
        "window_closes": portal.local_time(notice.window_closes_at, row.country) if notice else "",
        "recorded_only": portal.senders.text.name == "recorded",
        "seen": seen,
        "moves": {s.value: STATUS_LABELS[s] for s in review.moves},
        "note_max": SIGN_OFF_NOTE_MAX_LENGTH,
    }


def _shown_decision(portal: Portal, row: Candidate, made: SignOff) -> dict[str, Any]:
    by = portal.authenticator.recruiter(made.decided_by)
    return {
        "row": made,
        "by": by.name if by is not None else made.decided_by,
        "at": portal.local_time(made.decided_at, row.country),
    }


def _changes(row: Candidate, made: list[SignOff]) -> list[str]:
    """What they changed since the last decision, as "Licence: none, now B"."""
    if not made:
        return []
    now = sign_off.answers_of(CandidateState.model_validate(row.state))
    return answer_changes(made[-1].answers, now)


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
            changes = _changes(row, made)
            items.append(
                {"row": row, "again": bool(made), "changes": changes, **_waiting(portal, row)}
            )
        context = {
            "waiting": items,
            "to_review": sign_offs.count_waiting(session),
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
