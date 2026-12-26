---
title: What the screening asks
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/vehicle-and-licence-rules.md, ../investigations/schedule-fit-claim-check.md, ../investigations/lead-scoring-and-city-supply.md]
settings: [insurance_reask_enabled, bicycles_allowed]
---
# What the screening asks

## At a glance
- **Decision:** Ask the 7 brief fields plus vehicle type, whether the vehicle is in their name, and whether it's insured for them. Every fixable fail gets one plan-to-fix follow-up.
- **Why:** The licence rules depend on the vehicle, and insurance that doesn't cover the rider is a common hidden blocker.
- **Basis:** Evidence for licence and insurance rules, Judgment for the wording and order.
- **What would change it:** Grupo Sazón providing vehicles, or a different insurance setup.

## Decision

Questions, roughly in order:

| Question | Why | Gate or recorded |
|---|---|---|
| The 7 brief fields: full name, driver's licence, city and zone, availability (full-time, part-time, weekends), preferred schedule (morning, afternoon, evening, flexible), prior delivery experience (years and platform), start date | The brief requires them | Licence and zone are gates. The rest is recorded, see [outcomes](outcomes-and-statuses.md) |
| Vehicle type (bicycle, moped, motorbike, car) | Licence class depends on it | Gate |
| Licence class | Must match the vehicle, see [licence gate](licence-gate-by-vehicle.md) | Gate |
| Years held | Only when a Spain B holder says motorbike (125cc needs B held 3+ years) | Gate, only in that case |
| Is the vehicle in your name? | Context for the recruiter | Recorded, not a gate |
| Is it insured for you to drive? | Uninsured or wrong cover blocks the first shift | Gate |
| Concrete days and hours, on top of the brief's availability and schedule categories | Matched against real shifts | Gate if no overlap |

Details:
- **Insurance re-ask.** If they say no or aren't sure, ask once more, explicitly: "Some policies only cover the owner, or don't cover delivery work. Does your policy cover you, personally, driving it for deliveries?" Controlled by `insurance_reask_enabled`, on by default.
- **Availability.** Ask for concrete days and hours, and show the real shifts for their zone. Don't ask "are you flexible?".
- **No vehicle photo.** It proves little and adds an upload.
- **Plan-to-fix follow-up.** One follow-up per failed fixable item, for example: "Are you planning to get the A1 licence, or a vehicle that matches your licence? Roughly when?" The answer sorts them into "not now" (with a ready-by date) or "not eligible". The ready-by date drives re-engagement later.
- Own vehicle is assumed (see [assumptions](../assumptions.md)). No vehicle means "not now".

## Why
- Matching licence to vehicle is the main legal gate for riders.
- Policies that only cover the owner, or exclude delivery work, are a known trap.
- Checking real expectations about schedule is a reasonable, untested bet. The research found that unpredictable schedules and misrepresented jobs are linked to early quitting, not that schedule fit is the best predictor.

## What would change it
- If Grupo Sazón provides vehicles, drop the vehicle and insurance questions and ask about licence only.
- If the insurer confirms a fleet policy covers all riders, drop the insurance question.
