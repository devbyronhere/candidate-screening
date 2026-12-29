"""The recruiter pages: login, the candidate list and one candidate's card (gate item 7)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, get_args
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from screening import storage
from screening.db import Session, session_scope
from screening.models import Booking, Candidate
from screening.store import bookings, sign_offs, uploads
from screening.store import candidates as store
from screening.store import portal as portal_store
from screening.vocab import Country, Status
from screening.web.auth import LOGIN_PATH, current_recruiter, log_in, log_out
from screening.web.chat import chat_url
from screening.web.context import Portal, get_portal, render
from screening.web.labels import DOCUMENT_LABELS, detail_rows, opted_out_label
from screening.web.review import PROBLEMS, review_context

log = logging.getLogger(__name__)
router = APIRouter()
PortalDep = Annotated[Portal, Depends(get_portal)]

_STATUSES = frozenset(s.value for s in Status)
_COUNTRIES = frozenset(get_args(Country))


@dataclass(frozen=True)
class Filters:
    """The list filters from the query string. Unknown values are dropped, not errors, so an
    old bookmark still opens."""

    statuses: tuple[str, ...]
    country: str | None
    q: str

    @classmethod
    def parse(cls, status: list[str], country: str, q: str) -> Filters:
        return cls(
            statuses=tuple(s for s in dict.fromkeys(status) if s in _STATUSES),
            country=country if country in _COUNTRIES else None,
            q=q.strip(),
        )

    def query_string(self) -> str:
        pairs = [("status", s) for s in self.statuses]
        if self.country:
            pairs.append(("country", self.country))
        if self.q:
            pairs.append(("q", self.q))
        return urlencode(pairs)

    @property
    def active(self) -> bool:
        return bool(self.statuses or self.country or self.q)


def _filters(
    status: Annotated[list[str], Query()] = [],  # noqa: B006  (FastAPI copies the default)
    country: str = "",
    q: str = "",
) -> Filters:
    return Filters.parse(status, country, q)


FiltersDep = Annotated[Filters, Depends(_filters)]


@router.get("/healthz", include_in_schema=False)
def healthz() -> PlainTextResponse:
    return PlainTextResponse("ok")


@router.get(LOGIN_PATH)
def login_page(request: Request, portal: PortalDep) -> Response:
    if current_recruiter(request) is not None:
        return RedirectResponse("/", status_code=303)
    return render(request, portal, "login.html", {"error": None, "username": ""})


async def _login_slot(portal: PortalDep) -> AsyncIterator[None]:
    """Hold one of the few password-check places. The wait is here, on the event loop, so waiting
    logins take no thread from the rest of the portal."""
    async with portal.password_checks:
        yield


@router.post(LOGIN_PATH, dependencies=[Depends(_login_slot, scope="function")])
def login(
    request: Request,
    portal: PortalDep,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    if not portal.throttle.try_attempt(username):
        # Refused before the password is checked, so guessing stops working entirely.
        with session_scope(portal.engine) as session:
            portal_store.log_portal_event(session, portal.clock, "anonymous", "login_locked")
        log.info("portal login locked")
        minutes = f"{portal.settings.login_lockout_minutes:g}"
        context = {
            "error": f"Too many wrong passwords. Try again in {minutes} minutes.",
            "username": username,
        }
        return render(request, portal, "login.html", context, status_code=429)
    recruiter = portal.authenticator.check(username, password)
    if recruiter is None:
        known = portal.authenticator.recruiter(username) is not None
        with session_scope(portal.engine) as session:
            portal_store.log_portal_event(session, portal.clock, "anonymous", "login_failed",
                                          {"known_username": known})  # fmt: skip
        log.info("portal login failed")
        context = {"error": "Wrong username or password.", "username": username}
        return render(request, portal, "login.html", context, status_code=401)
    portal.throttle.succeeded(username)
    with session_scope(portal.engine) as session:
        portal_store.log_portal_event(session, portal.clock, recruiter.username, "login")
    log_in(request, portal.sessions, recruiter)
    log.info("portal login", extra={"recruiter": recruiter.username})
    return RedirectResponse("/", status_code=303)


@router.post("/logout")
def logout(request: Request, portal: PortalDep) -> Response:
    recruiter = current_recruiter(request)
    if recruiter is not None:
        with session_scope(portal.engine) as session:
            portal_store.log_portal_event(session, portal.clock, recruiter.username, "logout")
    log_out(request, portal.sessions)
    return RedirectResponse(LOGIN_PATH, status_code=303)


@router.post("/logout-everywhere")
def logout_everywhere(request: Request, portal: PortalDep) -> Response:
    """End every session of this recruiter, on any device, this one included."""
    recruiter = current_recruiter(request)
    if recruiter is not None:
        ended = portal.sessions.revoke_all(recruiter.username)
        with session_scope(portal.engine) as session:
            portal_store.log_portal_event(session, portal.clock, recruiter.username,
                                          "logout_everywhere", {"sessions": ended})  # fmt: skip
        log.info("portal logout everywhere", extra={"recruiter": recruiter.username})
    request.session.clear()
    return RedirectResponse(LOGIN_PATH, status_code=303)


def _call_time(portal: Portal, booking: Booking | None) -> str:
    """In the country it was booked for, which may not be where they live now."""
    return portal.local_time(booking.starts_at, booking.country) if booking else ""


def _asked_to_stop(portal: Portal, session: Session, rows: Sequence[Candidate]) -> dict[int, str]:
    """The label for everyone who opted out, with the date in their country."""
    when = portal_store.opted_out(session, rows)
    return {
        row.id: opted_out_label(when[row.id], row.country, portal.settings)
        for row in rows
        if row.id in when
    }


def _table_context(portal: Portal, filters: Filters) -> dict[str, Any]:
    limit = portal.settings.portal_list_limit
    with session_scope(portal.engine) as session:
        rows = store.list_candidates(
            session,
            statuses=filters.statuses,
            country=filters.country,
            search=filters.q or None,
            limit=limit,
        )
        waiting = sign_offs.waiting_among(session, [row.id for row in rows])
        calls = bookings.bookings_for(session, [row.id for row in rows if row.id is not None])
        stopped = _asked_to_stop(portal, session, rows)
        candidates = [
            {
                "row": row,
                "call": _call_time(portal, calls.get(row.id or 0)),
                "last_activity": portal.local_time(row.updated_at, row.country),
                "to_review": row.id in waiting,
                "asked_to_stop": stopped.get(row.id or 0),
            }
            for row in rows
        ]
        to_review = sign_offs.count_waiting(session)
    return {
        "candidates": candidates,
        "filters": filters,
        "at_limit": len(rows) >= limit,
        "to_review": to_review,
    }


@router.get("/")
def candidate_list(request: Request, portal: PortalDep, filters: FiltersDep) -> Response:
    return render(request, portal, "list.html", _table_context(portal, filters))


@router.get("/candidates/table")
def candidate_table(request: Request, portal: PortalDep, filters: FiltersDep) -> Response:
    """Just the table, for HTMX to swap in when a filter changes. The browser's address bar
    shows the list page with the same filters, so the view can be bookmarked or shared."""
    query = filters.query_string()
    push_url = f"/?{query}" if query else "/"
    return render(
        request,
        portal,
        "_table.html",
        _table_context(portal, filters),
        headers={"HX-Push-Url": push_url},
    )


@router.get("/candidates/{candidate_id:int}")
def candidate_detail(
    request: Request, portal: PortalDep, candidate_id: int, problem: str = ""
) -> Response:
    """One candidate's card. ``problem`` says why a sign-off click didn't go through."""
    settings = portal.settings
    with session_scope(portal.engine) as session:
        row = portal_store.get_candidate(session, candidate_id)
        if row is None:
            raise HTTPException(status_code=404, detail="No such candidate")
        summary = store.get_summary(session, candidate_id)
        names = {s.id: s.name for s in settings.stores}
        stores = [
            {
                "name": names.get(link.store_id, link.store_id),
                "km": link.distance_km,
                "chosen": link.chosen,
                "commute": link.commute,
            }
            for link in portal_store.candidate_stores(session, candidate_id)
        ]
        messages = [
            {
                "message": m,
                "body": store.shown(m),
                "time": portal.local_time(m.created_at, row.country),
            }
            for m in store.transcript(session, candidate_id)
        ]
        review = review_context(session, portal, row)
        waiting = [c for c in sign_offs.waiting(session, limit=2) if c.id != candidate_id]
        photos = [
            {
                "label": DOCUMENT_LABELS.get(d.kind, d.kind),
                "url": f"/candidates/{candidate_id}/documents/{d.id}",
                "time": portal.local_time(d.uploaded_at, row.country),
            }
            for d in uploads.documents(session, candidate_id)
        ]
        booked = bookings.booking_for(session, candidate_id)
        stopped = _asked_to_stop(portal, session, [row])
    fields = (summary.data.get("fields", {}) if summary else {}) or {}
    context = {
        "candidate": row,
        "phone": row.phone.removeprefix("whatsapp:"),
        "web_chat_url": chat_url(row),
        "summary": summary,
        "details": detail_rows(fields, names),
        "questions": (summary.data.get("questions_for_recruiter", []) if summary else []),
        "stores": stores,
        "messages": messages,
        "photos": photos,
        "call": _call_time(portal, booked),
        "last_activity": portal.local_time(row.updated_at, row.country),
        "asked_to_stop": stopped.get(candidate_id),
        "review": review,
        "problem": PROBLEMS.get(problem),
        "next_draft": waiting[0] if waiting else None,
    }
    return render(request, portal, "detail.html", context)


# Not kept by the browser or anything in between, and no other site can show it.
_PHOTO_HEADERS = {
    "Cache-Control": "no-store, private",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Disposition": "inline",
}


@router.get("/candidates/{candidate_id:int}/documents/{document_id:int}")
def candidate_document(
    request: Request, portal: PortalDep, candidate_id: int, document_id: int
) -> Response:
    """One uploaded photo, for a logged-in recruiter. Every look is logged: who, whose and when."""
    recruiter = current_recruiter(request)
    if recruiter is None:  # the login layer already stops this; ID photos get a second lock
        raise HTTPException(status_code=401, detail="Login needed")
    with session_scope(portal.engine) as session:
        document = uploads.get_document(session, candidate_id, document_id)
        jpeg = storage.read_photo(portal.settings, document.stored_name) if document else None
        if document is None or jpeg is None:
            raise HTTPException(status_code=404, detail="No such document")
        store.log_event(session, portal.clock, recruiter.username, "document_viewed", candidate_id,
                        {"kind": document.kind})  # fmt: skip
    return Response(jpeg, media_type="image/jpeg", headers=_PHOTO_HEADERS)
