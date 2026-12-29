"""The upload page: one link, one page, a slot per document, no login
(docs/decisions/documents-via-upload-page.md).

    GET  /u/<token>         the page, or "this link no longer works"
    POST /u/<token>/<kind>  one photo ─► checked and drawn again ─► saved ─► back to the page

The token is the only thing that says who this is. The page never shows a photo, a name or
anything else about the candidate, so a link that ends up with someone else gives nothing away.
The recruiters' view of the photos is in ``pages.py``, behind the login.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, cast

from fastapi import APIRouter, BackgroundTasks, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import RedirectResponse, Response

from screening import storage
from screening.after_upload import carry_on_soon
from screening.agent.wording import Wording
from screening.db import session_scope
from screening.photos import PhotoProblem, PhotoRefused, clean_photo, max_upload_bytes
from screening.sending import Senders
from screening.settings import CONFIG_DIR
from screening.store import uploads as store
from screening.upload_token import UPLOAD_PATH
from screening.vocab import Country, DocumentKind, Language
from screening.web.context import Portal, get_portal
from screening.web.csrf import csrf_token

router = APIRouter()

WORDING_PATH = CONFIG_DIR / "messages" / "upload_page.yaml"
# The address is a secret: no copy in a cache, none in a Referer header, none in a search engine.
PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


@dataclass(frozen=True)
class UploadDesk:
    """What the page needs beyond the portal: a place to open photos in, and a way to write to
    the candidate. With no senders, the scheduler sends the message at its next tick."""

    photo_slots: asyncio.Semaphore
    senders: Senders | None = None


def body_limit(portal: Portal, path: str) -> int | None:
    """How big a request to ``path`` may be, if more than usual: a photo, sent to a link that
    works. Without the link check, anyone could have the app read 10 MB at a time."""
    if not path.startswith(UPLOAD_PATH):
        return None
    token = path.removeprefix(UPLOAD_PATH).partition("/")[0]
    with session_scope(portal.engine) as session:
        upload = store.open_upload(session, token, portal.settings, portal.clock)
    if upload is None or upload.closed:
        return None
    # The form around the photo is small: the same room every other request gets.
    return max_upload_bytes(portal.settings) + portal.settings.max_request_body_bytes


@router.get(UPLOAD_PATH + "{token}", include_in_schema=False)
def upload_page(request: Request, token: str) -> Response:
    portal = get_portal(request)
    with session_scope(portal.engine) as session:
        upload = store.open_upload(session, token, portal.settings, portal.clock)
    return _page(request, portal, token, upload)


@router.post(UPLOAD_PATH + "{token}/{kind}", include_in_schema=False)
async def upload_photo(
    request: Request, token: str, kind: str, background: BackgroundTasks
) -> Response:
    portal = get_portal(request)
    desk: UploadDesk = request.app.state.uploads
    settings, clock = portal.settings, portal.clock
    with session_scope(portal.engine) as session:
        upload = store.open_upload(session, token, settings, clock)
    if upload is None or upload.closed or kind not in upload.required:
        return _page(request, portal, token, upload)
    wanted = cast("DocumentKind", kind)  # it's in the list above

    data = await _photo_bytes(request, max_upload_bytes(settings))
    try:
        async with desk.photo_slots:
            jpeg = await run_in_threadpool(clean_photo, data, settings)
    except PhotoRefused as refused:
        return _page(request, portal, token, upload, problem=(kind, refused.problem))

    name = await run_in_threadpool(storage.save_photo, settings, jpeg)
    replaced: str | None = None
    try:
        # No await in here, so two photos arriving together are recorded one after the other.
        with session_scope(portal.engine) as session:
            # Looked up again: the link may have closed while this photo was being opened.
            upload = store.open_upload(session, token, settings, clock)
            unused = name if upload is None or upload.closed else None
            if upload is not None and unused is None:
                replaced = store.add_document(session, upload, wanted, name, settings, clock)
    except Exception:
        storage.delete_photo(settings, name)
        raise
    for old in (unused, replaced):
        if old is not None:
            storage.delete_photo(settings, old)
    if desk.senders is not None and upload is not None and upload.link.completed_at is not None:
        # After the answer, so the page doesn't wait for WhatsApp.
        background.add_task(
            carry_on_soon, portal.engine, upload.link.candidate_id, settings, clock, desk.senders
        )
    # A redirect, so reloading the page doesn't send the photo again.
    return RedirectResponse(UPLOAD_PATH + token, status_code=303, headers=PRIVATE_HEADERS,
                            background=background)  # fmt: skip


async def _photo_bytes(request: Request, limit: int) -> bytes:
    """The photo from whichever button they used. The other one sends an empty file."""
    form = await request.form()
    for file in form.getlist("photo"):
        if isinstance(file, UploadFile) and file.size:
            return await file.read(limit + 1)  # one over is enough to see it's too big
    return b""


def _page(
    request: Request,
    portal: Portal,
    token: str,
    upload: store.OpenUpload | None,
    problem: tuple[str, PhotoProblem] | None = None,
) -> Response:
    settings = portal.settings
    whatsapp = settings.twilio_whatsapp_from.removeprefix("whatsapp:+")
    context: dict[str, Any] = {"whatsapp_url": f"https://wa.me/{whatsapp}"}
    if upload is None:
        # We don't know who this is, so it's in both languages.
        context |= {"languages": [("es", _texts("es", "ES")), ("en", _texts("en", "ES"))]}
        return _render(request, portal, "upload_not_valid.html", context, status_code=404)
    language, country = upload.state.language, upload.state.country
    w = _wording()
    max_mb = f"{settings.upload_max_mb:g}"
    slots = [
        {
            "kind": kind,
            "label": w.label("documents", kind, language, country),
            "hint": w.label("hints", kind, language, country),
            "received": kind in upload.uploaded,
            "problem": w.text(f"problem.{problem[1]}", language, country, max_mb=max_mb)
            if problem and problem[0] == kind
            else None,
        }
        for kind in upload.required
    ]
    done = sum(1 for slot in slots if slot["received"])
    context |= {
        "language": language,
        "t": _texts(language, country),
        "slots": slots,
        "progress": w.text("progress", language, country, done=done, total=len(slots)),
        "action": UPLOAD_PATH + token,
        "accept": ",".join(f"image/{t.lower()}" for t in settings.upload_allowed_types),
        "max_bytes": max_upload_bytes(settings),
        "too_big": w.text("problem.too_big", language, country, max_mb=max_mb),
        "csrf_token": csrf_token(request),
    }
    template = "upload_done.html" if upload.closed else "upload.html"
    return _render(request, portal, template, context, status_code=422 if problem else 200)


def _render(
    request: Request, portal: Portal, template: str, context: dict[str, Any], status_code: int
) -> Response:
    return portal.templates.TemplateResponse(
        request, template, context, status_code=status_code, headers=PRIVATE_HEADERS
    )


def _wording() -> Wording:
    return Wording.default(WORDING_PATH)


_PAGE_TEXTS = ("title", "intro", "tips", "privacy", "take_photo", "choose_photo", "send", "sending",
               "received", "replace_photo", "done.title", "done.text", "done.back",
               "not_valid.title", "not_valid.text")  # fmt: skip


def _texts(language: Language, country: Country) -> dict[str, str]:
    w = _wording()
    return {key.replace(".", "_"): w.text(key, language, country) for key in _PAGE_TEXTS}
