"""Turn a postcode, place name or location pin into a postcode, then find stores in reach.

Offline only: GeoNames centroids plus a small Madrid name table, so nothing the candidate types
goes to a third party. A pin is converted to the nearest postcode and the coordinates are
dropped; every path works from the postcode centroid, so all of them behave the same
(docs/decisions/store-matching-by-distance.md).
"""

from __future__ import annotations

import csv
import difflib
import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from importlib import resources

from pydantic import BaseModel, ConfigDict

from screening.settings import StoreConfig
from screening.vocab import Country

_POSTCODE_RE = re.compile(r"(?<!\d)(\d{5})(?!\d)")
_EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class Place:
    country: Country
    postcode: str
    lat: float
    lon: float


class StoreDistance(BaseModel):
    model_config = ConfigDict(frozen=True)

    store_id: str
    name: str
    km: float
    vehicle_supplied: bool


@dataclass(frozen=True)
class LocationLookup:
    """The result of reading a location. ``place`` is None when it couldn't be pinned down;
    ``ambiguous`` is True when a name matched several distinct postcodes. ``country`` is set when
    they named only the city or country: too wide for a store, but it says where they are."""

    place: Place | None
    ambiguous: bool = False
    country: Country | None = None


def _normalise(text: str) -> str:
    stripped = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9 ]+", " ", stripped.lower()).strip()


class Gazetteer:
    """Postcode centroids and place names for the two metro areas."""

    def __init__(
        self,
        rows: list[Place],
        names: dict[str, set[tuple[Country, str]]],
        cities: dict[str, Country],
    ) -> None:
        by_code: dict[tuple[Country, str], Place] = {}
        for row in rows:
            # GeoNames repeats a postcode once per place; the centroid is the same, keep the first.
            by_code.setdefault((row.country, row.postcode), row)
        self._by_code = by_code
        self._cities = cities
        # A colonia called "Ciudad de México" must never catch someone who just named the city.
        self._names = {name: hits for name, hits in names.items() if name not in cities}

    @classmethod
    @cache
    def default(cls) -> Gazetteer:
        rows: list[Place] = []
        names: dict[str, set[tuple[Country, str]]] = defaultdict(set)
        data = resources.files("screening.data")
        with data.joinpath("postcodes.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                country: Country = "ES" if rec["country"] == "ES" else "MX"
                rows.append(Place(country, rec["postcode"], float(rec["lat"]), float(rec["lon"])))
                if country == "MX":
                    # Mexico has one row per colonia, so colonia names are useful.
                    # Madrid rows are all named "Madrid", so its names come from the hand table.
                    names[_normalise(rec["place"])].add((country, rec["postcode"]))
        with data.joinpath("madrid_places.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                names[_normalise(rec["name"])].add(("ES", rec["postcode"]))
        cities: dict[str, Country] = {}
        with data.joinpath("city_names.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                cities[_normalise(rec["name"])] = "ES" if rec["country"] == "ES" else "MX"
        return cls(rows, dict(names), cities)

    def by_postcode(self, postcode: str, country: Country | None = None) -> Place | None:
        if country is not None:
            return self._by_code.get((country, postcode))
        matches = [p for (c, code), p in self._by_code.items() if code == postcode]
        return matches[0] if len(matches) == 1 else None

    def lookup(
        self, text: str, country_hint: Country | None = None, *, fuzzy_cutoff: float
    ) -> LocationLookup:
        """Read free text: a postcode anywhere in it wins, otherwise a place name.
        ``fuzzy_cutoff`` is how alike a misspelt name must be, 1 being identical."""
        for code in _POSTCODE_RE.findall(text):
            place = self.by_postcode(code, country_hint) or self.by_postcode(code)
            if place is not None:
                return LocationLookup(place)
        key = _normalise(text)
        if not key:
            return LocationLookup(None)
        if key in self._cities:
            return LocationLookup(None, country=self._cities[key])
        hits = self._names.get(key)
        if hits is None:
            close = difflib.get_close_matches(key, self._names.keys(), n=1, cutoff=fuzzy_cutoff)
            hits = self._names[close[0]] if close else None
        if hits is None:
            # A known name inside a longer sentence ("vivo en Roma Norte"): longest name wins.
            padded = f" {key} "
            contained = [n for n in self._names if len(n) >= 4 and f" {n} " in padded]
            hits = self._names[max(contained, key=len)] if contained else None
        if not hits:
            # "Vivo en Madrid": the city inside a sentence, when it names only one country.
            named: list[Country] = [c for n, c in self._cities.items() if f" {n} " in f" {key} "]
            return LocationLookup(None, country=named[0] if len(set(named)) == 1 else None)
        if country_hint is not None and any(c == country_hint for c, _ in hits):
            hits = {h for h in hits if h[0] == country_hint}
        if len(hits) > 1:
            return LocationLookup(None, ambiguous=True)
        country, code = next(iter(hits))
        return LocationLookup(self._by_code[(country, code)])

    def nearest(self, lat: float, lon: float) -> Place:
        """Nearest postcode centroid to a pin. The pin itself is never stored."""
        return min(self._by_code.values(), key=lambda p: haversine_km(lat, lon, p.lat, p.lon))


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def store_distances(place: Place, stores: tuple[StoreConfig, ...]) -> list[StoreDistance]:
    """Every open store, nearest first, distance rounded to 0.1 km."""
    result = [
        StoreDistance(
            store_id=s.id,
            name=s.name,
            km=round(haversine_km(place.lat, place.lon, s.lat, s.lon), 1),
            vehicle_supplied=s.vehicle_supplied,
        )
        for s in stores
        if s.open
    ]
    return sorted(result, key=lambda d: (d.km, d.name))
