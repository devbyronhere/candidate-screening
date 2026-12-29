---
title: Each store says whether it supplies the vehicle
status: agreed (v1), proposed (v2 mixed fleet)
date: 2026-12-27
basis: Evidence + Judgment + Assumption
backed_by: [../investigations/comparable-chains-rider-ops.md]
settings: [stores, supplied_vehicle_type, supplied_vehicle_max_distance_km]
---
# Each store says whether it supplies the vehicle

## At a glance
- **Decision:** v1: each store is "vehicle supplied" or "vehicle not supplied". "Mixed" (some vehicles of some types) is [not built yet](../roadmap.md).
- **Why:** comparable chains differ. Telepizza and Burger King Spain supply motos, some Domino's franchises and many Mexican stores expect your own. Hard-coding "own vehicle" would wrongly turn away good riders.
- **Basis:** Evidence that practice varies, Judgment for the v1 and v2 split, Assumption for every store's value.
- **What would change it:** Grupo Sazón confirming one policy for all stores, which makes this a single setting.

## Decision (v1)
- **Location comes first** (stage 2), so we know which stores in reach supply vehicles before asking vehicle questions.
- **Always ask** "Do you have your own vehicle for deliveries?", because it widens the stores they can work at.
- **Supplied stores:** no own vehicle needed. Distance limit is `supplied_vehicle_max_distance_km` (5), since they only have to get to the store. Licence still needed, checked as for a moped (AM, A1, A2, A or B in Spain; A1 or A2 in Mexico City). Skip "in your name?" and "insured for you?", because the store's vehicle is the store's insurance.
- **Not supplied stores:** own vehicle needed, distance by vehicle, insurance questions asked.
- **No own vehicle and no supplied store in reach:** not now, reason "no vehicle".
- **The recruiter sees the stores in reach with the distance,** and which ones they chose: "Sazón Centro, 2.1 km. Chosen". Whose vehicle it would be at each store isn't shown yet.

## v2: mixed fleets (not built yet)
Each store's `vehicle_supplied` is a plain yes or no today. Mixed would add a count per vehicle type. Why it waits:
- **Live inventory:** counts must drop when a rider is placed and rise when one leaves, or the screening promises vehicles that aren't there.
- **Recruiter routing:** a recruiter needs to know which candidate to call for which store, given what's free, which turns the queue into a matching problem.
- **What the candidate is told:** "this store may have a moto for you" is a softer promise that needs its own wording.

Listed on the [roadmap](../roadmap.md).

## What would change it
- One policy for every store: replace the per-store setting with one global setting.
