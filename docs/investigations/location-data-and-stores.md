---
title: Location data and synthetic stores
question: What open data turns a postcode, neighbourhood or pin into a point, what can WhatsApp send and show, and where do the demo stores go?
date: 2026-12-27
strength: Strong
status: desk done
feeds_decisions: [../decisions/store-matching-by-distance.md]
supersedes: none
superseded_by: none
---
# Location data and synthetic stores

## At a glance
- **Question:** how do we turn what the candidate sends into a point, offline, and where do the demo stores sit?
- **Answer:** GeoNames postcode centroids (CC BY 4.0) for both cities, a small hand table for Madrid barrio names, no online geocoder. 16 synthetic stores at real neighbourhoods.
- **Changed in the build:** lookup data and store table for [store matching](../decisions/store-matching-by-distance.md).
- **Confidence:** Strong. The research agent downloaded and profiled the GeoNames files itself on 2026-12-27.
- **Open on site:** the real store list and delivery areas.

## Conclusions
- **GeoNames covers both cities** (Strong, [readme](https://download.geonames.org/export/zip/readme.txt)). Madrid 280xx: 63 codes, but every place name is just "Madrid". CDMX: 1,395 codes, one row per colonia, all 16 alcaldías, some points estimated and a few wrong. Estado de México codes (5xxxx) are under state "México".
- **Official sources are worse for this.** Spain's postcode geometry is view-only and can't be downloaded ([BOE-A-2023-11522](https://www.boe.es/boe/dias/2023/05/15/pdfs/BOE-A-2023-11522.pdf)). Mexico's SEPOMEX catalogue has no coordinates and limits redistribution (Moderate, [sepomex-zip-codes](https://github.com/redrbrt/sepomex-zip-codes)).
- **Nominatim** is allowed for light use but adds a network dependency and sends candidate text to a third party (Strong, [policy](https://operations.osmfoundation.org/policies/nominatim/)). Not used.
- **Pin to postcode by nearest centroid** is fine for a demo; it can be wrong near borders (Moderate).
- **WhatsApp** (Strong, Meta docs): a location message carries latitude, longitude, name and address ([webhook](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/location.md)); a location request message shows a "send location" button ([ref](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/location-request-messages.md)); list messages are single select, 10 rows max ([ref](https://developers.facebook.com/docs/whatsapp/cloud-api/messages/interactive-list-messages)); reply buttons max 3 ([ref](https://developers.facebook.com/docs/whatsapp/cloud-api/messages/interactive-reply-buttons-messages)); multi-select needs WhatsApp Flows ([ref](https://developers.facebook.com/docs/whatsapp/flows/reference/components)).
- **Later finding:** Twilio has no location request content type, so the button isn't available in our build. The agent asks in text and reads the pin the candidate shares by hand ([Twilio sandbox](twilio-sandbox-limits.md)).

## Flow
```
input ──┬─ postcode ─────────► GeoNames lookup ──────────► postcode + centroid
        ├─ name ─┬─ CDMX: fuzzy match colonia in GeoNames ─► postcode
        │        └─ Madrid: hand table distrito or barrio ─► postcode
        └─ pin ──► nearest GeoNames centroid ─► postcode (pin dropped)
postcode centroid ──► haversine to each store ──► stores within max km
```

## Synthetic stores (made up, at real places)
Coordinates are GeoNames centroids for the postcode (accuracy code in brackets), approximate neighbourhood centres, not addresses.

| Store | Neighbourhood | City | Postcode | Lat | Lon |
|---|---|---|---|---|---|
| Sazón Centro | Sol, Centro | Madrid | 28013 | 40.4187 | -3.7076 (4) |
| Sazón Chamberí | Chamberí | Madrid | 28010 | 40.4329 | -3.6980 (4) |
| Sazón Salamanca | Recoletos, Salamanca | Madrid | 28001 | 40.4255 | -3.6834 (4) |
| Sazón Retiro | Ibiza, Retiro | Madrid | 28009 | 40.4207 | -3.6747 (4) |
| Sazón Tetuán | Cuatro Caminos, Tetuán | Madrid | 28020 | 40.4551 | -3.6983 (4) |
| Sazón Carabanchel | Carabanchel | Madrid | 28025 | 40.3832 | -3.7369 (4) |
| Sazón Vallecas | Puente de Vallecas | Madrid | 28038 | 40.3971 | -3.6580 (4) |
| Sazón Alcobendas | Alcobendas centro | Alcobendas (Madrid region) | 28100 | 40.5447 | -3.6406 (4) |
| Sazón Roma Norte | Roma Norte, Cuauhtémoc | CDMX | 06700 | 19.4181 | -99.1634 (4) |
| Sazón Del Valle | Del Valle Centro, Benito Juárez | CDMX | 03100 | 19.3831 | -99.1743 (3) |
| Sazón Coyoacán | Villa Coyoacán, Coyoacán | CDMX | 04000 | 19.3400 | -99.1617 (4) |
| Sazón Polanco | Polanco V Sección, Miguel Hidalgo | CDMX | 11560 | 19.4343 | -99.1933 (1) |
| Sazón Iztapalapa | San Pablo, Iztapalapa | CDMX | 09000 | 19.3584 | -99.0890 (4) |
| Sazón Lindavista | Lindavista, Gustavo A. Madero | CDMX | 07300 | 19.5039 | -99.1325 (4) |
| Sazón Azcapotzalco | Centro de Azcapotzalco | CDMX | 02000 | 19.4815 | -99.1862 (4) |
| Sazón Satélite | Ciudad Satélite, Naucalpan | Naucalpan (Edomex) | 53100 | 19.5079 | -99.2378 (4) |

## Assumptions
- **Assumption:** GeoNames accuracy and nearest-centroid error are fine for a demo. Why: synthetic stores anyway. Check: real store addresses and delivery areas in production.
- **Assumption:** a postcode plus centroid is still personal data. Why: it locates a person roughly. Check: DPO sets retention with the rest of the record.

## Sources
All accessed 2026-12-27.
- [GeoNames postal readme](https://download.geonames.org/export/zip/readme.txt): licence CC BY 4.0, fields, accuracy scale.
- [GeoNames ES.zip](https://download.geonames.org/export/zip/ES.zip), [MX.zip](https://download.geonames.org/export/zip/MX.zip): profiled locally; source of all store coordinates.
- [datos.gob.es postcode map request](https://datos.gob.es/es/solicitud-de-datos/cartografia-digital-de-codigos-postales): CartoCiudad postcodes view-only.
- [BOE-A-2023-11522](https://www.boe.es/boe/dias/2023/05/15/pdfs/BOE-A-2023-11522.pdf): no download of postcode spatial data.
- [Madrid barrios dataset](https://datos.gob.es/es/catalogo/l01280796-barrios-municipales-de-madrid1): 131 barrios, licence not stated.
- [sepomex-zip-codes](https://github.com/redrbrt/sepomex-zip-codes): SEPOMEX fields and terms.
- [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/): rate limit, caching, attribution.
- [Meta location webhook](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/location.md), [location request](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/location-request-messages.md), [list messages](https://developers.facebook.com/docs/whatsapp/cloud-api/messages/interactive-list-messages), [reply buttons](https://developers.facebook.com/docs/whatsapp/cloud-api/messages/interactive-reply-buttons-messages), [Flows components](https://developers.facebook.com/docs/whatsapp/flows/reference/components).
