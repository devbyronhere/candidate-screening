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
- **Decision:** Five statuses: in progress, qualified, verified, not now, not eligible. Only verified candidates sit in the recruiter queue.
- **Why:** Splitting "fixable later" from "won't fit" keeps good future riders, and splitting qualified from verified shows who still owes an upload.
- **Basis:** Judgment for the split, Evidence for the human check on rejections (GDPR art. 22).
- **What would change it:** The client wanting unverified leads in the queue too.

## Decision

| Status | Meaning |
|---|---|
| In progress | Still in the chat |
| Qualified | Passes every gate, required upload not done yet. Gets reminders at 24 h and 72 h. Not in the queue. |
| Verified | Required uploads done. In the recruiter queue. |
| Not now | Fails a gate but could fix it: plans to get the right licence, vehicle or insurance, is moving into a zone, hours may change, or start date too far. Also no vehicle, bicycle only, and uploads unfinished. Has a ready-by date where given. |
| Not eligible | Fails a gate and says they have no plan to fix it (for example no licence and not planning to get one, or not insured and can't get cover). Also when a gate question never got a clear answer, see below |

**Unanswered gates and one-word names.** Status: Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
- If a gate question still has no usable answer after `max_field_attempts` tries, it counts as not passed. The outcome is a not eligible **draft**, reason `incomplete_answers`, flagged `incomplete:<field>`.
- The candidate hears "a recruiter will review your application", never that they were rejected. The recruiter can ask the missing question and decide.
- A missing answer that isn't a gate (name, availability, experience) is only flagged. A one-word name is kept and flagged `incomplete:full_name`.

**An answer that changes after the outcome.** Build default 29 Dec 2026, Byron to decide.
- If it would change the outcome, the status stays as the candidate was told, and the recruiter sees the flag `answers_changed_after_outcome`. Correcting it back clears the flag.
- Why: a person signs off outcomes, so code shouldn't quietly undo one.
- **Once a recruiter has decided (agreed 29 Dec 2026):** they go back to **To review** with the old and new values, and the recruiter keeps the decision or makes a new one, which clears the flag ([human sign-off](human-sign-off-on-outcomes.md)).

Once verified, the AI pre-check can add a "pre-check passed" mark (after the gate).

How the three outcomes compare:

| | Qualified or verified | Not now | Not eligible |
|---|---|---|---|
| Criteria | Passes every gate | Fails a gate, plans to fix it (sorted by the plan-to-fix follow-up) | Fails a gate, no plan to fix it |
| What the candidate hears | Next steps, upload link, booking | What's missing, plan-to-fix question | "Not eligible at this time" plus a human contact |
| Human check | Recruiter at interview | Recruiter batch review | Recruiter confirms before telling |
| Keep-me question | Yes, with "Separately" prefix | Yes | Yes |
| Re-engagement | n/a | Ready-by date, if they said yes | Only if they said yes |

## Why
- A human confirms every rejection, as GDPR art. 22 expects (see [human sign-off](human-sign-off-on-outcomes.md)).
- Riders who are "not now" are a cheap future pipeline, which matters in cities with low supply.
- Qualified means "passes every gate", and an unanswered gate wasn't passed. A draft puts a person on it instead of losing the candidate or waving them through.

## How we got here
- **"What if they never answer a gate?" (29 Dec)** The first build only looked for failed gates, so someone who never gave their age came out qualified. We compared "qualified plus a flag" with "draft for a recruiter" and took the draft, since a person already signs off every not eligible.
- **"What if they only give one name?" (29 Dec)** The eval scenario expected the one word to be kept and flagged, but the code threw it away, so its live runs failed. We kept the scenario's version: the name is for contact, not identity checks, and a recruiter can ask for the rest.

## What would change it
- If recruiters want to call qualified people before upload, add a toggle to show them in the queue.
