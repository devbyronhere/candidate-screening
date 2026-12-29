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
from dataclasses import dataclass, replace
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
    they named only the city or country: too wide for a store, but it says where they are.
    ``other_country`` is True when we only know the name or postcode in the other country. The two
    share both ("La Paz", 08020), so that's a reason to ask, not to move them."""

    place: Place | None
    ambiguous: bool = False
    country: Country | None = None
    other_country: bool = False


# How addresses are shortened in Mexico and Spain: "Roma Nte" is Roma Norte.
_ABBREVIATIONS = {
    "nte": "norte", "pte": "poniente", "ote": "oriente", "cd": "ciudad", "sta": "santa",
    "sto": "santo", "col": "colonia", "bo": "barrio",
}  # fmt: skip


def _normalise(text: str) -> str:
    stripped = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    words = re.sub(r"[^a-z0-9 ]+", " ", stripped.lower()).split()
    return " ".join(_ABBREVIATIONS.get(word, word) for word in words)


class Gazetteer:
    """Postcode centroids and place names for the two metro areas."""

    def __init__(
        self,
        rows: list[Place],
        names: dict[str, set[tuple[Country, str]]],
        cities: dict[str, Country],
        store_cities: set[str],
        far_cities: dict[tuple[Country, str], Place],
    ) -> None:
        by_code: dict[tuple[Country, str], Place] = {}
        for row in rows:
            # GeoNames repeats a postcode once per place; the centroid is the same, keep the first.
            by_code.setdefault((row.country, row.postcode), row)
        self._by_code = by_code
        self._cities = cities
        self._store_cities = store_cities
        # Cities with no store: knowing where they are is what tells us they're out of reach.
        self._far_cities = far_cities
        self._far_by_code: dict[tuple[Country, str], Place] = {}
        self._provinces: dict[str, Place] = {}  # the first two digits of a Spanish postcode
        for place in far_cities.values():
            self._far_by_code.setdefault((place.country, place.postcode), place)
            if place.country == "ES":
                self._provinces.setdefault(place.postcode[:2], place)
        # A colonia called "Ciudad de México" must never catch someone who just named the city.
        self._names = {name: hits for name, hits in names.items() if name not in cities}
        self._names_in: dict[Country | None, list[str]] = {
            None: list(self._names),
            "ES": [n for n, hits in self._names.items() if any(c == "ES" for c, _ in hits)],
            "MX": [n for n, hits in self._names.items() if any(c == "MX" for c, _ in hits)],
        }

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
        with data.joinpath("mexico_city_places.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                # What people mean by "Del Valle" beats a colonia of that name 30 km away.
                name = _normalise(rec["name"])
                names[name] = {h for h in names[name] if h[0] != "MX"}
                names[name].add(("MX", rec["postcode"]))
        cities: dict[str, Country] = {}
        store_cities: set[str] = set()
        with data.joinpath("city_names.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                name = _normalise(rec["name"])
                cities[name] = "ES" if rec["country"] == "ES" else "MX"
                if rec["kind"] == "city":
                    store_cities.add(name)
        far: dict[tuple[Country, str], Place] = {}
        with data.joinpath("cities_without_stores.tsv").open(encoding="utf-8") as fh:
            for rec in csv.DictReader(fh, delimiter="\t"):
                country = "ES" if rec["country"] == "ES" else "MX"
                far[(country, _normalise(rec["name"]))] = Place(
                    country, rec["postcode"], float(rec["lat"]), float(rec["lon"])
                )
        return cls(rows, dict(names), cities, store_cities, far)

    def by_postcode(self, postcode: str, country: Country | None = None) -> Place | None:
        """A postcode we hold. With the country known, one in a province or city with no store
        gives that city's spot: close enough to say it's out of reach."""
        if country is not None:
            place = self._by_code.get((country, postcode))
            place = place or self._far_by_code.get((country, postcode))
            if place is None and country == "ES":
                province = self._provinces.get(postcode[:2])
                place = replace(province, postcode=postcode) if province else None
            return place
        matches = [p for (c, code), p in self._by_code.items() if code == postcode]
        return matches[0] if len(matches) == 1 else None

    def lookup(
        self, text: str, country_hint: Country | None = None, *, fuzzy_cutoff: float
    ) -> LocationLookup:
        """Read free text: a postcode anywhere in it wins, otherwise a place name.
        ``fuzzy_cutoff`` is how alike a misspelt name must be, 1 being identical.

        Only a city or country they name moves them to the other country. A name or postcode we
        only know there comes back as ``other_country``, with no place."""
        key = _normalise(text)
        if not key:
            return LocationLookup(None)
        if key in self._cities:
            return LocationLookup(None, country=self._cities[key])
        said = self._country_named(key, country_hint)
        country = said or country_hint
        codes = _POSTCODE_RE.findall(text)
        if codes and said is None and self._city_abroad(text, country):
            return LocationLookup(None, other_country=True)
        for code in codes:
            place = self.by_postcode(code, country)
            if place is not None:
                return LocationLookup(place)
        far = self._far_city(text, key, country, fuzzy_cutoff)
        if far is not None:
            # "Puebla" is a colonia here as well as a city, so that one gets asked.
            colonia = country == "MX" and key in self._names_in["MX"]
            return LocationLookup(None, ambiguous=True) if colonia else LocationLookup(far)
        hits = self._find(key, country, fuzzy_cutoff)
        if not hits:
            other: Country = "MX" if country == "ES" else "ES"
            elsewhere = country is not None and (
                any(self.by_postcode(code) for code in codes)
                or bool(self._find(key, None, fuzzy_cutoff))
                or self._far_city(text, key, other, fuzzy_cutoff) is not None
            )
            return LocationLookup(None, country=said, other_country=elsewhere and said is None)
        if len(hits) > 1:
            return LocationLookup(None, ambiguous=True, country=said)
        return LocationLookup(self._by_code[next(iter(hits))])

    def _far_city(
        self, text: str, key: str, country: Country | None, cutoff: float
    ) -> Place | None:
        """The city with no store they name: on its own, first in "Zapopan, Jalisco", or inside a
        sentence. In a sentence a place we have a store near wins ("calle Toledo, Malasaña", "soy
        de Sevilla pero vivo en Madrid"), and so does a Madrid barrio named like a city."""
        if country is None:
            return None
        in_country = {name: p for (c, name), p in self._far_cities.items() if c == country}
        if country == "ES" and key in self._names_in["ES"]:
            return None
        for name in (key, _normalise(text.split(",")[0])):
            if name in in_country:
                return in_country[name]
        padded = f" {key} "
        near = any(f" {name} " in padded for name in self._store_cities)
        if near or self._contained(key, country):
            return None
        said = [name for name in in_country if f" {name} " in padded]
        if said:
            return in_country[max(said, key=len)]
        if difflib.get_close_matches(key, self._names_in[country], n=1, cutoff=cutoff):
            return None
        close = difflib.get_close_matches(key, in_country, n=1, cutoff=cutoff)
        return in_country[close[0]] if close else None

    def _city_abroad(self, text: str, country: Country | None) -> bool:
        """Whether a city that only the other country has stands beside the postcode, as in
        "Barcelona 08020". The same five digits can be a real postcode in both countries, so the
        city says which one is meant. "Calle Barcelona 12, 08020" is a street, not the city."""
        if country is None:
            return False
        other: Country = "MX" if country == "ES" else "ES"
        parts = {_normalise(part) for part in _POSTCODE_RE.sub(" ", text).split(",")}
        return any(
            (other, name) in self._far_cities
            and (country, name) not in self._far_cities
            and name not in self._names_in[country]
            for name in parts
        )

    def _country_named(self, key: str, hint: Country | None) -> Country | None:
        """The country of the city they name inside a sentence ("vivo en Madrid"), when it's only
        one. "Vivo en la Nueva España" is a colonia, not Spain, so names we know come out first."""
        padded = f" {key} "
        own = self._contained(key, hint) if hint is not None else None
        if own is not None:
            padded = padded.replace(f" {own} ", " ")
        named: set[Country] = {c for n, c in self._cities.items() if f" {n} " in padded}
        return named.pop() if len(named) == 1 else None

    def _find(self, key: str, country: Country | None, cutoff: float) -> set[tuple[Country, str]]:
        """Every postcode a place name could mean, in one country, or in either with None."""
        names = self._names_in[country]
        name: str | None = key if key in names else None
        if name is None:
            close = difflib.get_close_matches(key, names, n=1, cutoff=cutoff)
            name = close[0] if close else self._contained(key, country)
        if name is None:
            return set()
        return {h for h in self._names[name] if country is None or h[0] == country}

    def _contained(self, key: str, country: Country | None) -> str | None:
        """A known name inside a longer sentence ("vivo en Roma Norte"): longest name wins."""
        padded = f" {key} "
        found = [n for n in self._names_in[country] if len(n) >= 4 and f" {n} " in padded]
        return max(found, key=len) if found else None

    def nearest(self, lat: float, lon: float) -> Place:
        """Nearest postcode centroid to a pin. The pin itself is never stored."""
        places = [*self._by_code.values(), *self._far_by_code.values()]
        return min(places, key=lambda p: haversine_km(lat, lon, p.lat, p.lon))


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
