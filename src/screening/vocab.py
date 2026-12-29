"""Language-neutral ids shared by the settings, the agent and storage.

Stored values are ids, never translated words, so a Spanish and an English conversation
compare the same (evals/scenarios/README.md, "Values the checks use").
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

Country = Literal["ES", "MX"]
Language = Literal["es", "en"]
VehicleType = Literal["car", "moped", "motorbike", "bicycle", "e_bike"]
LicenceClass = Literal["AM", "A1", "A2", "A", "B"]
YesNoUnsure = Literal["yes", "no", "not_sure"]
Availability = Literal["full_time", "part_time", "weekends"]
Schedule = Literal["morning", "afternoon", "evening", "flexible"]
Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
CheckMode = Literal["off", "shadow", "enforce"]
RightToWorkBasis = Literal["citizen", "permit"]
# What came with a message, told from its type alone: a file is never opened. "document" is a
# photo or a PDF; "other" is a sticker, a video or a file whose type we weren't given.
MediaKind = Literal["voice", "document", "other"]
Attachment = Literal["pin"] | MediaKind
# The documents the upload page can ask for (docs/decisions/licence-upload-before-recruiter.md).
DocumentKind = Literal["licence", "work_permit", "insurance", "registration", "dgt_proof"]

# Meta's category for a template about something the person already started. Priced in
# ``template_cost_usd``.
UTILITY = "utility"

# How a candidate talks to us, stored on them: every message to them goes the same way.
WHATSAPP = "whatsapp"
WEB_CHAT = "web"

WEEKDAYS: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class Status(StrEnum):
    """The five statuses (docs/decisions/outcomes-and-statuses.md)."""

    IN_PROGRESS = "in_progress"
    QUALIFIED = "qualified"
    VERIFIED = "verified"
    NOT_NOW = "not_now"
    NOT_ELIGIBLE = "not_eligible"


class Reason(StrEnum):
    """Why a candidate is not now or not eligible. Listed in journey order, which also
    decides the main reason when several gates fail at once."""

    UNDER_AGE = "under_age"
    NO_RIGHT_TO_WORK = "no_right_to_work"
    OUTSIDE_AREA = "outside_area"
    NO_VEHICLE = "no_vehicle"
    BICYCLE_ONLY = "bicycle_only"
    NO_LICENCE = "no_licence"
    LICENCE_MISMATCH = "licence_mismatch"
    NOT_INSURED = "not_insured"
    START_DATE_TOO_FAR = "start_date_too_far"
    INCOMPLETE_ANSWERS = "incomplete_answers"  # a gate question they never answered clearly
