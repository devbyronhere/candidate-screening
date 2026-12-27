---
title: Ask about right to work and age, with proof where it matters
status: agreed
date: 2026-12-27
basis: Evidence + Judgment + Assumption
backed_by: [../investigations/right-to-work-and-age.md, ../investigations/comparable-chains-rider-ops.md]
settings: [min_age, require_work_permit_upload]
---
# Ask about right to work and age, with proof where it matters

## At a glance
- **Decision:** both countries ask "Are you 18 or over?" and a right-to-work yes or no. In Spain, non-EU applicants upload proof of work authorisation on the upload page before a recruiter calls. In Mexico, proof is checked at onboarding.
- **Why:** the client's problem is recruiters calling people who can't be hired. In Spain a missing permit is likely common and carries fines of EUR 10,001 to 100,000 per worker. In Mexico it's rarer, but under 18s legally can't drive for work.
- **Basis:** Evidence for the law, Judgment for where proof is required, Assumption that 18+ in Spain is client policy.
- **What would change it:** a lawyer's view, or pilot data on how often each question disqualifies.

## Decision
| | Spain | Mexico |
|---|---|---|
| Age | "Are you 18 or over?" Knockout (client policy: night shifts, insurance) | Same. Knockout (law: under 18s can't drive for work) |
| Right to work | "Are you an EU, EEA or Swiss citizen, or do you have a card that lets you work in Spain?" Yes, No, Not sure | "Are you Mexican, or do you have a residence card that lets you work in Mexico?" Yes, No, Not sure |
| Proof before recruiter contact | On for non-EU applicants (`require_work_permit_upload`), photo of the residence card on the upload page | Off. Checked at onboarding (CURP, INE, migration card) |

- **Ask about authorisation, never nationality alone.**
- **"Not sure"** goes to the recruiter with a flag, no knockout.
- **Plan-to-fix applies:** "No" to right to work gets "Is a work permit on the way? Roughly when?" (for example an asylum card renewal after 6 months). "No" to age gets "When do you turn 18?". A date means not now with that ready-by date; no date means not eligible.
- **Never in the chat:** no card numbers or card photos. Proof goes through the [upload page](documents-via-upload-page.md) only.
- Proof is a photo, the norm in both countries. Database checks (Mexico CURP and INE) are a later idea.

## Settings
| Setting | Default | Basis |
|---|---|---|
| `min_age` | 18, per country | Spain Judgment (client policy), Mexico Evidence (law) |
| `require_work_permit_upload` | Spain on for non-EU, Mexico off | Judgment |

## What would change it
- A lawyer saying the Spain question needs other wording.
- Pilot data showing the Spain upload causes heavy drop-off: switch it to "checked at contract" instead.
