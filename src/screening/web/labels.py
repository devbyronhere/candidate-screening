"""How stored ids read on screen. The database keeps language-neutral ids
(``not_now``, ``outside_area``); recruiters see plain words."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from screening.settings import Settings
from screening.vocab import WEB_CHAT, WHATSAPP, Status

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
    "web": "Web chat",
    "recorded": "Recorded",
    "simulated_template": "Simulated template",
    "sample": "Sample, not sent",
}


# What the candidate heard after a sign-off, by ``SignOff.notice``. A notice that failed or was cut
# off has its own wording in _sign_off.html.
NOTICE_LABELS: dict[str, str] = {
    "sent": "Sent on WhatsApp",
    "recorded": "Message recorded, not sent: no WhatsApp account is connected",
    "simulated": "Simulated template, logged and not delivered",
    "sample": "Sample, not sent: this candidate is made up",
    "off": "Not told: rejection notices are switched off",
    "opted_out": "Not told: they said STOP",
    "none": "Nothing was sent",
    "contacted": "Told by a recruiter, outside this app",
}

LANGUAGE_LABELS: dict[str, str] = {"es": "Spanish", "en": "English"}

# What each answer is called, on the card and inside a flag.
FIELD_LABELS: dict[str, str] = {
    "full_name": "full name",
    "age_18_plus": "18 or over",
    "right_to_work": "right to work",
    "right_to_work_basis": "right to work through",
    "postcode": "postcode",
    "stores_chosen": "stores chosen",
    "commute_to": "commute",
    "own_vehicle": "own vehicle",
    "vehicle_type": "vehicle",
    "licence_held": "has a licence",
    "licence_class": "licence class",
    "licence_years_held": "years with licence",
    "insured_for_rider": "insurance",
    "availability": "availability",
    "preferred_schedule": "preferred schedule",
    "shift_grid": "days and shifts",
    "start_date": "start date",
    "experience_years": "years of experience",
    "experience_platforms": "delivery apps",
    "vehicle_in_own_name": "vehicle in their name",
    "hours_per_week": "hours a week",
    "keep_me": "keep for future openings",
    "booking": "call time",
    # Questions that aren't an answer of their own, but can still be asked twice.
    "commute_offer": "commute",
    "work_country": "country to work in",
    "store_choice_confirm": "store choice",
    "shift_grid_confirm": "days and shifts",
    "start_date_confirm": "start date",
    "confirm": "final check",
    "plan_to_fix.age": "when they turn 18",
    "plan_to_fix.right_to_work": "plan to get a work permit",
    "plan_to_fix.area": "plan to move closer",
    "plan_to_fix.vehicle": "plan to get a vehicle",
    "plan_to_fix.licence": "plan to get a licence",
    "plan_to_fix.insurance": "plan to get insurance",
    "plan_to_fix.start_date": "plan to start sooner",
}

FLAG_LABELS: dict[str, str] = {
    "right_to_work_not_sure": "Not sure: right to work",
    "insurance_not_sure": "Not sure: insurance",
    "message_blocked": "Message blocked, follow up",
    "system_stalled": "Reply got stuck, follow up",
    "message_not_read": "A message wasn't read, check the chat",
    "may_have_changed_an_answer": "May have changed an answer, check the chat",
    "named_other_country": "Named the other country, check the chat",
    "cost_limit_reached": "Cost limit reached",
    "answers_changed_after_outcome": "Changed their answers",
    "wrote_after_notice": "Wrote after the message",
    "asked_after_notice": "Asked about the decision",
    "uploads_done_failed": "Photos in but no reply sent, follow up",
    "no_free_call_time": "No free call time, arrange the call",
    "no_offered_time_fits": "No offered time suits them, arrange the call",
    "call_change_wanted": "Wants another call time, follow up",
}

# Flags about one field, stored as ``reasked:start_date``.
FIELD_FLAG_LABELS: dict[str, str] = {
    "reasked": "Asked twice",
    "failed_twice": "Unclear twice",
    "incomplete": "Missing",
}

# Stored values that don't read well with only the underscore taken out.
VALUE_LABELS: dict[str, str] = {
    "permit": "Work permit",
    "citizen": "Citizenship",
    "e_bike": "E-bike",
    "uber_eats": "Uber Eats",
    "just_eat": "Just Eat",
    "didi_food": "DiDi Food",
}


# The photos from the upload page.
DOCUMENT_LABELS: dict[str, str] = {
    "licence": "Driving licence",
    "work_permit": "Work permit",
    "insurance": "Insurance",
    "registration": "Vehicle registration",
    "dgt_proof": "DGT certificate",
}


def field_label(name: str) -> str:
    return FIELD_LABELS.get(name, name.replace("_", " ").replace(".", " "))


def flag_label(flag: str) -> str:
    """``reasked:start_date`` reads as "Asked twice: start date". A flag nobody has labelled yet
    still shows, as plain words."""
    if flag in FLAG_LABELS:
        return FLAG_LABELS[flag]
    kind, _, rest = flag.partition(":")
    if kind in FIELD_FLAG_LABELS:
        return f"{FIELD_FLAG_LABELS[kind]}: {field_label(rest)}"
    if kind == "commute_distance":  # commute_distance:<store id>:<km>; the card names the store
        return f"Long commute: {rest.rpartition(':')[2]} km"
    return ": ".join([humanise(kind), *(field_label(part) for part in rest.split(":") if part)])


def date_label(day: date | str | None) -> str:
    """``2027-01-22`` reads as "22 Jan 2027"."""
    if not day:
        return ""
    return (date.fromisoformat(day) if isinstance(day, str) else day).strftime("%d %b %Y")


def hours_label(wanted: dict[str, float | None]) -> str:
    low, high = wanted.get("min"), wanted.get("max")
    if low is None:
        return "As many as possible"
    if high is None:
        return f"{low:g} or more"
    return f"{low:g}" if low == high else f"{low:g} to {high:g}"


def value_label(value: object) -> str:
    if isinstance(value, list):
        return ", ".join(value_label(v) for v in value)
    if isinstance(value, float):
        return f"{value:g}"
    return VALUE_LABELS.get(str(value)) or humanise(value)


def detail_rows(fields: dict[str, Any], store_names: dict[str, str]) -> list[tuple[str, str]]:
    """The answers on a candidate's card as label and value, leaving out what we don't know."""
    rows: list[tuple[str, str]] = []
    for name, value in fields.items():
        if value in (None, "", []):
            continue
        if name == "commute_to":
            text = f"{value['name']}, {value['km']:g} km"
        elif name == "stores_chosen" and isinstance(value, list):
            text = ", ".join(store_names.get(str(store), str(store)) for store in value)
        elif name == "shift_grid":
            days = ((day, " and ".join(slots)) for day, slots in value.items() if slots)
            text = ", ".join(f"{humanise(day)} {slots}" for day, slots in days)
        elif name == "start_date":
            text = date_label(value)
        elif name == "hours_per_week":
            text = hours_label(value)
        elif name == "full_name":
            text = value
        else:
            text = value_label(value)
        label = field_label(name)
        rows.append((label[:1].upper() + label[1:], text))
    return rows


def answer_changes(before: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """What changed between two sets of answers, as "Licence: none, now B"."""
    old, new = _spoken_answers(before), _spoken_answers(now)
    return [f"{label}: {old[label]}, now {new[label]}" for label in new if old[label] != new[label]]


def _spoken_answers(answers: dict[str, Any]) -> dict[str, str]:
    """The answers an outcome rests on, a line each: whether they have a vehicle and which one
    read as a single answer, and so does a licence."""

    def plain(value: object) -> str:
        return value_label(value).lower() if value not in (None, "") else "not given"

    def owned(has: bool | None, which: str | None) -> str:
        if which:
            return which
        return "not given" if has is None else "yes, type not given" if has else "none"

    vehicle = answers.get("vehicle_type")
    licence, years = answers.get("licence_class"), answers.get("licence_years_held")
    held = f"{licence} for {years:g} years" if licence and years else licence
    return {
        "18 or over": plain(answers.get("age_18_plus")),
        "Right to work": plain(answers.get("right_to_work")),
        "Postcode": str(answers.get("postcode") or "not given"),
        "Vehicle": owned(answers.get("own_vehicle"), vehicle and plain(vehicle)),
        "Licence": owned(answers.get("licence_held"), held),
        "Insurance covers deliveries": plain(answers.get("insured_for_rider")),
        "Start date": date_label(answers.get("start_date")) or "not given",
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


def notice_label(notice: str, channel: str = WHATSAPP) -> str:
    if notice == "sent" and channel == WEB_CHAT:
        return "Sent in the web chat"
    return NOTICE_LABELS.get(notice, humanise(notice))


def sent_via_label(sent_via: str | None) -> str:
    return SENT_VIA_LABELS.get(sent_via or "", humanise(sent_via))


def local_time(moment: datetime | None, country: str, settings: Settings) -> str:
    """A time in the candidate's country, since that is the day they were talking about."""
    return _local(moment, country, settings).strftime("%d %b %Y, %H:%M %Z") if moment else ""


def chat_time(moment: datetime, country: str, settings: Settings) -> str:
    """The same, short enough to sit under a message."""
    return _local(moment, country, settings).strftime("%d %b, %H:%M")


def _local(moment: datetime, country: str, settings: Settings) -> datetime:
    # Ignored: the column is a plain str, and one that's no country just finds nothing.
    tz = settings.country_timezones.get(country)  # type: ignore[call-overload]
    return moment.astimezone(ZoneInfo(tz)) if tz else moment


def opted_out_label(moment: datetime | None, country: str, settings: Settings) -> str:
    """Such as "Asked us to stop, 29 Dec 2026", or no date when we don't have one."""
    when = local_time(moment, country, settings).partition(",")[0]
    return f"Asked us to stop, {when}" if when else "Asked us to stop"


def waiting_label(waited: timedelta) -> str:
    """How long a draft has waited, such as "3 h" or "2 days 4 h"."""
    hours = max(0, int(waited.total_seconds() // 3600))
    if hours == 0:
        return "under 1 h"
    days, rest = divmod(hours, 24)
    if days == 0:
        return f"{hours} h"
    return f"{days} day{'' if days == 1 else 's'}" + (f" {rest} h" if rest else "")


def offset_label(offset: timedelta) -> str:
    """The test clock offset as the banner shows it, such as "+25 h"."""
    hours = offset.total_seconds() / 3600
    return f"+{hours:g} h"
