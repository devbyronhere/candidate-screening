"""Pre-written wording and the code-built parts of a message (lists, labels, dates).

The model writes the friendly text around a step; anything that must be exact (store lists,
option labels, the read-back, dates) is formatted here from stored data. The same functions
fill the fallback messages in config/messages/fallbacks.yaml.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import cache
from itertools import groupby
from pathlib import Path
from typing import Any, Literal

import yaml

from screening.agent.gates import effective_vehicle
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import CONFIG_DIR, Settings
from screening.vocab import WEEKDAYS, Country, Language

FALLBACKS_PATH = CONFIG_DIR / "messages" / "fallbacks.yaml"

_MONTHS = {
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
           "septiembre", "octubre", "noviembre", "diciembre"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
}  # fmt: skip


class _KeepMissing(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class Wording:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    @classmethod
    @cache
    def default(cls, path: Path = FALLBACKS_PATH) -> Wording:
        return cls(yaml.safe_load(path.read_text(encoding="utf-8")))

    def has(self, key: str) -> bool:
        return key in self._data

    def has_label(self, group: str, item: str) -> bool:
        return item in self._data[group]

    def _pick(self, entry: dict[str, str], language: Language, country: Country) -> str:
        return entry.get(f"{language}-{country}") or entry[language]

    def text(self, key: str, language: Language, country: Country, **values: Any) -> str:
        """Fill a template. A missing value leaves its placeholder, so a fallback never crashes;
        tests check that no step leaves one behind."""
        template = self._pick(self._data[key], language, country)
        return template.format_map(_KeepMissing(values))

    def label(self, group: str, item: str, language: Language, country: Country) -> str:
        entry = self._data[group].get(item)
        return self._pick(entry, language, country) if entry else item

    def labels(self, group: str) -> list[str]:
        """Every label of a group, in every language."""
        return [text for entry in self._data[group].values() for text in entry.values()]

    def option(self, option_id: str, language: Language, country: Country) -> str:
        return self.label("options", option_id, language, country)


def format_date(value: date, language: Language, today: date | None = None) -> str:
    """With its year when that isn't this year: someone who turns 18 in March 2028 shouldn't read
    "1 March" and come back in seven weeks."""
    of = " de " if language == "es" else " "
    text = f"{value.day}{of}{_MONTHS[language][value.month - 1]}"
    return f"{text}{of}{value.year}" if today and value.year != today.year else text


def format_slot(slot: str, language: Language, country: Country, *, short: bool = False) -> str:
    """A call time, "2027-01-14T1000", in words: "jueves 14 de enero a las 10:00 (hora de
    Madrid)", or "jue 14 ene, 10:00" for a row of the list."""
    w = Wording.default()
    on, _, at = slot.partition("T")
    day = date.fromisoformat(on)
    clock = f"{at[:2]}:{at[2:]}"
    weekday = w.label("days", WEEKDAYS[day.weekday()], language, country)
    if short:
        return f"{weekday[:3]} {day.day} {_MONTHS[language][day.month - 1][:3]}, {clock}"
    return w.text("call_time", language, country, weekday=weekday, clock=clock,
                  date=format_date(day, language))  # fmt: skip


def format_experience(years: float, language: Language, country: Country) -> str:
    """ "6 meses" rather than "0.5 años", and never more than one decimal."""

    def unit(name: str) -> str:
        return Wording.default().label("readback", name, language, country)

    if 0 < years < 1:
        months = max(1, round(years * 12))
        return f"{months} {unit('month' if months == 1 else 'months')}"
    shown = f"{round(years, 1):g}"
    return f"{shown} {unit('year' if shown == '1' else 'years')}"


def format_grid(grid: dict[str, list[str]], language: Language, country: Country) -> str:
    """The days and shifts in words. Three or more days in a row with the same shifts are said as
    a range ("lunes a viernes comida y cena"): a full week is too long for a message otherwise."""
    w = Wording.default()
    joiner = f" {w.label('joiners', 'and', language, country)} "
    parts = []
    for slots, run in groupby(WEEKDAYS, key=grid.get):
        if slots is None:
            continue
        names = [w.label("days", day, language, country) for day in run]
        if len(names) >= 3:
            names = [f"{names[0]} {w.label('joiners', 'to', language, country)} {names[-1]}"]
        shifts = joiner.join(w.label("slots", s, language, country) for s in slots)
        parts += [f"{name} {shifts}" for name in names]
    return ", ".join(parts)


def format_store_list(stores: list[dict[str, Any]]) -> str:
    return "\n".join(f"{i}. {s['name']} ({s['km']:g} km)" for i, s in enumerate(stores, 1))


def format_readback(facts: dict[str, Any], state: CandidateState, today: date | None = None) -> str:
    """The read-back as short lines, built from stored values only."""
    w = Wording.default()
    lang, country = state.language, state.country

    def label(item: str) -> str:
        return w.label("readback", item, lang, country)

    lines = [f"• {facts['full_name']}" if facts.get("full_name") else None]
    if facts.get("postcode"):
        lines.append(f"• {label('postcode')} {facts['postcode']}")
    if facts.get("stores"):
        lines.append(f"• {', '.join(facts['stores'])}")
    vehicle = facts.get("vehicle")
    if vehicle == "store_vehicle":
        lines.append(f"• {label('store_vehicle')}")
    elif vehicle:
        held = facts.get("licence_class")
        licence = f", {w.option(held, lang, country)}" if held else ""
        lines.append(f"• {w.option(vehicle, lang, country)}{licence}")
    if facts.get("availability"):
        avail = w.option(facts["availability"], lang, country)
        sched = facts.get("preferred_schedule")
        hours = label(sched) if sched == "flexible" else sched and w.option(sched, lang, country)
        lines.append(f"• {avail}" + (f", {hours}" if hours else ""))
    if facts.get("shift_grid"):
        lines.append(f"• {format_grid(facts['shift_grid'], lang, country)}")
    if facts.get("start_date"):
        start = format_date(date.fromisoformat(facts["start_date"]), lang, today)
        lines.append(f"• {label('start')}: {start}")
    years = facts.get("experience_years")
    if years is not None:
        platforms = facts.get("experience_platforms") or []
        apps = ", ".join(w.label("platforms", p, lang, country) for p in platforms)
        exp = format_experience(years, lang, country) + (f" ({apps})" if apps else "")
        lines.append(f"• {label('experience')}: {exp}")
    return "\n".join(line for line in lines if line)


def first_name(state: CandidateState) -> str:
    """What to call them, or "" when we don't know. A name with a curly brace in it is a pasted
    template ("{nombre}"), and would read as a placeholder of ours, so it counts as unknown."""
    name = state.memory.preferred_name or (state.fields.full_name or "").split(" ")[0]
    return "" if "{" in name or "}" in name else name


def _name_part(state: CandidateState) -> str:
    """The name as the templates take it: ", Lucía", or nothing when we don't have one."""
    name = first_name(state)
    return f", {name}" if name else ""


def nudge_text(
    key: str, state: CandidateState, pending: Step | None = None, call_time: str = ""
) -> str:
    """A nudge or template, pre-written so it can never invent anything. ``key`` is
    ``nudge.<rule id>`` or ``template.<template name>``. ``pending`` is the question they left
    unanswered, for a nudge that asks it again; without it, that nudge's open version goes.
    ``call_time`` is for the reminder of a booked call."""
    w = Wording.default()
    values = {"name": _name_part(state)}
    if call_time:
        values["call_time"] = call_time
    if pending is not None:
        values["question"] = question_text(pending, state)
    elif w.has(f"{key}.open"):
        key = f"{key}.open"
    return w.text(key, state.language, state.country, **values)


def rejection_notice(state: CandidateState, settings: Settings, fix: str | None = None) -> str:
    """What the candidate hears once a recruiter has confirmed they're not eligible. ``fix`` is
    what they could put right, "licence", "vehicle" or "insurance"; without it, no reason goes.
    Greets them by first name only, and by none when that takes it over ``reply_max_chars``."""
    w = Wording.default()
    lang, country = state.language, state.country
    first = first_name(state).split()[:1]
    values = {"name": f", {first[0]}" if first else "",
              "contact": settings.rejection_contact_email}  # fmt: skip
    if fix == "licence":
        vehicle = effective_vehicle(state, settings)
        assert vehicle is not None, "a licence only fails for a vehicle we know"
        rule = settings.licence_rules[country][vehicle]
        covers: list[str] = [*rule.classes]
        if rule.b_with_years is not None:
            covers.append(w.text("licence_b_with_years", lang, country, years=rule.b_with_years))
        *most, last = covers
        joiner = f" {w.label('joiners', 'or', lang, country)} "
        values["classes"] = joiner.join([", ".join(most), last] if most else [last])
        values["vehicle"] = w.label("licence_for", vehicle, lang, country)
    key = f"rejection_notice.{fix}" if fix else "rejection_notice"
    text = w.text(key, lang, country, **values)
    if len(text) > settings.reply_max_chars:
        text = w.text(key, lang, country, **values | {"name": ""})
    return text


def safe_text(state: CandidateState) -> str:
    """What goes out instead of a message that still has an unfilled placeholder in it."""
    return Wording.default().text("send_guard", state.language, state.country)


def code_parts(step: Step, state: CandidateState) -> dict[str, str]:
    """The exact pieces a step's message needs, as text, for the reply call and the fallback."""
    w = Wording.default()
    lang, country = state.language, state.country
    f = step.facts
    today = date.fromisoformat(f["today"]) if "today" in f else None
    joiner = f" {w.label('joiners', 'or', lang, country)} "
    parts: dict[str, str] = {"name": first_name(state)}
    if step.name_country or step.id == "right_to_work":  # anywhere else, the model repeats it
        parts["country_name"] = w.label("countries", country, lang, country)
    if "min_age" in f:
        parts["min_age"] = str(f["min_age"])
    if "stores" in f:
        parts["stores"] = format_store_list(f["stores"])
    if "chosen" in f:
        by_id = {d.store_id: d.name for d in state.fields.stores_in_reach}
        parts["chosen"] = ", ".join(by_id[c] if c in by_id else str(c) for c in f["chosen"])
    if "nearest" in f:
        parts["nearest_name"] = f["nearest"]["name"]
        parts["nearest_km"] = f"{f['nearest']['km']:g}"
    if "grid" in f:
        parts["grid"] = format_grid(f["grid"], lang, country)
    if "start_date" in f:
        parts["start_date"] = format_date(date.fromisoformat(f["start_date"]), lang, today)
    if "readback" in f:
        parts["readback"] = format_readback(f["readback"], state, today)
    if f.get("ready_by"):
        parts["ready_by"] = format_date(date.fromisoformat(f["ready_by"]), lang, today)
    if f.get("needed_licences"):
        labels = [w.option(c, lang, country) for c in f["needed_licences"]]
        parts["needed"] = _one_of(labels, joiner)
    if "retention_months" in f:
        months = parts["retention_months"] = str(f["retention_months"])
        parts["keep_me"] = w.text("keep_me", lang, country, retention_months=months)
    if "call_times" in f:
        rows = (format_slot(s, lang, country, short=True) for s in f["call_times"])
        parts["call_times"] = "\n".join(f"{i}. {row}" for i, row in enumerate(rows, 1))
    if "call" in f:
        parts["call_time"] = format_slot(f["call"], lang, f.get("call_country", country))
    if "own_vehicle" in f:
        vehicle = f["own_vehicle"] or "other"
        parts["your_vehicle"] = w.label("your_vehicle", vehicle, lang, country)
    if step.kind == "outcome" and f.get("reason"):
        parts["reason_text"] = w.label("reasons", f["reason"], lang, country)
        if "tip" in f:
            # The codes alone: the vehicle is named right before them.
            tip = w.label("tips", f["reason"], lang, country)
            kind = w.label("licence_kinds", f["tip"]["vehicle"] or "", lang, country)
            needed = _one_of(f["tip"]["classes"], joiner)
            parts["tip"] = tip.format(licence=kind, needed=needed)
    if step.options and "call_times" not in f:
        labels = [w.option(o, lang, country) for o in step.options]
        parts["options"] = ", ".join(labels)
        if step.kind == "clarify":  # "motorbike or bicycle", inside a sentence
            parts["options"] = joiner.join(label.lower() for label in labels)
    return parts


def _one_of(items: list[str], joiner: str) -> str:
    """ "A1, A2 o A"."""
    return joiner.join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


# WhatsApp allows at most three quick-reply buttons; longer option sets go in the text.
WHATSAPP_MAX_BUTTONS = 3


def button_labels(step: Step, state: CandidateState, settings: Settings) -> list[str]:
    """The labels sent as buttons, or nothing when the choices have to be in the text, as call
    times always are."""
    if not settings.interactive_messages_enabled or "call_times" in step.facts:
        return []
    if len(step.options) > WHATSAPP_MAX_BUTTONS:
        return []
    return [Wording.default().option(o, state.language, state.country) for o in step.options]


def reply_parts(step: Step, state: CandidateState, settings: Settings) -> dict[str, str]:
    """``code_parts`` as the reply call gets them. Choices that go out as buttons are left out, or
    the model types them into the message as well. A clarify question still has to say which two
    things it's asking about."""
    parts = code_parts(step, state)
    if step.kind != "clarify" and button_labels(step, state, settings):
        parts.pop("options", None)
    return parts


# What code opens a pre-written question with, when there's something to say first.
OpeningLine = Literal["not_understood", "dont_know", "country_switched"]


def example_day(today: date, settings: Settings) -> date:
    """The date an example gives. People copy it, so it's always one we can take."""
    return today + timedelta(
        days=min(settings.example_date_days_ahead, settings.start_date_max_days)
    )


def example_text(step: Step, state: CandidateState, example_date: date) -> str:
    """An answer they could copy: "Por ejemplo: "el 27 de enero" o "ya"."."""
    w = Wording.default()
    lang, country = state.language, state.country
    if step.kind == "clarify":  # one of the two we've just offered
        labels = [w.option(o, lang, country).split(" (")[0].lower() for o in step.options]
        joiner = f" {w.label('joiners', 'or', lang, country)} "
        example = joiner.join(f'"{label}"' for label in labels)
    else:
        key = f"{step.id}.{step.reask_reason}" if step.reask_reason else step.id
        group = next((k for k in (key, step.id) if w.has_label("examples", k)), "yes_no")
        licence = next((o for o in step.options if o != "none"), "")
        example = w.label("examples", group, lang, country).format(
            date=format_date(example_date, lang), licence=licence
        )
    return w.text("example", lang, country, example=example)


def question_text(step: Step, state: CandidateState) -> str:
    """The pre-written question or message for a step on its own, with nothing opening it."""
    w = Wording.default()
    parts = code_parts(step, state) | {"name": _name_part(state)}
    parts.setdefault("upload_link", "{upload_link}")
    parts.setdefault("keep_me", "")  # answered already, so a second outcome doesn't ask
    key = step.id
    if step.id == "booking" and step.kind == "outcome":
        key = "booking.again" if "call_times" in step.facts else "booking"
    elif step.kind == "outcome" and step.outcome is not None:
        key = f"outcome.{step.outcome.value}"
        if "ready_by" in parts and w.has(f"{key}.ready_by"):
            key = f"{key}.ready_by"
        elif "tip" in parts:
            key = f"{key}.tip"
    elif step.kind == "clarify":
        key = f"{step.id}.clarify" if w.has(f"{step.id}.clarify") else "clarify"
    elif step.reask_reason is not None:
        key = f"{step.id}.{step.reask_reason}"
    elif step.name_country:
        key = f"{step.id}.name_country"
    elif step.facts.get("variant"):
        key = f"{step.id}.{step.facts['variant']}"
    if not step.upload_link and w.has(f"{key}.no_link"):
        key = f"{key}.no_link"
    keys = [*step.facts.get("openings", []), key]
    return " ".join(w.text(k, state.language, state.country, **parts) for k in keys).strip()


def fallback_text(
    step: Step,
    state: CandidateState,
    they_asked: bool = False,
    code_opening: OpeningLine | None = None,
    example_date: date | None = None,
) -> str:
    """The pre-written message for a step, with a link placeholder left for code to fill. When
    they asked something it says a recruiter will answer, since pre-written words can't.
    ``not_understood`` and ``dont_know`` say so and add an example of what to write, for which
    ``example_date`` is the date to give."""
    w = Wording.default()
    opening: list[str] = []
    if state.last_step is None and step.kind != "waiting":
        opening.append("ai_notice")
    elif code_opening is not None:
        opening.append(code_opening)
    if they_asked and step.kind != "waiting" and not state.progress.opted_out:
        opening.append("question_prefix")
    asked_again = code_opening in ("not_understood", "dont_know")
    if step.kind == "plan" and not asked_again:
        opening.append("plan_lead")
    country = w.label("countries", state.country, state.language, state.country)
    lines = [w.text(k, state.language, state.country, country_name=country) for k in opening]
    lines.append(question_text(step, state))
    if asked_again and step.id != "shift_grid":  # that question always has one
        assert example_date is not None, "asking again needs a date for its example"
        example = example_text(step, state, example_date)
        if "call_times" in step.facts:  # the times are a list, so it goes on a line of its own
            return f"{' '.join(lines)}\n{example}"
        lines.append(example)
    return " ".join(lines)
