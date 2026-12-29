"""Pre-written wording and the code-built parts of a message (lists, labels, dates).

The model writes the friendly text around a step; anything that must be exact (store lists,
option labels, the read-back, dates) is formatted here from stored data. The same functions
fill the fallback messages in config/messages/fallbacks.yaml.
"""

from __future__ import annotations

from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import CONFIG_DIR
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

    def option(self, option_id: str, language: Language, country: Country) -> str:
        return self.label("options", option_id, language, country)


def format_date(value: date, language: Language) -> str:
    month = _MONTHS[language][value.month - 1]
    return f"{value.day} de {month}" if language == "es" else f"{value.day} {month}"


def format_grid(grid: dict[str, list[str]], language: Language, country: Country) -> str:
    w = Wording.default()
    joiner = " y " if language == "es" else " and "
    parts = []
    for day in WEEKDAYS:
        if day in grid:
            slots = joiner.join(w.label("slots", s, language, country) for s in grid[day])
            parts.append(f"{w.label('days', day, language, country)} {slots}")
    return ", ".join(parts)


def format_store_list(stores: list[dict[str, Any]]) -> str:
    return "\n".join(f"{i}. {s['name']} ({s['km']:g} km)" for i, s in enumerate(stores, 1))


def format_readback(facts: dict[str, Any], state: CandidateState) -> str:
    """The read-back as short lines, built from stored values only."""
    w = Wording.default()
    lang, country = state.language, state.country
    es = lang == "es"
    lines = [f"• {facts['full_name']}" if facts.get("full_name") else None]
    if facts.get("postcode"):
        lines.append(f"• {'CP' if es else 'Postcode'} {facts['postcode']}")
    if facts.get("stores"):
        lines.append(f"• {', '.join(facts['stores'])}")
    vehicle = facts.get("vehicle")
    if vehicle == "store_vehicle":
        lines.append("• " + ("Vehículo de la tienda" if es else "Store vehicle"))
    elif vehicle:
        licence = f", {facts['licence_class']}" if facts.get("licence_class") else ""
        lines.append(f"• {w.option(vehicle, lang, country)}{licence}")
    if facts.get("availability"):
        avail = w.option(facts["availability"], lang, country)
        sched = facts.get("preferred_schedule")
        lines.append(f"• {avail}" + (f", {w.option(sched, lang, country)}" if sched else ""))
    if facts.get("shift_grid"):
        lines.append(f"• {format_grid(facts['shift_grid'], lang, country)}")
    if facts.get("start_date"):
        start = format_date(date.fromisoformat(facts["start_date"]), lang)
        lines.append(f"• {'Empiezas' if es else 'Start'}: {start}")
    years = facts.get("experience_years")
    if years is not None:
        apps = ", ".join(facts.get("experience_platforms") or [])
        exp = f"{years:g} {'años' if es else 'years'}" + (f" ({apps})" if apps else "")
        lines.append(f"• {'Experiencia' if es else 'Experience'}: {exp}")
    return "\n".join(line for line in lines if line)


def first_name(state: CandidateState) -> str:
    return state.memory.preferred_name or (state.fields.full_name or "").split(" ")[0]


def nudge_text(key: str, state: CandidateState) -> str:
    """A nudge or template, pre-written so it can never invent anything. ``key`` is
    ``nudge.<rule id>`` or ``template.<template name>``."""
    name = first_name(state)
    return Wording.default().text(
        key, state.language, state.country, name=f", {name}" if name else ""
    )


def code_parts(step: Step, state: CandidateState) -> dict[str, str]:
    """The exact pieces a step's message needs, as text, for the reply call and the fallback."""
    w = Wording.default()
    lang, country = state.language, state.country
    f = step.facts
    parts: dict[str, str] = {
        "name": first_name(state),
        "country_name": w.label("countries", country, lang, country),
    }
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
        parts["start_date"] = format_date(date.fromisoformat(f["start_date"]), lang)
    if "readback" in f:
        parts["readback"] = format_readback(f["readback"], state)
    if f.get("ready_by"):
        parts["ready_by"] = format_date(date.fromisoformat(f["ready_by"]), lang)
    if step.options:
        parts["options"] = ", ".join(w.option(o, lang, country) for o in step.options)
    return parts


def fallback_text(step: Step, state: CandidateState) -> str:
    """The pre-written message for a step, with a link placeholder left for code to fill."""
    w = Wording.default()
    lang, country = state.language, state.country
    parts = code_parts(step, state)
    parts.setdefault("upload_link", "{upload_link}")
    if step.kind == "outcome" and step.outcome is not None:
        return w.text(f"outcome.{step.outcome.value}", lang, country, **parts)
    if step.kind == "clarify":
        return w.text("clarify", lang, country, **parts)
    body = w.text(step.id, lang, country, **parts)
    if step.kind == "reask":
        return f"{w.text('reask_prefix', lang, country)} {body}"
    return body
