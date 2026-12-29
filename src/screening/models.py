"""Database tables (docs/decisions/database-sqlite-sqlmodel.md).

Portability rules from that decision, so the move to Postgres is a connection string plus a
migration: every column has a declared type and length, times are timezone-aware UTC, JSON
uses SQLAlchemy's JSON type, every table has a real primary key, and Alembic owns the schema.

The candidate's full ``CandidateState`` is stored as JSON and is the agent's source of truth.
The columns beside it are copies kept for the portal's lists and filters, written on every save.
Only ``screening.store`` queries these tables; other code gets rows from it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel

from screening.vocab import WHATSAPP


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC in and out. SQLite drops the zone, so it is put back on load."""

    impl = sa.DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; use screening.clock for the time")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _time(*, nullable: bool = False, index: bool = False) -> Any:
    return Field(sa_column=sa.Column(UTCDateTime(), nullable=nullable, index=index))


def _json(*, nullable: bool = False) -> Any:
    return Field(sa_column=sa.Column(sa.JSON(), nullable=nullable))


# Longer than the name itself, since folding can add letters ("ß" becomes "ss").
NAME_SEARCH_MAX_LENGTH = 240


class Candidate(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    # The address we reply to: a WhatsApp number, or a random key for the demo web chat.
    phone: str = Field(max_length=32, unique=True)
    phone_hash: str = Field(max_length=64, index=True)  # what logs and traces carry
    # "whatsapp" or "web". ``Senders.pick`` chooses the sender from it.
    channel: str = Field(
        default=WHATSAPP, max_length=16, sa_column_kwargs={"server_default": WHATSAPP}
    )
    is_sample: bool = Field(default=False)  # made up by screening-seed, so never messaged
    country: str = Field(max_length=2, index=True)
    language: str = Field(max_length=2)
    status: str = Field(max_length=16, index=True)
    reason: str | None = Field(default=None, max_length=32)
    ready_by: date | None = Field(default=None)
    keep_me: str | None = Field(default=None, max_length=3)
    full_name: str | None = Field(default=None, max_length=120)
    # The name in lower case without accents, for the portal's search: SQLite and Postgres both
    # treat "Álvaro" and "alvaro" as different words. Written on every save.
    full_name_search: str | None = Field(default=None, max_length=NAME_SEARCH_MAX_LENGTH)
    postcode: str | None = Field(default=None, max_length=10)
    vehicle_type: str | None = Field(default=None, max_length=16)
    last_step: str | None = Field(default=None, max_length=48)
    flags: list[str] = _json()
    state: dict[str, Any] = _json()
    last_inbound_at: datetime | None = _time(nullable=True)
    # When the status last changed, or a changed answer sent them back to a recruiter: how long a
    # review has been waiting counts from here.
    waiting_since: datetime = _time()
    created_at: datetime = _time()
    updated_at: datetime = _time(index=True)


SIGN_OFF_NOTE_MAX_LENGTH = 300


class SignOff(SQLModel, table=True):
    """One decision a recruiter made about a candidate
    (docs/decisions/human-sign-off-on-outcomes.md). Round 1 is the not eligible draft; each later
    round is a changed answer that sent them back. One row per round is what stops two recruiters,
    or a double click, from deciding twice."""

    __tablename__ = "sign_off"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr
    __table_args__ = (sa.UniqueConstraint("candidate_id", "round"),)

    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidate.id")
    round: int
    decision: str = Field(max_length=16)  # "confirmed" (not eligible), "overturned" or "kept"
    decided_by: str = Field(max_length=64)  # a recruiter username, which allows 64
    decided_at: datetime = _time()
    old_status: str = Field(max_length=16)
    new_status: str = Field(max_length=16)
    reason: str | None = Field(default=None, max_length=32)  # why they were, or are, not eligible
    answers: dict[str, Any] = _json()  # what the outcome rested on, to show what changes later
    note: str | None = Field(default=None, max_length=SIGN_OFF_NOTE_MAX_LENGTH)
    # What happened to the candidate's notice: "none" (not confirmed), "off", "opted_out", or how
    # the send went. "sending" is saved before the send, and stays if it was cut off, so we don't
    # know whether it arrived. That one and a "failed" one can be sent again, or become "contacted"
    # when a recruiter told them. Who did what, and when, is in the event log.
    notice: str = Field(max_length=16)


BUTTON_ID_MAX_LENGTH = 48  # a tapped button's id, as Twilio's ButtonPayload sends it back


class Message(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidate.id", index=True)
    direction: str = Field(max_length=8)  # "in" or "out"
    body: str = Field(sa_column=sa.Column(sa.Text(), nullable=False))
    button_id: str | None = Field(default=None, max_length=BUTTON_ID_MAX_LENGTH)
    # The quick replies that went with a message of ours, as {"id", "label"}, so the web chat page
    # can show them.
    buttons: list[dict[str, str]] | None = _json(nullable=True)
    # What came with it: "pin", "voice", "document" or "other". Kept when the pin itself is gone.
    attachment: str | None = Field(default=None, max_length=16)
    # A shared location pin, so a turn can run again from the stored message alone. Cleared once
    # the turn has turned it into a postcode: we don't keep where people are.
    latitude: float | None = Field(default=None)
    longitude: float | None = Field(default=None)
    # How many photos or voice notes came with it. Never their links or contents: anything sent
    # in chat could be an ID photo (docs/decisions/whatsapp-boundary.md).
    media_count: int = Field(default=0)
    # When Twilio's copy of them was deleted. Empty means it's still there, and the catch-up loop
    # tries again.
    media_deleted_at: datetime | None = _time(nullable=True)
    # Only for a message the catch-up job found late: when it was sent. Its id is newer than it
    # should be, so this is what says which question it could be answering.
    sent_at: datetime | None = _time(nullable=True)
    # Unique, so a retried Twilio webhook is stored once
    # (docs/decisions/twilio-webhook-ack-then-reply.md).
    twilio_sid: str | None = Field(default=None, max_length=64, unique=True)
    status: str = Field(max_length=16)
    sent_via: str | None = Field(default=None, max_length=24)
    # For template messages: which template and what it would cost, shown in the transcript
    # beside a simulated send (docs/decisions/sender-interface-and-simulated-templates.md).
    template: str | None = Field(default=None, max_length=48)
    cost_usd: float | None = Field(default=None)
    created_at: datetime = _time(index=True)


class CandidateStore(SQLModel, table=True):
    __tablename__ = "candidate_store"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    candidate_id: int = Field(foreign_key="candidate.id", primary_key=True)
    store_id: str = Field(max_length=32, primary_key=True)
    distance_km: float
    chosen: bool = Field(default=False)
    commute: bool = Field(default=False)


class TurnTrace(SQLModel, table=True):
    """One row per turn, reason codes and timings only
    (docs/decisions/turn-traces-and-event-log.md)."""

    __tablename__ = "turn_trace"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidate.id", index=True)
    message_id: int | None = Field(default=None, foreign_key="message.id")
    step_before: str | None = Field(default=None, max_length=48)
    step_after: str | None = Field(default=None, max_length=48)
    prompt_version: str = Field(max_length=32)
    stalled: bool = Field(default=False)
    used_fallback: bool = Field(default=False)
    alert: bool = Field(default=False)
    problems: list[str] = _json()
    shadow: list[str] = _json()
    attempts: list[dict[str, Any]] = _json()
    steps: list[dict[str, Any]] = _json()
    learned: list[str] = _json()
    allowed_facts: dict[str, Any] | None = _json(nullable=True)
    created_at: datetime = _time(index=True)


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    actor: str = Field(max_length=64)  # a recruiter username, which allows 64
    kind: str = Field(max_length=32, index=True)
    candidate_id: int | None = Field(default=None, foreign_key="candidate.id", index=True)
    detail: dict[str, Any] = _json()
    created_at: datetime = _time(index=True)


class PortalSession(SQLModel, table=True):
    """One recruiter login, so a session can be ended on the server
    (docs/decisions/portal-login-password-session.md). The cookie holds the random session id;
    only its sha256 is stored, so a copy of the database gives no live sessions."""

    __tablename__ = "portal_session"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    id_hash: str = Field(max_length=64, primary_key=True)
    username: str = Field(max_length=64, index=True)  # a recruiter username, which allows 64
    created_at: datetime = _time()
    revoked_at: datetime | None = _time(nullable=True)


class Summary(SQLModel, table=True):
    candidate_id: int = Field(foreign_key="candidate.id", primary_key=True)
    text: str = Field(sa_column=sa.Column(sa.Text(), nullable=False))
    data: dict[str, Any] = _json()
    generated_at: datetime = _time()


class DueItem(SQLModel, table=True):
    """Nudges and reminders, picked up by the scheduler tick
    (docs/decisions/scheduler-in-app-due-items.md)."""

    __tablename__ = "due_item"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    id: int | None = Field(default=None, primary_key=True)
    kind: str = Field(max_length=32)
    candidate_id: int | None = Field(default=None, foreign_key="candidate.id", index=True)
    due_at: datetime = _time(index=True)
    payload: dict[str, Any] = _json()
    done_at: datetime | None = _time(nullable=True)


class UploadLink(SQLModel, table=True):
    """A candidate's link to the upload page (docs/decisions/document-upload-storage.md).

    The token in the link is made from ``nonce`` and a key that isn't in the database, so it can
    be sent again in a reminder, but a copy of the database opens nothing."""

    __tablename__ = "upload_link"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidate.id", index=True)
    nonce: str = Field(max_length=64)
    token_hash: str = Field(max_length=64, unique=True)
    created_at: datetime = _time()
    expires_at: datetime = _time()
    completed_at: datetime | None = _time(nullable=True)  # every required photo is in


class Document(SQLModel, table=True):
    """One uploaded photo. The file itself is in ``screening.storage``, under a random name."""

    __table_args__ = (sa.UniqueConstraint("candidate_id", "kind"),)

    id: int | None = Field(default=None, primary_key=True)
    candidate_id: int = Field(foreign_key="candidate.id", index=True)
    kind: str = Field(max_length=16)
    stored_name: str = Field(max_length=48, unique=True)
    country: str = Field(max_length=2)  # the one it was sent for, and the only one it counts in
    uploaded_at: datetime = _time()


class Booking(SQLModel, table=True):
    """A booked recruiter call (docs/decisions/journey-order-booking-and-reprompts.md). One per
    candidate, and the second constraint is what stops two people getting the same time."""

    __table_args__ = (sa.UniqueConstraint("country", "starts_at"),)

    candidate_id: int = Field(foreign_key="candidate.id", primary_key=True)
    country: str = Field(max_length=2)  # each country's recruiters have their own calendar
    starts_at: datetime = _time()
    created_at: datetime = _time()


class JobCheckpoint(SQLModel, table=True):
    """When a background job last ran, by job name, such as the inbound catch-up
    (docs/decisions/twilio-webhook-ack-then-reply.md). Real time, never the test clock, since it
    is compared with Twilio's own timestamps."""

    __tablename__ = "job_checkpoint"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr

    name: str = Field(max_length=48, primary_key=True)
    at: datetime = _time()


class TestClockOffset(SQLModel, table=True):
    """One row: the demo's test clock offset, so the webhook and scheduler share one time
    (docs/decisions/sender-interface-and-simulated-templates.md)."""

    __tablename__ = "test_clock"  # pyright: ignore[reportAssignmentType]  # SQLModel types it as declared_attr
    __test__ = False  # not a pytest test class

    id: int = Field(default=1, primary_key=True)
    offset_seconds: float = Field(default=0.0)
    updated_at: datetime = _time()
