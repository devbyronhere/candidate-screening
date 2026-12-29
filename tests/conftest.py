from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.machine import (
    Inbound,
    apply_extraction,
    finalise_outcome,
    mark_asked,
    next_step,
)
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import Settings, load_settings
from screening.vocab import Country, Language

# A Wednesday, as in the scenario files.
TODAY = date(2027, 1, 13)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return load_settings()


def make_settings(**overrides: Any) -> Settings:
    return load_settings(overrides=overrides)


def ex(**values: Any) -> Extraction:
    """An extraction with only the given values set, as the model would return it."""
    return empty_extraction().model_copy(update=values)


class Chat:
    """Drives the state machine turn by turn with scripted extractions, no model involved."""

    def __init__(
        self,
        settings: Settings,
        *,
        country: Country = "ES",
        language: Language = "es",
        today: date = TODAY,
    ) -> None:
        self.settings = settings
        self.today = today
        self.state = CandidateState(phone="+34600000001", country=country, language=language)
        self.step = self._advance()

    def _advance(self) -> Step:
        step = next_step(self.state, self.settings, self.today)
        if step.kind == "outcome":
            finalise_outcome(self.state, self.settings, self.today)
        mark_asked(self.state, step)
        return step

    def say(self, extraction: Extraction | None = None, **kw: Any) -> Step:
        inbound = Inbound(
            text=kw.pop("text", ""),
            button_id=kw.pop("button", None),
            pin=kw.pop("pin", None),
        )
        apply_extraction(self.state, extraction or ex(**kw), inbound, self.settings, self.today)
        self.step = self._advance()
        return self.step

    @property
    def asks(self) -> str:
        return self.step.id
