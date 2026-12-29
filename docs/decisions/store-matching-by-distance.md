---
title: Match candidates to stores by straight-line distance
status: agreed
date: 2026-12-27
basis: Evidence + Judgment + Assumption
backed_by: [../investigations/service-areas.md, ../investigations/comparable-chains-rider-ops.md, ../investigations/location-data-and-stores.md]
settings: [max_distance_km_by_vehicle, max_stores_shown, location_pin_allowed, offer_commute_when_none_nearby]
---
# Match candidates to stores by straight-line distance

## At a glance
- **Decision:** the candidate sends a neighbourhood, a postcode or a location pin. We show every store within a max straight-line distance for their vehicle, and they can work at all of them or pick some. If none are close, we ask whether they'd commute to the nearest one.
- **Why:** a chain with its own riders hires per store, so the store is the zone. Postcodes and pins need no zone names.
- **Basis:** Evidence for how chains hire, Judgment for the flow, Assumption for the distance defaults.
- **What would change it:** Grupo Sazón having fixed delivery zones, or hiring per city rather than per store.

## Decision
1. **Ask in text:** "Where do you want to work from? Send a neighbourhood, a postcode, or share your location (tap the clip icon, then Location)." The agent reads the pin when it arrives. Twilio has no location request button, but inbound pins work ([Twilio sandbox](../investigations/twilio-sandbox-limits.md)).
2. **Turn it into a point:** neighbourhood or postcode from a lookup table, pin as sent. Then convert the pin to the nearest postcode and **drop the coordinates**. Only the postcode and the matched stores are stored.
3. **Match:** straight-line (haversine) distance to every store. No travel time estimate.
4. **Show every store within `max_distance_km_by_vehicle`,** nearest first, with the distance. `max_stores_shown` defaults to no limit.
5. **Default is all of them.** The stores go in a numbered text message with two reply buttons, "All of them" and "Let me choose". "Let me choose" asks for the numbers in a typed reply ("1, 3 and 5"), which the agent reads back to confirm. WhatsApp lists only allow one choice, so a list can't do this.
   ```
   There are 6 Sazón stores near you:
   1. Sazón Centro, 1.2 km
   2. Sazón Chamberí, 2.4 km
   ...
   Happy to work at any of them?
   [All of them]  [Let me choose]
   ```
6. **None within reach** (`offer_commute_when_none_nearby`, on): "There's no store within 8 km of you. The nearest is Sazón Coyoacán, 14 km away. Would you be willing to work from there?" Yes means matched, with the distance flagged for the recruiter. No means not now, reason "outside area". **A city with no store counts too** (29 Dec, build default, Byron to review): Barcelona, Seville or 08500 is a clear answer, so they get this question instead of being asked again. `cities_without_stores.tsv` holds the bigger cities of both countries, and the first two digits of a Spanish postcode give its province. **No distance limit on this question** (agreed 29 Dec 2026 by Byron): we ask however far the nearest store is. They might relocate for the job, or have family near the store to stay with, and we can't know.
7. **Stores are synthetic** for the demo: Grupo Sazón is fictional, so 16 stores sit at real neighbourhoods with real postcodes (8 Madrid area, 8 Mexico City area), clearly labelled as made up. Table in [location data and stores](../investigations/location-data-and-stores.md).
8. **Lookup data:** GeoNames postcode centroids (CC BY 4.0), trimmed to the two metro areas and shipped in the repo. Mexico colonia names come from the same file; Madrid barrio names need a small hand table, and so do the Mexico City areas people name that aren't one colonia, like "Roma Norte" or "Coyoacán" (added 29 Dec). No online geocoder, so nothing the candidate types goes to a third party.
9. **Always work from the postcode centroid,** even after a pin, so every path is the same and testable.
10. The store list goes in a plain text message, so there's no 10-row limit.
11. **Production note:** if the production sender can send Meta's location request message, a "send location" button would make the pin one tap. Not available through Twilio today, so the build asks in text.

## Settings
| Setting | Default | Basis |
|---|---|---|
| `max_distance_km_by_vehicle` | Moped 10, motorbike 10, car 12, e-bike 4, bicycle 4 km. Sized so the commute doesn't eat a 3 to 4 h shift ([comparable chains](../investigations/comparable-chains-rider-ops.md)); no source gives a figure | Assumption |
| `max_stores_shown` | No limit | Judgment |
| `location_pin_allowed` | On | Judgment |
| `offer_commute_when_none_nearby` | On | Judgment |

## Options considered
| Option | Pros | Cons |
|---|---|---|
| Postcode, neighbourhood or pin, matched to stores (chosen) | Maps straight to a store opening, no zone names, little data kept | Needs a postcode and neighbourhood table |
| City only | Simplest | Too coarse in Madrid and Mexico City, which crosses into Estado de México |
| Named zones | Familiar to marketplace riders | Confusing near borders, lists to maintain |
| Radius from home | Simple maths | Keeps the home location, weak on privacy |

For the commute question (29 Dec):

| Option | Pros | Cons |
|---|---|---|
| Ask however far the nearest store is (chosen) | Nobody willing to move is turned away | Someone 500 km away gets a question that may sound odd |
| Don't ask past 50 km | Skips that question | Guesses for them, and loses people who'd relocate |

## What would change it
- Real store delivery areas from the client: match on those instead of distance.
- Riders hired per city or hub: ask for the city only.
