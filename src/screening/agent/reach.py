"""Which stores a candidate can work at, given where they are and what they ride.

Location comes before the vehicle question (docs/decisions/vehicle-supply-per-store.md), so the
first list uses the largest limit among the vehicles allowed. Once the vehicle is known the list
narrows to the real limit, and without an own vehicle only stores that supply one count, within
``supplied_vehicle_max_distance_km``. The scenario files place candidates so the first list and
the narrowed one agree whenever the list is shown before the vehicle (evals/scenarios/README.md).
"""

from __future__ import annotations

from screening.agent.geo import Gazetteer, StoreDistance, store_distances
from screening.agent.rules import vehicle_allowed
from screening.agent.state import CandidateState
from screening.settings import Settings
from screening.vocab import VehicleType

MOTOR_VEHICLES: frozenset[VehicleType] = frozenset({"car", "moped", "motorbike"})


def uses_own_vehicle(state: CandidateState, settings: Settings) -> bool:
    """True when the candidate will ride their own vehicle: a motor vehicle, or a bicycle when
    ``bicycles_allowed`` is on. Otherwise they can only work with a store-supplied one."""
    f = state.fields
    return bool(
        f.own_vehicle
        and f.vehicle_type is not None
        and (f.vehicle_type in MOTOR_VEHICLES or vehicle_allowed(f.vehicle_type, settings))
    )


def all_distances(state: CandidateState, settings: Settings) -> list[StoreDistance]:
    postcode = state.fields.postcode
    if postcode is None:
        return []
    place = Gazetteer.default().by_postcode(postcode, state.country)
    if place is None:
        return []
    return store_distances(place, settings.stores)


def _limit_before_vehicle(settings: Settings) -> float:
    allowed = [v for v in settings.max_distance_km_by_vehicle if vehicle_allowed(v, settings)]
    own = max(settings.max_distance_km_by_vehicle[v] for v in allowed)
    return max(own, settings.supplied_vehicle_max_distance_km)


def compute_reach(state: CandidateState, settings: Settings) -> list[StoreDistance]:
    distances = all_distances(state, settings)
    f = state.fields
    supplied_limit = settings.supplied_vehicle_max_distance_km
    supplied = [d for d in distances if d.vehicle_supplied and d.km <= supplied_limit]
    if f.own_vehicle is None or (f.own_vehicle and f.vehicle_type is None):
        limit = _limit_before_vehicle(settings)
        reach = [d for d in distances if d.km <= limit]
    elif uses_own_vehicle(state, settings):
        assert f.vehicle_type is not None
        limit = settings.max_distance_km_by_vehicle[f.vehicle_type]
        reach = [d for d in distances if d.km <= limit or d in supplied]
    else:
        reach = supplied
    if settings.max_stores_shown is not None:
        reach = reach[: settings.max_stores_shown]
    return reach


def in_area(state: CandidateState, settings: Settings) -> bool:
    """Whether any store is close enough to where they live, whatever they ride.

    Kept apart from ``stores_in_reach`` on purpose: someone with no vehicle near only
    non-supplied stores is inside the area but has no vehicle. That's a vehicle gate fail, not
    a reason to offer a commute.
    """
    if uses_own_vehicle(state, settings):
        assert state.fields.vehicle_type is not None
        limit = settings.max_distance_km_by_vehicle[state.fields.vehicle_type]
    else:
        limit = _limit_before_vehicle(settings)
    return any(d.km <= limit for d in all_distances(state, settings))


def nearest_store(state: CandidateState, settings: Settings) -> StoreDistance | None:
    distances = all_distances(state, settings)
    return distances[0] if distances else None


def refresh_reach(state: CandidateState, settings: Settings) -> None:
    """Recompute stores in reach and keep a chosen list inside it."""
    reach = compute_reach(state, settings)
    state.fields.stores_in_reach = reach
    chosen = state.fields.stores_chosen
    if isinstance(chosen, list):
        ids = {d.store_id for d in reach}
        kept = [c for c in chosen if c in ids]
        state.fields.stores_chosen = kept or None
