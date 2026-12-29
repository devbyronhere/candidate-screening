---
title: What the screening asks
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/vehicle-and-licence-rules.md, ../investigations/schedule-fit-claim-check.md, ../investigations/lead-scoring-and-city-supply.md, ../investigations/comparable-chains-rider-ops.md]
settings: [insurance_reask_enabled, bicycles_allowed]
---
# What the screening asks

## At a glance
- **Decision:** Ask the 7 brief fields plus age, right to work, vehicle type, and whether their insurance covers deliveries. Whether the vehicle is in their name and the hours they'd like are optional questions after the call is booked. Every fixable fail gets one plan-to-fix follow-up.
- **Why:** The licence rules depend on the vehicle, and insurance that doesn't cover the rider is a common hidden blocker.
- **Basis:** Evidence for licence and insurance rules, Judgment for the wording and order.
- **What would change it:** Grupo Sazón supplying vehicles at every store (today it's per store, see [vehicle supply per store](vehicle-supply-per-store.md)), or a different insurance setup.

## Decision

Questions, roughly in order:

| Question | Why | Gate or recorded |
|---|---|---|
| The 7 brief fields: full name, driver's licence, city and zone, availability (full-time, part-time, weekends), preferred schedule (morning, afternoon, evening, flexible), prior delivery experience (years and platform), start date | The brief requires them | Licence, zone and start date are gates. The rest is recorded, see [outcomes](outcomes-and-statuses.md) |
| Are you 18 or over, and can you work here? | See [right to work and age](right-to-work-and-age.md) | Gates |
| Do you have your own vehicle? Then vehicle type (moped, motorbike, car; bicycle and e-bike only when `bicycles_allowed` is on) | Licence class depends on it. Always asked, after location, because it widens the stores they can work at ([vehicle supply per store](vehicle-supply-per-store.md)) | Gate, decided per store |
| Licence class | Must match the vehicle, see [licence gate](licence-gate-by-vehicle.md) | Gate |
| Years held | Only when a Spain B holder says motorbike (125cc needs B held 3+ years) | Gate, only in that case |
| Is the vehicle in your name? | Context for the recruiter. Optional, asked after the call is booked. Skipped when they have no vehicle of their own | Recorded, not a gate |
| Does your insurance cover making deliveries? | Uninsured or wrong cover blocks the first shift. Skipped for vehicle supplied stores, whose vehicle carries the store's insurance | Gate, own vehicle stores only |
| Concrete days and shifts, on top of the brief's availability and schedule categories | Read back to confirm, and shown to the recruiter | Recorded today. Gate if no overlap once it's built, see below |

**The shift overlap gate isn't built.** Status: Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
- We collect and confirm the days and shifts, but nothing compares them with a store's real shifts. Nobody is turned away over shifts today.
- **Why:** there's no store shift data. The client is fictional, and invented shifts would reject people for made-up reasons.
- **How we got here:** the design listed it as a gate, and the code review found nothing testing it, because there's no shift data to test with. We marked it as not built and moved it to the [roadmap](../roadmap.md).

Details:
- **Insurance re-ask.** If they say no or aren't sure, ask once more, explicitly: "Just to confirm: some policies only cover the owner, or don't cover delivery work. Does yours cover you, making deliveries with the vehicle?" Controlled by `insurance_reask_enabled`, on by default.
- **Days and shifts: free text into a grid, read back to confirm.** "Which days and shifts can you do? For example: Monday and Wednesday dinner, Saturday lunch and dinner." The agent builds a 7-day grid of shift slots (`shift_slots`, default lunch and dinner, from [comparable chains](../investigations/comparable-chains-rider-ops.md)) and reads it back.
  - The brief's availability and schedule are their own questions, not worked out from the grid.
  - A vague answer is asked again with an example.
- **Hours a week, an optional question after the call is booked:** "Roughly how many hours a week would you like? A number or a range is fine, like 20 or 12 to 20."
  - Stored as a minimum and maximum. "As many as possible" means no maximum.
  - The recruiter sees it beside what the grid comes to (shifts ticked times `shift_length_hours`): "wants 12 to 20 a week, the shifts they picked come to about 17.5".
  - No separate extra-hours question: the range covers it.
  - **Not built yet:** matching the hours to a contract size ([roadmap](../roadmap.md)).
- **What we weighed for the grid:**
  - Ruled out: the brief's categories alone (too coarse to match shifts), hours only (says nothing about when), a button per day or shift (7 to 14 taps).
  - Future ideas: a WhatsApp Flow tap form, and asking against each store's real shift needs ([roadmap](../roadmap.md)).
- **Availability that fits two options gets a choice question.** Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
  - "Part-time, solo los weekends" is both part time and weekends. The agent asks "which suits you best: part time or weekends?", with two buttons, instead of picking one.
  - The first choice question is free. Still unclear after two more tries: move on and flag it, like any other field.
  - **The read-back at the end is the confirmation.** No separate "is that right?" for availability, since it isn't a gate and one more question costs drop-off (Judgment).
  - **How we got here:** design.md said "mapped, then confirmed" and the code did neither. The model quietly picked one, and the code-switching scenario failed on it in a live run (Evidence, our eval runs).
- **No vehicle photo.** It proves little and adds an upload.
- **Plan-to-fix follow-up.** One follow-up per failed fixable item, for example: "For your vehicle you'd need this licence: A1, A2 or A. Are you planning to get it? If so, tell me by when." The answer sorts them into "not now" (with a ready-by date if they gave one) or a "not eligible" draft for a recruiter. Messaging them again near that date is [not built yet](../roadmap.md).
- **Own vehicle is decided per store,** not assumed. Location comes first, so we know which stores in reach supply a vehicle. No own vehicle and no vehicle supplied store in reach means "not now", reason "no vehicle". See [vehicle supply per store](vehicle-supply-per-store.md).

## Why
- Matching licence to vehicle is the main legal gate for riders.
- Policies that only cover the owner, or exclude delivery work, are a known trap.
- Checking real expectations about schedule is a reasonable, untested bet. The research found that unpredictable schedules and misrepresented jobs are linked to early quitting, not that schedule fit is the best predictor.

## What would change it
- If Grupo Sazón confirms every store supplies vehicles, drop the "in your name" and insurance questions. The own vehicle question and licence stay, see [vehicle supply per store](vehicle-supply-per-store.md).
- If the insurer confirms a fleet policy covers all riders, drop the insurance question.
