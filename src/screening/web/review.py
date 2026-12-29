"""Signing off not eligible drafts in the portal: the To review list, and Confirm and Overturn on a
candidate's page (docs/decisions/human-sign-off-on-outcomes.md).

Both buttons are plain form posts that answer with a redirect back to the candidate, so reloading
the page never repeats a decision. HTMX follows the same redirect and swaps the page's content.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.responses import RedirectResponse, Response

from screening import sign_off
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate
from screening.store import portal as portal_store
from screening.store import sign_offs
from screening.vocab import Status
from screening.web.auth import current_recruiter
from screening.web.context import Portal, get_portal, render
from screening.web.labels import STATUS_LABELS, waiting_label

router = APIRouter()
PortalDep = Annotated[Portal, Depends(get_portal)]

# Why a click didn't go through, by ``sign_off.Result``. The page never shows anything else, so a
# made-up ``?problem=`` in a link does nothing.
PROBLEMS: dict[str, str] = {
    "already_decided": "Someone else decided this one first. Their decision is below.",
    "not_a_draft": "This candidate isn't waiting for a review.",
    "wrote_since": "They wrote after you opened this page. Read their last message, then decide.",
    "unread_message": "The agent hasn't been able to read their last message yet and will try "
    "again. Wait a few minutes, then decide.",
    "notice_changed": "How the message goes out changed after you opened this page. "
    "Check it below, then confirm.",
    "reason_needed": f"Pick a status and give a reason, up to {SIGN_OFF_NOTE_MAX_LENGTH} "
    "characters.",
}


def review_context(session: Session, portal: Portal, row: Candidate) -> dict[str, Any] | None:
    """The sign-off box on a candidate's page: the draft to decide on, or the decision made. None
    for a candidate who never was a draft."""
    assert row.id is not None
    made = sign_offs.get(session, row.id)
    now = portal.clock.now()
    if made is not None:
        by = portal.authenticator.recruiter(made.decided_by)
        return {
            "decision": made,
            "by": by.name if by is not None else made.decided_by,
            "at": portal.local_time(made.decided_at, row.country),
            "wrote_since": row.last_inbound_at is not None
            and row.last_inbound_at > made.decided_at,
        }
    if row.status != Status.NOT_ELIGIBLE:
        return None
    notice = sign_off.plan_notice(row, portal.settings, now)
    return {
        "decision": None,
        **_waiting(portal, row),
        "reasons": row.state["reasons"] or [row.reason],
        "notice": notice,
        "window_closes": portal.local_time(notice.window_closes_at, row.country),
        "recorded_only": portal.senders.text.name == "recorded",
        "seen_message": sign_offs.last_inbound_id(session, row.id),
        "overturn_to": {s.value: STATUS_LABELS[s] for s in sign_off.OVERTURN_TO},
        "note_max": SIGN_OFF_NOTE_MAX_LENGTH,
    }


def _waiting(portal: Portal, row: Candidate) -> dict[str, Any]:
    waited = portal.clock.now() - row.status_changed_at
    target = timedelta(hours=portal.settings.rejection_confirm_target_hours)
    return {"waiting": waiting_label(waited), "overdue": waited > target}


@router.get("/review")
def review_list(request: Request, portal: PortalDep) -> Response:
    limit = portal.settings.portal_list_limit
    with session_scope(portal.engine) as session:
        rows = sign_offs.drafts(session, limit)
        context = {
            "drafts": [{"row": row, **_waiting(portal, row)} for row in rows],
            "to_review": sign_offs.count_drafts(session),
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


@router.post("/candidates/{candidate_id:int}/confirm")
async def confirm(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen_message: Annotated[int, Form()],
    route: Annotated[str, Form()],
) -> Response:
    _require_candidate(portal, candidate_id)
    result = await sign_off.confirm(
        portal.engine, candidate_id, recruiter=_username(request), seen_message=seen_message,
        shown_route=route, senders=portal.senders, settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)


@router.post("/candidates/{candidate_id:int}/overturn")
async def overturn(
    request: Request,
    portal: PortalDep,
    candidate_id: int,
    seen_message: Annotated[int, Form()],
    new_status: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
) -> Response:
    _require_candidate(portal, candidate_id)
    if new_status not in sign_off.OVERTURN_TO:
        return _back(candidate_id, "reason_needed")
    result = await sign_off.overturn(
        portal.engine, candidate_id, recruiter=_username(request), seen_message=seen_message,
        new_status=Status(new_status), note=note, settings=portal.settings, clock=portal.clock,
    )  # fmt: skip
    return _back(candidate_id, result)
