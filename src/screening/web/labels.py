"""How stored ids read on screen. The database keeps language-neutral ids
(``not_now``, ``outside_area``); recruiters see plain words."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from screening.settings import Settings
from screening.vocab import Status

STATUS_LABELS: dict[str, str] = {
    Status.IN_PROGRESS: "In progress",
    Status.QUALIFIED: "Qualified",
    Status.VERIFIED: "Verified",
    Status.NOT_NOW: "Not now",
    Status.NOT_ELIGIBLE: "Not eligible",
}

COUNTRY_LABELS: dict[str, str] = {"ES": "Spain", "MX": "Mexico"}

SENT_VIA_LABELS: dict[str, str] = {
    "twilio": "WhatsApp",
    "recorded": "Recorded",
    "simulated_template": "Simulated template",
}


def humanise(value: object) -> str:
    """``outside_area`` reads as "Outside area"; lists are joined with commas."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list | tuple):
        return ", ".join(humanise(v) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{humanise(k)}: {humanise(v)}" for k, v in value.items())
    text = str(value).replace("_", " ")
    return text[:1].upper() + text[1:]


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, humanise(status))


def sent_via_label(sent_via: str | None) -> str:
    return SENT_VIA_LABELS.get(sent_via or "", humanise(sent_via))


def local_time(moment: datetime | None, country: str, settings: Settings) -> str:
    """A time in the candidate's country, since that is the day they were talking about."""
    if moment is None:
        return ""
    tz = settings.country_timezones.get(country)  # type: ignore[call-overload]
    local = moment.astimezone(ZoneInfo(tz)) if tz else moment
    return local.strftime("%d %b %Y, %H:%M %Z")


def offset_label(offset: timedelta) -> str:
    """The test clock offset as the banner shows it, such as "+25 h"."""
    hours = offset.total_seconds() / 3600
    return f"+{hours:g} h"
