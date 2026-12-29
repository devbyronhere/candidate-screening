---
title: Ask about right to work and age, with proof where it matters
status: agreed
date: 2026-12-27
basis: Evidence + Judgment + Assumption
backed_by: [../investigations/right-to-work-and-age.md, ../investigations/comparable-chains-rider-ops.md]
settings: [min_age, require_work_permit_upload, nationality_words, dual_nationality_words]
---
# Ask about right to work and age, with proof where it matters

## At a glance
- **Decision:** both countries ask "Are you 18 or over?" and a right-to-work yes or no. One rule in both countries: anyone who says they work on a permit or residence card uploads a photo of it on the upload page before a recruiter calls. Citizens never see the step. Nor does a bare "yes" or a "not sure": the recruiter checks those.
- **Why:** the client's problem is recruiters calling people who can't be hired. In Spain a missing permit is likely common and carries fines of EUR 10,001 to 100,000 per worker. In Mexico it's rarer, but under 18s legally can't drive for work.
- **Basis:** Evidence for the law, Judgment for where proof is required, Assumption that 18+ in Spain is client policy.
- **What would change it:** a lawyer's view, or pilot data on how often each question disqualifies.

## Decision
| | Spain | Mexico |
|---|---|---|
| Age | "Are you 18 or over?" Knockout (client policy: night shifts, insurance) | Same. Knockout (law: under 18s can't drive for work) |
| Right to work | "Are you an EU, EEA or Swiss citizen, or do you have a card that lets you work in Spain?" Yes, No, Not sure | "Are you Mexican, or do you have a residence card that lets you work in Mexico?" Yes, No, Not sure |
| Proof before recruiter contact | On for people who say they work on a permit (`require_work_permit_upload`), photo of the residence card on the upload page | The same. Mexicans' CURP and INE are checked at onboarding |

**Why one rule for both:** the first draft required proof only in Spain, because a missing permit looked more common there and the fines are clear (EUR 10,001 to 100,000 per worker). But about 3 in 10 platform riders in Mexico are migrants, and the idea that an own fleet sees fewer had no evidence. Since the step only reaches non-citizens, applying it in both countries costs citizens nothing, is simpler to explain, and still stops calls to people who can't legally be hired. It stays a per-country setting.

- **Ask about authorisation, never nationality alone.**
- **"Not sure"** goes to the recruiter with a flag, no knockout.
- **Plan-to-fix applies:** "No" to right to work gets "Is a work permit on the way? Roughly when?" (for example an asylum card renewal after 6 months). "No" to age gets "When do you turn 18?". A date means not now with that ready-by date, a clear "no" means a not eligible draft for a recruiter. A plan with no date is not now without one.
- **Several blockers, each asked (agreed 28 Dec):** an under 18 with no licence gets the age question and then its own licence plan question ("Roughly when will you have your licence?"). Turning 18 isn't having a licence, and in Spain lessons and the test can take months after that (Judgment, wait times not checked). The ready-by date is the latest of all the plan dates, so a recruiter never calls back too early.

## How we got here (28 Dec)
- The under-18 scenario expected the birthday to cover the licence too, so the agent would skip the licence plan and ask about insurance next. The agent already asked the licence plan separately, and the eval runner flagged the clash.
- **Byron's call:** keep the agent's behaviour and ask separately. The scenario now has a licence plan turn, and its ready-by is the later date.
- **Never in the chat:** no card numbers or card photos. Proof goes through the [upload page](documents-via-upload-page.md) only.
- Proof is a photo, the norm in both countries. Database checks (Mexico CURP and INE) are a later idea.

## A nationality from the other country (29 Dec, default for Byron to confirm)
**TL;DR:** "soy mexicano" in a chat about Spain isn't citizenship there, so we ask again. After that, a yes that names no citizenship means we ask for the permit photo.

- **What was wrong:** the model read it as "citizen" (3 of 3 live, and the same for "soy español" in Mexico). The licence photo alone could then make them verified.
- **What code does now:** it ignores that reading when the only nationality named needs a permit where the job is. A permit they've already told us about stays. Otherwise we say thanks, that we need to know if they can work in that country, and ask: citizen there too, or a permit?
- **Still a citizen:** "soy mexicano y español" in either order, "tengo doble nacionalidad", and any EU, EEA or Swiss nationality in Spain. A language ("hablo español") or their own surname isn't a nationality.
- **Someone else's, or not theirs yet:** "casado con una ciudadana española" and "me falta la nacionalidad española" don't count. Code only takes a citizenship when it knows every word in front of it in that part of the message ("soy", "tengo la nacionalidad"), so it doesn't need a list of relatives. The cost is one more question for someone who puts it in an unusual way, or the photo if we've already asked.
- **After that question,** they only count as a citizen if they name a citizenship that counts there ("la española"). Any other yes ("sí", "sí, tengo", "yes, both") means the permit photo is asked for, whatever the model makes of it.
- **The cost:** someone who says "tengo DNI español" or "soy ciudadano" and never names it gets asked for a photo they don't have, until they say so.
- **Still unclear after the usual tries:** the application goes to a recruiter as a draft, flagged.
- **Known gap:** the nationalities are a list of words. One that isn't on it leaves the model's reading as it is. The other misses we know of are in [open questions](../open-questions.md).

## Settings
| Setting | Default | Basis |
|---|---|---|
| `nationality_words` | Spanish, EU, EEA and Swiss, and Mexican, in both languages | Judgment |
| `dual_nationality_words` | "doble nacionalidad", "dual nationality" and similar | Judgment |
| `min_age` | 18, per country | Spain Judgment (client policy), Mexico Evidence (law) |
| `require_work_permit_upload` | On in both countries, only for people who say they work on a permit. Per-country setting | Judgment |

## What would change it
- A lawyer saying the Spain question needs other wording.
- Pilot data showing the Spain upload causes heavy drop-off: switch it to "checked at contract" instead.
