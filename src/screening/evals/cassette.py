"""Recorded model calls, so a scenario replays offline
(docs/decisions/evals-pytest-yaml-scenarios.md).

    live run ──► RecordingGateway(ClaudeGateway) ──► one cassette per scenario x path x variant
    CI run   ──► ReplayGateway(cassette)         ──► the same Extraction and Reply, no network

A cassette holds, per turn key, the extract and reply calls in the order the agent made them.
Each call is either a value (the model's parsed output) or a failure kind, which replays as a
failed call so the agent's own fallback runs. Hand-written cassettes may give an extraction as
only the fields it sets; the rest are empty, as in a real "nothing found" answer.

Replay is strict: a call the cassette doesn't have, or a recorded call the agent didn't make,
stops the run with ``CassetteError``. That means the agent or the scenario changed since the
recording, so it needs a fresh one; it is never papered over.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.gateway import (
    Attempt,
    CallResult,
    ExtractRequest,
    FailureKind,
    ModelGateway,
    ReplyRequest,
)
from screening.agent.reply import Reply
from screening.evals.format import Run
from screening.settings import REPO_ROOT

CASSETTES_DIR = REPO_ROOT / "evals" / "cassettes"
REPLAY_MODEL = "replay"


class CassetteError(Exception):
    """The cassette and the run disagree: re-record it."""


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: dict[str, Any] | None = None
    failure: FailureKind | None = None
    alert: bool = False  # a failure a retry can't fix, so replay raises the same alert
    attempts: list[dict[str, Any]] | None = None  # as recorded, for the llm_calls checks later

    @model_validator(mode="after")
    def _one(self) -> Call:
        if (self.value is None) == (self.failure is None):
            raise ValueError("a call is either a value or a failure")
        return self


class TurnCalls(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extract: list[Call] = Field(default_factory=list)
    reply: list[Call] = Field(default_factory=list)


class Cassette(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str
    path: str
    variant: str
    source: Literal["hand-written", "recorded"]
    note: str | None = None
    # Used for a reply call a turn doesn't list. A hand-written cassette sets it to a failure,
    # so every reply comes from the pre-written wording.
    default_reply: Call | None = None
    turns: dict[str, TurnCalls] = Field(default_factory=dict)


def cassette_path(run: Run, directory: Path = CASSETTES_DIR) -> Path:
    return directory / run.scenario.id / f"{run.path}--{run.variant}.json"


def load_cassette(path: Path, run: Run) -> Cassette:
    try:
        cassette = Cassette.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise CassetteError(f"{path.name}: {exc}") from exc
    if (cassette.scenario, cassette.path, cassette.variant) != (
        run.scenario.id, run.path, run.variant,
    ):  # fmt: skip
        raise CassetteError(f"{path} is for {cassette.scenario}/{cassette.path}/"
                            f"{cassette.variant}, not {run.id}")  # fmt: skip
    keys = {t.key for t in run.turns}
    unknown = sorted(set(cassette.turns) - keys)
    if unknown:
        raise CassetteError(f"{path.name}: turns {unknown} are not in {run.id}")
    return cassette


def save_cassette(cassette: Cassette, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(cassette.model_dump(mode="json", exclude_none=True), ensure_ascii=False,
                      indent=2)  # fmt: skip
    path.write_text(text + "\n", encoding="utf-8")


class ReplayGateway:
    """Plays a cassette back. The runner calls ``begin_turn`` before each candidate turn and
    ``end_turn`` after it."""

    def __init__(self, cassette: Cassette) -> None:
        self._cassette = cassette
        self._turn: str | None = None
        self._extract: list[Call] = []
        self._reply: list[Call] = []

    def begin_turn(self, key: str) -> None:
        self._turn = key
        calls = self._cassette.turns.get(key, TurnCalls())
        self._extract = list(calls.extract)
        self._reply = list(calls.reply)

    def end_turn(self) -> None:
        left = {"extract": len(self._extract), "reply": len(self._reply)}
        if any(left.values()):
            raise CassetteError(f"turn {self._turn}: recorded calls the agent didn't make {left}")
        self._turn = None

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        call = self._next(self._extract, "extract", None)
        if call.value is None:
            return _failed("extract", call)
        values = {**empty_extraction().model_dump(), **call.value}
        try:
            extraction = Extraction.model_validate(values)
        except ValidationError as exc:
            raise CassetteError(f"turn {self._turn}: bad recorded extraction: {exc}") from exc
        return CallResult(extraction, _attempts("extract", call))

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        call = self._next(self._reply, "reply", self._cassette.default_reply)
        if call.value is None:
            return _failed("reply", call)
        try:
            reply = Reply.model_validate(call.value)
        except ValidationError as exc:
            raise CassetteError(f"turn {self._turn}: bad recorded reply: {exc}") from exc
        return CallResult(reply, _attempts("reply", call))

    def _next(self, queue: list[Call], kind: str, default: Call | None) -> Call:
        if self._turn is None:
            raise CassetteError(f"a {kind} call outside a turn")
        if queue:
            return queue.pop(0)
        if default is not None:
            return default
        raise CassetteError(f"turn {self._turn}: the cassette has no more {kind} calls")


def _attempts(call: Literal["extract", "reply"], recorded: Call) -> list[Attempt]:
    if recorded.attempts:
        return [Attempt(**a) for a in recorded.attempts]
    result = recorded.failure or "ok"
    return [Attempt(call, REPLAY_MODEL, 1, 0, result)]


def _failed(call: Literal["extract", "reply"], recorded: Call) -> CallResult[Any]:
    return CallResult(None, _attempts(call, recorded), recorded.failure, alert=recorded.alert)


class RecordingGateway:
    """Wraps a real gateway and keeps every result, to write as a cassette after the run."""

    def __init__(
        self, inner: ModelGateway, run: Run, on_turn: Callable[[str], None] | None = None
    ) -> None:
        """``on_turn`` hears each turn's key as it starts, for a gateway with planned faults."""
        self._inner = inner
        self._on_turn = on_turn
        self._cassette = Cassette(scenario=run.scenario.id, path=run.path, variant=run.variant,
                                  source="recorded")  # fmt: skip
        self._turn: str | None = None

    @property
    def cassette(self) -> Cassette:
        return self._cassette

    def begin_turn(self, key: str) -> None:
        self._turn = key
        self._cassette.turns.setdefault(key, TurnCalls())
        if self._on_turn is not None:
            self._on_turn(key)

    def end_turn(self) -> None:
        self._turn = None

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        result = await self._inner.extract(request, budget_seconds)
        self._calls().extract.append(_record(result))
        return result

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        result = await self._inner.reply(request, budget_seconds)
        self._calls().reply.append(_record(result))
        return result

    def _calls(self) -> TurnCalls:
        if self._turn is None:
            raise CassetteError("a model call outside a turn")
        return self._cassette.turns[self._turn]


def _record(result: CallResult[Any]) -> Call:
    attempts = [asdict(a) for a in result.attempts]
    if result.value is None:
        return Call(failure=result.failure or "bad_output", alert=result.alert, attempts=attempts)
    return Call(value=result.value.model_dump(mode="json"), attempts=attempts)
