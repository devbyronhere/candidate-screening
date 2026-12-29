"""Fill an empty database with made-up candidates: ``uv run screening-seed``.

For a reviewer with no Twilio or Claude account, so the portal has something to show. Each chat
in ``data/seed_candidates.yaml`` goes through the real turn code. The file only stands in for
Claude's reading of each message, so every status, flag and summary is one the app would produce.
Replies are the pre-written wording, the same as when Claude is down. No nudge is planned for them,
and each is marked ``is_sample``, so ``send_safely`` never messages them, now or later.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.engine import Engine

from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.gateway import CallResult, ExtractRequest, ReplyRequest
from screening.agent.machine import Inbound
from screening.agent.reply import Reply
from screening.clock import FixedClock, SystemClock
from screening.conversation import handle_inbound
from screening.db import make_engine, session_scope
from screening.run import upgrade_database
from screening.sending import RecordingSender, Senders
from screening.settings import Settings, load_settings
from screening.store import candidates as store
from screening.vocab import WEEKDAYS

SEED_FILE = Path(__file__).parent / "data" / "seed_candidates.yaml"
TURN_GAP = timedelta(minutes=1)


class ScriptedGateway:
    """Reads each message as the file says, and never words a reply."""

    def __init__(self) -> None:
        self.reading = empty_extraction()

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        return CallResult(self.reading)

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return CallResult(None)  # so the turn uses its pre-written wording


def _reading(values: dict[str, Any]) -> Extraction:
    """The values the file gives, checked like a model's answer. Days left out have no shifts."""
    if "shift_grid" in values:
        values = values | {"shift_grid": dict.fromkeys(WEEKDAYS) | values["shift_grid"]}
    return Extraction.model_validate(empty_extraction().model_dump() | values)


async def seed(engine: Engine, settings: Settings, now: datetime) -> int:
    """Add the candidates and return how many. Refuses if the database already has any."""
    with session_scope(engine) as session:
        if store.list_candidates(session, limit=1):
            raise SystemExit("This database already has candidates, so nothing was added.")
    # With no nudge rules, a turn plans none, so there's never a row for the scheduler to pick up.
    quiet = settings.model_copy(update={"in_window_nudges": [], "outside_window_nudges": []})
    sender = RecordingSender()  # never called: they're samples
    gateway = ScriptedGateway()
    people = yaml.safe_load(SEED_FILE.read_text(encoding="utf-8"))
    for person in people:
        clock = FixedClock(now - timedelta(hours=person["hours_ago"]))
        phone = f"whatsapp:{person['phone']}"
        with session_scope(engine) as session:
            store.get_or_create(session, phone, settings, clock, is_sample=True)
        for turn in person["chat"]:
            gateway.reading = _reading(turn.get("reads", {}))
            await handle_inbound(
                engine, phone=phone,
                inbound=Inbound(text=turn["say"], button_id=turn.get("tap")), twilio_sid=None,
                gateway=gateway, senders=Senders(text=sender, template=sender),
                settings=quiet, clock=clock,
            )  # fmt: skip
            clock.advance(TURN_GAP)
    return len(people)


def main() -> None:
    settings = load_settings()
    store.phone_hash_key()  # a clear error now, not halfway through
    upgrade_database()
    count = asyncio.run(seed(make_engine(settings), settings, SystemClock().now()))
    print(f"Added {count} made-up candidates. Start the portal with: uv run screening-serve")


if __name__ == "__main__":
    main()
