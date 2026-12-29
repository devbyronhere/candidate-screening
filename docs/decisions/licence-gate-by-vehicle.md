---
title: Licence class must match the vehicle, per country
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/vehicle-and-licence-rules.md]
settings: [licence_rules, bicycles_allowed]
---
# Licence class must match the vehicle, per country

## At a glance
- **Decision:** The licence gate checks the class against the vehicle type, using a per-country table. Bicycles are out by default.
- **Why:** "Has a licence" isn't enough. A car licence doesn't cover a motorbike in Mexico City, and 125cc in Spain needs an A1, A2 or A, or a B held 3+ years.
- **Basis:** Evidence, from Spanish DGT and CDMX SEMOVI rules.
- **What would change it:** A rule change, or Grupo Sazón allowing bicycles.

## Decision

| Vehicle | Spain | Mexico City (CDMX) |
|---|---|---|
| Moped (up to 50cc) | AM, or any higher class | Motorbike licence (A1 or A2) |
| Motorbike 125cc | A1, A2 or A, or B held 3+ years (Spain only) | A1 or A2 |
| Bigger motorbike | A2 or A | A2 |
| Car | B | A or A2 |
| Bicycle | None needed | None needed |

Rules:
- **Known limit:** the chat has one "motorbike" option and never asks the engine size, so every motorbike is checked as a 125cc. Someone with an A1 and a bigger bike passes, so a recruiter has to ask.
- A car licence (A) doesn't cover motorbikes in CDMX. An A2 covers both motorbikes and cars.
  - How we got here: the first table listed only A for cars, so a driver with an A2 was turned down. Our research and our own button, "A2 (moto y carro)", already said it covers cars (corrected 29 Dec).
- Years held is asked only when a Spain B holder says motorbike.
- Bicycles are out by default, controlled by `bicycles_allowed` (default off). A bicycle rider goes to "not now" and gets the keep-me question for the talent pool.
- A mismatch gets one plan-to-fix follow-up (see [screening questions](screening-questions.md)). It names the licences that cover their vehicle, and a bicycle rider hears why a bicycle isn't enough (29 Dec).
- In Spain we say "ciclomotor (50cc)", never "scooter": a scooter there is a body shape, and many are 125cc. Someone who says "scooter" is asked which it is (29 Dec).
- A licence is asked again when the country changes, because the same letter means something else there (29 Dec).

## Why
- Delivering on the wrong licence is a legal and insurance risk for Grupo Sazón.
- The table is small enough to keep in config and test with unit tests.

## Suggest X if Y

| If | Then |
|---|---|
| Grupo Sazón uses bicycles in dense zones | Turn `bicycles_allowed` on. It's one switch for everywhere today, so doing it per city needs a small change |
| A new city is added | Add a row set for that country before launch |

## What would change it
- A change in DGT or SEMOVI rules. Check the table before each new market.
