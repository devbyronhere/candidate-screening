---
title: Outcomes and statuses
status: agreed
date: 2026-12-26
basis: Judgment + Evidence
backed_by: [../investigations/legal-ai-act-gdpr-mexico-incentives.md, ../investigations/talent-pool-consent.md]
settings: [upload_reminder_hours]
---
# Outcomes and statuses

## At a glance
- **Decision:** Five statuses: in progress, qualified, verified, not now, not eligible. Only verified candidates can book a recruiter call. The portal lists everyone.
- **Why:** Splitting "fixable later" from "won't fit" keeps good future riders, and splitting qualified from verified shows who still owes an upload.
- **Basis:** Judgment for the split, Evidence for the human check on rejections (GDPR art. 22).
- **What would change it:** The client wanting to call people before they upload.

## Decision

| Status | Meaning |
|---|---|
| In progress | Still in the chat |
| Qualified | Passes every gate, required upload not done yet. Gets reminders at 24 h and 72 h, then stays qualified: silence never turns into not now |
| Verified | Required uploads done, so they can book a call |
| Not now | Fails a gate but could fix it: plans to get the right licence, vehicle, insurance or permit, or turns 18 later. Also a start date too far off, no store they'd travel to, no vehicle, and bicycle only. Has a ready-by date where given |
| Not eligible | Fails a gate and says they have no plan to fix it (for example no licence and not planning to get one, or not insured and can't get cover). Also when a gate question never got a clear answer, see below |

**Unanswered gates and one-word names.** Status: Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
- If a gate question still has no usable answer after `max_field_attempts` tries, it counts as not passed. The outcome is a not eligible **draft**, reason `incomplete_answers`, flagged `incomplete:<field>`.
- The candidate hears "a recruiter will review your application", never that they were rejected. The recruiter can ask the missing question and decide.
- A missing answer that isn't a gate (name, availability, experience) is only flagged. A one-word name is kept and flagged `incomplete:full_name`.

**The latest answer wins, after the outcome too.** Status: Agreed 29 Dec 2026 by Byron.
- "Actually I have no licence" takes the licence away and the outcome is worked out again. It goes both ways: "I do have the AM after all" can make them qualified again.
- Losing a gate asks the normal plan-to-fix question first, then gives the new outcome.
- Only a clear statement about their own answer counts. "What if I had no licence?" changes nothing.
- Each change is logged as an `outcome_changed` event with the old and new status.

**Details of that rule (29 Dec, build defaults, Byron to review):**

| They write | What happens |
|---|---|
| A change and a question: "Al final no tengo carnet, ¿pasa algo?", or "Ya no tengo carnet puedo seguir?" with no comma | The change is taken and the question is answered |
| Only a question or a what-if: "Puedo seguir sin carnet, ¿verdad?" | Nothing changes, whatever the model read. "Y si no tengo" is a what-if, "y sí, no tengo" isn't |
| It could be either: "Al final no tengo carnet, ¿verdad?" | Nothing changes. If the model read a new answer into it, a recruiter sees the flag `may_have_changed_an_answer` and reads the chat. Someone a recruiter already decided on goes back to **To review** |
| "Puedo empezar ya", weeks after "not now, too far off" | Compared with the outcome they were told, not one worked out again today. So they hear they qualify now |
| A new postcode near other stores | They're asked which stores again. The same outcome afterwards isn't logged as a change |
| A place in the other country | They're asked [which country](country-from-phone-number.md) they want, and nothing is wiped until they say |
| A slip, put right before the new outcome | Not logged as a change. A new reason for the same status is |
| STOP before the new outcome | They keep the last outcome they heard, logged as `outcome_kept`, and flagged `answers_changed_after_outcome` if their answers no longer fit it |

When the status doesn't move, or nothing is sent:

| Case | What happens |
|---|---|
| We hold a document that contradicts them | The status stays, and a recruiter sees the flag `answers_changed_after_outcome`. Correcting it back clears the flag |
| The same, while another answer has the chat open again | The chat carries on to a new outcome, with the same flag on it, so a recruiter knows it goes against a document |
| They're verified, with or without a call booked | The same for any answer. The call stays booked |
| They name the other country, and we hold any document of theirs or a recruiter has decided on them, verified or not | Nothing changes: the country, status, answers and call all stay. A recruiter sees the flag `named_other_country` with what they wrote, and they hear that a recruiter will look at it. It follows from Byron's rule, the latest answer wins except against documents we hold. **Default taken, Byron to confirm** |
| They're verified, change an answer, and no recruiter has ever decided on them | A flag only. They don't go to **To review**, which is for decisions. **Default taken, Byron to confirm** |
| A recruiter already made a decision in the portal | The status stays, and they go back to **To review** with the old and new values. The recruiter keeps the decision or makes a new one, which clears the flag ([human sign-off](human-sign-off-on-outcomes.md)) |
| They said STOP | The change is saved and logged, with no message |

**Why the country gets its own rule:** moving country clears the postcode, right to work and licence, and the photos we hold prove those for the country they were sent for. The first build only covered verified people. A review found that someone with one photo in could then become verified by moving to a country that asks for fewer photos (29 Dec). So each photo now also records its country, and counts only there. Anything else in that message ("ahora vivo en México y tengo la A2") is about the other country, so it isn't saved either. The recruiter reads it in the flag. A question like "¿puedo trabajar en México?" raises nothing.

**After a recruiter's decision, the answers themselves are compared, not only the outcome.** Say a recruiter let someone through with no start date, and that person then loses their insurance. Their answers work out as not eligible both times, but the recruiter only knew about the start date, so it's flagged.

**A draft nobody has decided on yet** goes back to the chat when an answer changes, so it leaves To review until there's a new outcome. A recruiter who had the page open can't confirm the old one.

One function, `held_gates` in `store/outcome_changes.py`, says which gates a document or a recruiter decision has fixed (build default):
- Once a recruiter has decided, or the candidate is verified, that's every gate.
- Before that, each document on file fixes the gate it proves: the licence photo and the DGT proof the licence, the residence card the right to work, the policy the insurance, and the registration the vehicle.

**Not built yet:** a "pre-check passed" mark from an AI look at the documents ([roadmap](../roadmap.md)).

How the three outcomes compare:

| | Qualified or verified | Not now | Not eligible |
|---|---|---|---|
| Criteria | Passes every gate | Fails a gate, plans to fix it (sorted by the plan-to-fix follow-up) | Fails a gate, no plan to fix it |
| What the candidate hears | Next steps, upload link, booking | What's missing, plan-to-fix question | "A recruiter will review your application". "Not eligible at this time" plus a human contact only once a recruiter confirms |
| Human check | Recruiter at interview | Recruiter batch review ([not built yet](../roadmap.md)) | Recruiter confirms before telling |
| Keep-me question | Once verified, after the call and optional questions, with a "Separately" prefix | Yes | Yes |
| Re-engagement ([not built yet](../roadmap.md)) | n/a | Ready-by date, if they said yes | Only if they said yes |

## Why
- A human confirms every rejection, as GDPR art. 22 expects (see [human sign-off](human-sign-off-on-outcomes.md)).
- Riders who are "not now" are a cheap future pipeline, which matters in cities with low supply.
- Qualified means "passes every gate", and an unanswered gate wasn't passed. A draft puts a person on it instead of losing the candidate or waving them through.

## How we got here
- **"What if they never answer a gate?" (29 Dec)** The first build only looked for failed gates, so someone who never gave their age came out qualified. We compared "qualified plus a flag" with "draft for a recruiter" and took the draft, since a person already signs off every not eligible.
- **"What if they only give one name?" (29 Dec)** The eval scenario expected the one word to be kept and flagged, but the code threw it away, so its live runs failed. We kept the scenario's version: the name is for contact, not identity checks, and a recruiter can ask for the rest.
- **"What if they change an answer after the outcome?" (29 Dec)** The build first kept the status and only flagged it, so code wouldn't undo what they were told. Byron turned that round: the most recent thing they tell us is the truth, and only a document or a recruiter's decision outweighs it.

## What would change it
- If recruiters want to call qualified people before upload: they're already in the portal, so only the booking rule would change.
