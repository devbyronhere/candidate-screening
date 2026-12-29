"""What people write about the recruiter call, read by the real model and decided by the real code
(evals/booking_phrases.yaml).

Live, each phrase is sent three times. ``--record-cassettes`` keeps what the model read, so the
replay checks the code against real readings with no network. A wrong booking is the one thing that
must never happen. Asking again is acceptable, and counted.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import pytest

from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.gateway import CallResult, ExtractRequest, ReplyRequest
from screening.agent.reply import Reply
from screening.evals.cassette import CASSETTES_DIR
from screening.evals.phrases import Phrase, ReadOnly, load_phrases, try_phrase
from screening.settings import load_settings

RECORDED = CASSETTES_DIR / "booking-phrases.json"
TRIES = 3
PHRASES = load_phrases()
SETTINGS = load_settings()


class _Recorded:
    """One recorded reading. The reply stays pre-written, as it was live."""

    def __init__(self, value: dict[str, Any]) -> None:
        self._value = value

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        return CallResult(Extraction.model_validate(empty_extraction().model_dump() | self._value))

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return CallResult(None, failure="timeout")


def _recordings() -> dict[str, list[dict[str, Any]]]:
    return json.loads(RECORDED.read_text(encoding="utf-8")) if RECORDED.exists() else {}


async def test_no_recorded_reading_books_a_wrong_time(request: pytest.FixtureRequest) -> None:
    recorded = _recordings()
    score: Counter[str] = Counter()
    not_right: list[str] = []
    for phrase in PHRASES:
        for value in recorded[phrase.id]:
            verdict = await try_phrase(phrase, _Recorded(value), SETTINGS)
            score[verdict] += 1
            if verdict != "right":
                not_right.append(f"{verdict}: {phrase.id} (want {phrase.want})")
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line("")
        reporter.write_line(f"booking phrases: {dict(score)} of {score.total()}")
        for line in not_right:
            reporter.write_line(f"  {line}")
    assert score["wrong_booking"] == 0, not_right
    assert score["wrong"] == 0, not_right


def test_every_phrase_was_recorded_three_times() -> None:
    recorded = _recordings()
    assert set(recorded) == {p.id for p in PHRASES}
    assert {len(tries) for tries in recorded.values()} == {TRIES}


@pytest.mark.live
@pytest.mark.parametrize("phrase", PHRASES, ids=lambda p: p.id)
async def test_phrase_live(phrase: Phrase, request: pytest.FixtureRequest) -> None:
    from screening.llm.gateway import ClaudeGateway  # only here: needs a key

    gateway = ReadOnly(ClaudeGateway(SETTINGS))
    verdicts, readings = [], []
    for _ in range(TRIES):
        verdicts.append(await try_phrase(phrase, gateway, SETTINGS))
        readings.append(gateway.read)
    if request.config.getoption("--record-cassettes"):
        blank = empty_extraction().model_dump(mode="json")
        kept = [{k: v for k, v in (r or {}).items() if v != blank[k]} for r in readings]
        everything = _recordings() | {phrase.id: kept}
        known = [p.id for p in PHRASES]
        ordered = {k: everything[k] for k in known if k in everything}
        RECORDED.write_text(
            json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
    assert "wrong_booking" not in verdicts, (verdicts, readings)
    assert "wrong" not in verdicts, (verdicts, readings)
