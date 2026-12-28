"""When a background job last ran, kept in the database so a restart picks up where it left off."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session

from screening.models import JobCheckpoint


def get(session: Session, name: str) -> datetime | None:
    row = session.get(JobCheckpoint, name)
    return row.at if row is not None else None


def put(session: Session, name: str, at: datetime) -> None:
    row = session.get(JobCheckpoint, name) or JobCheckpoint(name=name, at=at)
    row.at = at
    session.add(row)
