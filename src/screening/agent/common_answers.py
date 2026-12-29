"""Short answers people often send, read by code (docs/decisions/common-answers-list.md).

``config/common_answers.yaml`` says what "none" or "whenever" means for each question. When the
whole message is on the list for the question we just asked, code's reading wins over the model's,
which gets the same list as examples in its prompt.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any, Literal

import yaml

from screening.settings import CONFIG_DIR
from screening.text import fold

COMMON_ANSWERS_PATH = CONFIG_DIR / "common_answers.yaml"
ANY_STEP = "any_step"  # phrases that count whatever we asked
Mention = Literal["dont_know", "thanks", "some_experience"]

_YES_NO: dict[str, dict[str, Any]] = {
    "yes": {"confirmation": "yes"},
    "no": {"confirmation": "no"},
}


def _same_id(field: str, *values: str) -> dict[str, dict[str, Any]]:
    return {value: {field: value} for value in values}


# What each meaning fills in the extraction, by question. A meaning that isn't here fails the load.
FILLS: dict[str, dict[str, dict[str, Any]]] = {
    "age_18_plus": {"yes": {"age_18_plus": True}, "no": {"age_18_plus": False}},
    "right_to_work": _same_id("right_to_work", "yes", "no", "not_sure"),
    "work_country": {"ES": {"location_text": "España"}, "MX": {"location_text": "México"}},
    "store_choice": {
        "store_all": {"store_choice": "all"},
        "store_choose": {"store_choice": "choose"},
    },
    "commute_offer": _YES_NO,
    "own_vehicle": {"yes": {"own_vehicle": True}, "no": {"own_vehicle": False}},
    "vehicle_type": _same_id("vehicle_type", "moped", "motorbike", "car"),
    "licence_class": {
        "none": {"licence_held": False},
        **{c: {"licence_held": True, "licence_class": c} for c in ("AM", "A1", "A2", "B")},
    },
    "insured_for_rider": _same_id("insured_for_rider", "yes", "no", "not_sure"),
    "availability": _same_id("availability", "full_time", "part_time", "weekends"),
    "preferred_schedule": _same_id(
        "preferred_schedule", "morning", "afternoon", "evening", "flexible"
    ),
    "start_date": {"now": {"start_date_text": "now"}},
    "experience": {
        "none": {"experience_years": 0.0, "experience_platforms": []},
        "some": {},  # they have some, but not how much: nothing to store yet
    },
    **dict.fromkeys(
        ("store_choice_confirm", "shift_grid_confirm", "start_date_confirm", "confirm"), _YES_NO
    ),
    **{
        f"plan_to_fix.{gate}": {"yes": {"plan_has_plan": True}, "no": {"plan_has_plan": False}}
        for gate in ("right_to_work", "vehicle", "licence", "insurance")
    },
    "keep_me": _same_id("keep_me", "yes", "no"),
    ANY_STEP: {"stop": {"opt_out": True}},
}  # fmt: skip

# "siiii" and "noooo". Never digits, so a number stays the number they typed.
_STRETCHED = re.compile(r"([a-z])\1{2,}")
# "No, tengo experiencia" is the opposite of "no tengo experiencia", and only the comma says so.
_NO_BUT_I_HAVE = re.compile(r"\bno\s*,\s*tengo\b")


def _words(text: str) -> str:
    """Lower case, no accents, punctuation or emoji, and stretched letters back to one."""
    plain = re.sub(r"['\u2019]", "", fold(text))
    return _STRETCHED.sub(r"\1", " ".join(re.findall(r"[a-z0-9]+", plain)))


class CommonAnswers:
    def __init__(self, data: dict[str, Any]) -> None:
        ignore = {_words(p) for phrases in data.pop("ignore", {}).values() for p in phrases}
        longest_first = sorted(ignore, key=len, reverse=True)
        self._ignore = re.compile(rf"\b(?:{'|'.join(map(re.escape, longest_first))})\b")
        self._mentions = {
            kind: {_words(str(p)) for phrases in by_language.values() for p in phrases}
            for kind, by_language in data.pop("mentions", {}).items()
        }
        self.phrases: dict[str, dict[str, list[str]]] = {}
        self._meaning: dict[tuple[str, str], str] = {}
        for step, meanings in data.items():
            for meaning, by_language in meanings.items():
                if meaning not in FILLS.get(step, {}):
                    raise ValueError(f"common_answers.yaml: {step} can't mean {meaning!r}")
                said = [str(p) for phrases in by_language.values() for p in phrases]
                self.phrases.setdefault(step, {})[meaning] = said
                for phrase in said:
                    known = self._meaning.setdefault((step, _words(phrase)), meaning)
                    if known != meaning:
                        raise ValueError(f"common_answers.yaml: {phrase!r} means two things for "
                                         f"{step}: {known} and {meaning}")  # fmt: skip

    @classmethod
    @cache
    def default(cls, path: Path = COMMON_ANSWERS_PATH) -> CommonAnswers:
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")))

    def meaning(self, step: str, text: str) -> str | None:
        """What the whole message means as an answer to ``step``, or None if it isn't listed. A
        message with a question mark may be asking us something, so that's the model's to read."""
        if "?" in text or _NO_BUT_I_HAVE.search(fold(text)):
            return None
        said = _words(text)
        bare = " ".join(self._ignore.sub(" ", said).split())
        return self._meaning.get((step, said)) or self._meaning.get((step, bare))

    def mentions(self, kind: Mention, text: str) -> bool:
        """Whether one of the ``kind`` phrases is anywhere in the message. Only for choosing how to
        ask again once there was no usable answer: it never fills anything in."""
        said = f" {_words(text)} "
        return any(f" {phrase} " in said for phrase in self._mentions[kind])

    def examples(self) -> Iterable[tuple[str, dict[str, Any], list[str]]]:
        """The question, what an answer fills in and the phrases, for the extraction prompt. The
        model never gets a message that only asks us to stop, so those aren't in it."""
        for step, meanings in self.phrases.items():
            if step == ANY_STEP:
                continue
            for meaning, said in meanings.items():
                yield step, FILLS[step][meaning], said


def asks_to_stop(text: str) -> bool:
    """Whether the whole message is a clear "stop messaging me", with no model needed."""
    return CommonAnswers.default().meaning(ANY_STEP, text) is not None
