"""The admin Test clock panel's buttons (docs/decisions/portal-ui-htmx.md, test clock design).

Admin only. Each button is a form post, so it carries the CSRF token like any other form, and
each move is written to the event table. With HTMX the reply is the refreshed banner and panel;
without it, the browser goes back to the list.
"""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import RedirectResponse, Response

from screening.db import session_scope
from screening.store.portal import log_portal_event
from screening.web.auth import current_recruiter
from screening.web.clock_panel import ClockPanel
from screening.web.context import Portal, get_portal, render

router = APIRouter(prefix="/admin/clock")


def _admin_panel(request: Request, portal: Annotated[Portal, Depends(get_portal)]) -> Portal:
    recruiter = current_recruiter(request)
    if recruiter is None or not recruiter.admin:
        raise HTTPException(status_code=403, detail="Admins only")
    if not portal.settings.test_clock_enabled or portal.clock_panel is None:
        raise HTTPException(status_code=404, detail="The test clock is off")
    return portal


AdminPortal = Annotated[Portal, Depends(_admin_panel)]


async def _run(
    request: Request,
    portal: Portal,
    kind: str,
    action: Callable[[ClockPanel], Awaitable[str]],
    detail: dict[str, Any] | None = None,
) -> Response:
    assert portal.clock_panel is not None  # checked by _admin_panel
    message = await action(portal.clock_panel)
    # The audit row and the page render touch the database, so they run off the event loop.
    return await run_in_threadpool(_audit_and_reply, request, portal, kind, detail, message)


def _audit_and_reply(
    request: Request, portal: Portal, kind: str, detail: dict[str, Any] | None, message: str
) -> Response:
    recruiter = current_recruiter(request)
    assert recruiter is not None  # checked by _admin_panel
    with session_scope(portal.engine) as session:
        log_portal_event(session, portal.clock, recruiter.username, kind, detail)
    return _reply(request, portal, message)


def _reply(request: Request, portal: Portal, message: str) -> Response:
    if request.headers.get("hx-request") == "true":
        return render(request, portal, "_clock.html", clock_message=message)
    return RedirectResponse("/", status_code=303)


@router.post("/next")
async def next_event(request: Request, portal: AdminPortal) -> Response:
    return await _run(request, portal, "test_clock_next", lambda p: p.next_event())


@router.post("/jump")
async def jump(request: Request, portal: AdminPortal, hours: Annotated[str, Form()]) -> Response:
    limit = portal.settings.test_clock_max_jump_hours
    try:
        amount = float(hours)
    except ValueError:
        amount = math.nan
    if not 0 < amount <= limit:  # also refuses NaN
        message = f"Enter a number of hours above 0 and up to {limit:g}."
        return await run_in_threadpool(_reply, request, portal, message)
    return await _run(
        request, portal, "test_clock_jump", lambda p: p.jump(amount), {"hours": amount}
    )


@router.post("/reset")
async def reset(request: Request, portal: AdminPortal) -> Response:
    return await _run(request, portal, "test_clock_reset", lambda p: p.reset())
