"""Small, deterministic rules: country from the phone number, who uploads a work permit, licence
against vehicle.

Each is a pure function of the settings, so it is easy to unit test and the tables stay in
config (docs/decisions/country-from-phone-number.md, docs/decisions/right-to-work-and-age.md,
docs/decisions/licence-gate-by-vehicle.md).
"""

from __future__ import annotations

import re

from screening.agent.state import CandidateState
from screening.settings import Settings
from screening.vocab import Country, LicenceClass, VehicleType


def country_from_phone(phone: str, settings: Settings) -> Country:
    """Longest matching prefix wins; anything unmapped uses ``default_country``."""
    if not settings.country_from_phone_prefix:
        return settings.default_country
    digits = re.sub(r"\D", "", phone.removeprefix("whatsapp:"))
    for length in range(min(4, len(digits)), 0, -1):
        country = settings.prefix_country_map.get(digits[:length])
        if country is not None:
            return country
    return settings.default_country


def work_permit_upload_required(state: CandidateState, settings: Settings) -> bool | None:
    """Whether they upload proof of work authorisation: non-citizens, in the countries that ask
    for it. None until we know which they are, unless they've only told us a nationality that needs
    one. "Not sure" isn't asked, since they may have nothing to photograph: a flag sends them to a
    recruiter."""
    if not settings.require_work_permit_upload[state.country]:
        return False
    if state.fields.right_to_work == "not_sure":
        return False
    basis = state.fields.right_to_work_basis
    if basis is None:
        return True if state.progress.other_nationality_said else None
    return basis == "permit"


def licence_covers(
    country: Country,
    vehicle: VehicleType,
    licence: LicenceClass | None,
    years_held: float | None,
    settings: Settings,
) -> bool | None:
    """Whether a licence covers the vehicle. None means we still need the years held.

    The one conditional case: in Spain a B licence covers a 125cc motorbike only once held
    for ``b_with_years`` years.
    """
    rule = settings.licence_rules[country][vehicle]
    if rule.none_needed:
        return True
    if licence is None:
        return False
    if licence in rule.classes:
        return True
    if licence == "B" and rule.b_with_years is not None:
        if years_held is None:
            return None
        return years_held >= rule.b_with_years
    return False


def needs_years_held(
    country: Country, vehicle: VehicleType, licence: LicenceClass | None, settings: Settings
) -> bool:
    rule = settings.licence_rules[country][vehicle]
    return licence == "B" and licence not in rule.classes and rule.b_with_years is not None


def vehicle_allowed(vehicle: VehicleType, settings: Settings) -> bool:
    return settings.bicycles_allowed or vehicle not in ("bicycle", "e_bike")
