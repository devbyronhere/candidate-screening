"""Recruiter sessions kept on the server, so logging out or "log out everywhere" really ends
them (docs/decisions/portal-login-password-session.md).

The cookie carries a random session id. The table keeps only its sha256, so a leaked database
can't be turned back into a working cookie. A session counts while it isn't revoked and is
younger than the lifetime the caller passes (``session_cookie_days``).
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlmodel import Session, col, select

from screening.clock import Clock
from screening.models import PortalSession

# 32 random bytes, as for the CSRF token: far beyond guessing. A security floor, not tuning.
_ID_BYTES = 32


def hash_session_id(session_id: str) -> str:
    return hashlib.sha256(session_id.encode()).hexdigest()


def start_session(session: Session, clock: Clock, username: str) -> str:
    """Store a new session and return its id, for the cookie. The id itself isn't kept."""
    session_id = secrets.token_urlsafe(_ID_BYTES)
    session.add(
        PortalSession(
            id_hash=hash_session_id(session_id), username=username, created_at=clock.now()
        )
    )
    return session_id


def active_username(
    session: Session, clock: Clock, session_id: str, lifetime: timedelta
) -> str | None:
    """Whose session this is, or None if it's unknown, revoked or older than ``lifetime``."""
    row = session.get(PortalSession, hash_session_id(session_id))
    if row is None or row.revoked_at is not None or row.created_at + lifetime <= clock.now():
        return None
    return row.username


def revoke_session(session: Session, clock: Clock, session_id: str) -> None:
    row = session.get(PortalSession, hash_session_id(session_id))
    if row is not None and row.revoked_at is None:
        row.revoked_at = clock.now()
        session.add(row)


def revoke_all_sessions(session: Session, clock: Clock, username: str) -> int:
    """Revoke every session of one recruiter not revoked yet. Returns how many that was."""
    rows = session.exec(
        select(PortalSession).where(
            PortalSession.username == username, col(PortalSession.revoked_at).is_(None)
        )
    ).all()
    now = clock.now()
    for row in rows:
        row.revoked_at = now
        session.add(row)
    return len(rows)
