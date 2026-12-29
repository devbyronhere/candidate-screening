"""Upload links and the documents that came through them
(docs/decisions/document-upload-storage.md).

A candidate is only ever found through their token's hash. No function here takes a candidate id
from the upload page, so one candidate's link can't reach another's documents.
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from sqlmodel import Session, col, select

from screening.agent.documents import missing_documents, required_documents
from screening.agent.state import CandidateState
from screening.clock import Clock
from screening.models import Candidate, Document, UploadLink
from screening.settings import Settings
from screening.store import due
from screening.store.candidates import get_candidate, log_event, phone_hash_key
from screening.upload_token import TOKEN_RE, hash_token, make_token, upload_url
from screening.vocab import DocumentKind, Status

_NONCE_BYTES = 32


def link_for(
    session: Session, candidate_id: int, settings: Settings, clock: Clock
) -> UploadLink | None:
    """The candidate's open link, or a new one that isn't stored until ``keep_link``. None when
    the app has no public address to put in it."""
    if settings.public_base_url is None:
        return None
    now = clock.now()
    current = session.exec(
        select(UploadLink)
        .where(
            UploadLink.candidate_id == candidate_id,
            UploadLink.expires_at > now,
            col(UploadLink.completed_at).is_(None),
        )
        .order_by(col(UploadLink.id).desc())
    ).first()
    if current is not None:
        return current
    nonce = secrets.token_hex(_NONCE_BYTES)
    token_hash = hash_token(make_token(nonce, phone_hash_key()))
    return UploadLink(candidate_id=candidate_id, nonce=nonce, token_hash=token_hash,
                      created_at=now, expires_at=now)  # fmt: skip


def last_link_url(session: Session, candidate_id: int, settings: Settings) -> str | None:
    """The address of the newest link they were sent, working or not. For their own web chat, where
    it stays in the messages as it would on WhatsApp."""
    link = session.exec(
        select(UploadLink)
        .where(UploadLink.candidate_id == candidate_id)
        .order_by(col(UploadLink.id).desc())
    ).first()
    return link_url(link, settings) if link and settings.public_base_url else None


def link_url(link: UploadLink, settings: Settings) -> str:
    assert settings.public_base_url is not None, "link_for gives no link without an address"
    return upload_url(settings.public_base_url, make_token(link.nonce, phone_hash_key()))


def keep_link(session: Session, link: UploadLink, settings: Settings, clock: Clock) -> None:
    """Store the link just before it's sent. Its days count from the last time we sent it.

    ``link`` was read before the model wrote the reply, so only the days are changed on the row as
    it is now: the last photo may have closed it meanwhile."""
    current = link if link.id is None else session.get_one(UploadLink, link.id)
    current.expires_at = clock.now() + timedelta(days=settings.upload_link_valid_days)
    session.add(current)


@dataclass(frozen=True)
class OpenUpload:
    """What a working link gives access to."""

    link: UploadLink
    candidate: Candidate
    state: CandidateState
    required: list[DocumentKind]
    uploaded: set[str]
    closed: bool  # everything is in, and the link takes nothing more


def open_upload(
    session: Session, token: str, settings: Settings, clock: Clock
) -> OpenUpload | None:
    """None for anything that shouldn't open: a guess, an expired link, or a candidate who isn't
    at this stage any more. The caller can't tell which, and neither can whoever is trying."""
    if TOKEN_RE.fullmatch(token) is None:
        return None
    link = session.exec(
        select(UploadLink).where(UploadLink.token_hash == hash_token(token))
    ).first()
    if link is None or link.expires_at <= clock.now():
        return None
    candidate = get_candidate(session, link.candidate_id)
    state = CandidateState.model_validate(candidate.state)
    complete = link.completed_at is not None
    if state.status is not Status.QUALIFIED and not (complete and state.status is Status.VERIFIED):
        return None
    return OpenUpload(
        link=link,
        candidate=candidate,
        state=state,
        required=required_documents(state, settings),
        uploaded=uploaded_kinds(session, link.candidate_id, state.country),
        closed=complete and settings.upload_link_single_use,
    )


def add_document(
    session: Session,
    upload: OpenUpload,
    kind: DocumentKind,
    stored_name: str,
    settings: Settings,
    clock: Clock,
) -> str | None:
    """Record a saved photo. When it was the last one, close the link and queue the message that
    carries the chat on. Returns the stored name of the photo it replaced, to delete."""
    candidate_id = upload.link.candidate_id
    row = session.exec(
        select(Document).where(Document.candidate_id == candidate_id, Document.kind == kind)
    ).first()
    replaced = row.stored_name if row is not None else None
    if row is None:
        row = Document(candidate_id=candidate_id, kind=kind, stored_name=stored_name,
                       country=upload.state.country, uploaded_at=clock.now())  # fmt: skip
    row.stored_name = stored_name
    row.country = upload.state.country
    row.uploaded_at = clock.now()
    session.add(row)
    log_event(session, clock, "candidate", "document_uploaded", candidate_id, {"kind": kind})
    close_if_complete(session, candidate_id, upload.state, settings, clock)
    return replaced


def close_if_complete(
    session: Session, candidate_id: int, state: CandidateState, settings: Settings, clock: Clock
) -> None:
    """When every required photo is in, close the link and queue the message that carries the chat
    on. Checked after each photo, and after each turn, since a changed answer can shorten the list.
    A turn that carried on by itself has them verified already, so nothing is queued."""
    if state.status not in (Status.QUALIFIED, Status.VERIFIED):
        return
    if missing_documents(state, uploaded_kinds(session, candidate_id, state.country), settings):
        return
    links = session.exec(
        select(UploadLink).where(
            UploadLink.candidate_id == candidate_id, col(UploadLink.completed_at).is_(None)
        )
    ).all()
    for link in links:
        link.completed_at = clock.now()
        session.add(link)
    if links:
        log_event(session, clock, "candidate", "uploads_completed", candidate_id)
    if state.status is Status.QUALIFIED and not due.pending_uploads_done(session, candidate_id):
        due.add_uploads_done(session, candidate_id, clock.now())


def uploaded_kinds(session: Session, candidate_id: int, country: str) -> set[str]:
    """What we hold for ``country``. A Spanish licence says nothing about a Mexican one."""
    return {d.kind for d in documents(session, candidate_id) if d.country == country}


def documents(session: Session, candidate_id: int) -> Sequence[Document]:
    return session.exec(
        select(Document).where(Document.candidate_id == candidate_id).order_by(col(Document.id))
    ).all()


def get_document(session: Session, candidate_id: int, document_id: int) -> Document | None:
    """Only if it belongs to that candidate, so the address can't mix two people up."""
    return session.exec(
        select(Document).where(Document.id == document_id, Document.candidate_id == candidate_id)
    ).first()
