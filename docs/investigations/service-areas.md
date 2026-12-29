---
title: Service areas, where a rider can work
question: How should a candidate tell us where they can work, and how do we check it against Grupo Sazón's 45 restaurants?
date: 2026-12-27
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/store-matching-by-distance.md]
supersedes: none
superseded_by: none
---
# Service areas, where a rider can work

## At a glance
- **Question:** how does a candidate tell us where they can work, and how do we check it?
- **Answer:** for a chain, the store is the zone. Ask for a postcode or a location pin, match to the nearest 1 to 3 stores within a travel time per vehicle, let the candidate confirm, keep only the postcode and chosen stores.
- **Changed in the build:** not yet decided. Replaces the vague "city and zone" placeholder.
- **Confidence:** Moderate. Marketplace and chain practice is clear; several pages were only seen as search snippets.
- **Open on site:** how rotas are built per store, acceptable commute, each store's delivery area, whether the company supplies vehicles.

## Conclusions
- Marketplaces sign couriers up by city, then run on zones drawn by ops (Moderate, [Uber heatmap](https://www.uber.com/us/en/blog/planner-offline-zones-heatmap/)).
- Couriers pick zones in the app, and zones don't follow neighbourhood lines (Strong, [Just Eat IE](https://courier-help.just-eat.ie/hc/en-ie/articles/360017990717-Updating-your-Delivery-Zones)).
- Spain is moving to employed riders tied to a city or hub with set shifts (Moderate, [Merca2 on Glovo](https://www.merca2.es/2025/08/20/glovo-riders-condiciones-horarios-2224089/), [JET careers](https://careers.justeattakeaway.com/global/en/spain)).
- Chains with their own fleet hire per store or per town (Moderate, [Domino's Ecatepec](https://mx.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-repartidor-en-moto-dominos-ecatepec-en-ecatepec-de-morelos-E4F92C3DAF5E03FE61373E686DCF3405), [Telepizza Sevilla](https://www.infojobs.net/sevilla/repartidor-de-pizzas-para-sevilla/of-i5d802da16c4b529d03460d284a6994)).
- Domino's Spain already uses a WhatsApp assistant where shortlisted candidates pick zone and hours (Weak, snippet only, [Domino's Ferrol](https://www.infojobs.net/a-coruna/repartidor-dominos-pizza-ferrol-coruna/of-i57eee9615148cfbb710eda74368b04)).
- Rappi and DiDi recruit by city, no public zone rules found (Weak, [Rappi CDMX](https://www.rappi.com.mx/repartidor/ciudad-de-mexico)).

## Reasoning
- Marketplaces need zones because they route orders across thousands of restaurants. A chain with 45 stores doesn't; each store is its own catchment.
- So the useful question is "which of our stores can you reach for a shift?", not "which part of town?".
- Zone and district names confuse people. Postcodes and pins don't need names.
- City alone misleads in Mexico City, where the metro area crosses into Estado de México (Ecatepec, Naucalpan), and in Madrid (21 districts) or Barcelona (10).
- Travel time differs a lot by vehicle, so the limit should be minutes per vehicle, not km.
- Data minimisation ([GDPR art. 5](https://gdpr-info.eu/art-5-gdpr/)): turn a pin into a postcode plus matched stores, then drop the coordinates.

## Options
| Option | Candidate | Recruiter | Data |
|---|---|---|---|
| (a) City | Easiest | Too coarse in big cities | Little, low value |
| (b) Named zones or districts | Confusing near borders | Lists to maintain | Coarse, WhatsApp lists cap at 10 rows |
| (c) Postcode or pin, nearest stores within a travel time | One step, then "Store X, about 15 min?" | Maps straight to a store opening | Precise, keep only the match |
| (d) Radius around home | "How far?" is unclear | Still has to map to stores | Keeps home location, weak on privacy |

## Assumptions
- **Assumption:** each driver is hired for one home store, maybe with cover at nearby ones. Check: ask an area manager how rotas are built.
- **Assumption:** 20 to 25 minutes is an acceptable commute. Check: current drivers' commutes.
- **Assumption:** stores deliver within a set area. Check: each store's delivery area from the ordering platform.
- **Assumption:** riders use their own vehicle (already on [assumptions](../assumptions.md)). Check: Telepizza and Domino's Mexico supply motos; ask whether Grupo Sazón does.

## Sources
- [Uber offline zones heatmap](https://www.uber.com/us/en/blog/planner-offline-zones-heatmap/), accessed 2026-12-27: zones and going online by demand.
- [Just Eat IE, updating delivery zones](https://courier-help.just-eat.ie/hc/en-ie/articles/360017990717-Updating-your-Delivery-Zones), accessed 2026-12-27: couriers pick zones in the app.
- [Just Eat UK, delivering in a new zone](https://courier-help.just-eat.co.uk/hc/en-gb/articles/360017973077-Delivering-in-a-New-Zone), accessed 2026-12-27: zones don't follow neighbourhood lines (snippet).
- [Deliveroo UK, change area](https://riders.deliveroo.co.uk/en/support/account/how-can-i-change-the-area-i-work-with-deliveroo-in), accessed 2026-12-27: pick a zone on the map (snippet).
- [Merca2 on Glovo](https://www.merca2.es/2025/08/20/glovo-riders-condiciones-horarios-2224089/), accessed 2026-12-27: riders no longer choose hours.
- [JET careers Spain](https://careers.justeattakeaway.com/global/en/spain), accessed 2026-12-27: hubs in big cities.
- [Rappi CDMX](https://www.rappi.com.mx/repartidor/ciudad-de-mexico), accessed 2026-12-27: sign-up per city.
- [Domino's Ecatepec ad](https://mx.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-repartidor-en-moto-dominos-ecatepec-en-ecatepec-de-morelos-E4F92C3DAF5E03FE61373E686DCF3405), accessed 2026-12-27: hiring per store.
- [Telepizza Sevilla ad](https://www.infojobs.net/sevilla/repartidor-de-pizzas-para-sevilla/of-i5d802da16c4b529d03460d284a6994), accessed 2026-12-27: store near home (snippet).
- [Domino's Ferrol ad](https://www.infojobs.net/a-coruna/repartidor-dominos-pizza-ferrol-coruna/of-i57eee9615148cfbb710eda74368b04), accessed 2026-12-27: WhatsApp assistant to pick zone (snippet).
- [GDPR art. 5](https://gdpr-info.eu/art-5-gdpr/), accessed 2026-12-27: data minimisation.

Searched and found nothing: official Glovo courier zone page, Grab, Burger King Spain dispatch.
