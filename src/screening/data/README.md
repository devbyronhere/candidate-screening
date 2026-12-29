# Location lookup data

Offline data for turning a postcode, a neighbourhood name or a location pin into a point, so
nothing the candidate types goes to a third-party geocoder
([store matching](../../../docs/decisions/store-matching-by-distance.md),
[location data](../../../docs/investigations/location-data-and-stores.md)).

| File | What it holds | Source |
|---|---|---|
| `postcodes.tsv` | Postcode centroids for the Madrid region (28xxx), Mexico City (state 09) and Estado de México (state 15): country, postcode, place, area, lat, lon, accuracy (1 estimated to 6 exact) | [GeoNames postal codes](https://download.geonames.org/export/zip/), downloaded 2026-12-28, trimmed to the two metro areas |
| `madrid_places.tsv` | Madrid district and barrio names to a postcode, since GeoNames names every Madrid postcode just "Madrid" | Hand table, Assumption: one representative postcode per name, good enough for synthetic stores |
| `mexico_city_places.tsv` | Mexico City areas people name that GeoNames only has in parts ("Polanco" is five sections) or gives to a small colonia far away ("Del Valle"). It starts with each store's own area and wins over the colonia names | Hand table, Assumption: one representative postcode per name |
| `cities_without_stores.tsv` | Bigger Spanish and Mexican cities where we have no store, one postcode and point each, so someone there is out of reach rather than not understood. Every Spanish province but Madrid has a row, which places any postcode by its first two digits | Hand table, Assumption: points are approximate, good to a few km |
| `city_names.tsv` | The two cities and countries by name. Too wide to match a store, but enough to tell which country the candidate is in, so the agent switches country and still asks for a postcode or neighbourhood | Hand table |

**Credit:** postcode data © GeoNames, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

To refresh `postcodes.tsv`: download `ES.zip` and `MX.zip`, keep Spanish rows whose postcode starts with `28` and Mexican rows whose admin1 code is `09` or `15`, and keep the columns country, postcode, place name, admin2 or admin3 name, latitude, longitude and accuracy.
