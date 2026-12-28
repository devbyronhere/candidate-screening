---
title: What stays in WhatsApp and what leaves it
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/whatsapp-id-document-policy.md, ../investigations/whatsapp-document-intake.md]
settings: [delete_inbound_media]
---
# What stays in WhatsApp and what leaves it

**Built (29 Dec):** the webhook never reads or stores a photo or voice note sent in chat. It keeps only how many came (`media_count`) and, with `delete_inbound_media` on, deletes them from Twilio unread. All media is deleted, not only ID photos, since code can't tell them apart without opening them. Answering a photo with the upload link isn't built yet ([open questions](../open-questions.md)).

**ID numbers typed in chat (built 29 Dec).** Status: Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it). See [how it works](#a-typed-id-number).

## At a glance
- **Decision:** The conversation stays in WhatsApp. Document photos and ID numbers never go through it.
- **Why:** The WhatsApp Business Policy says "Don't share or ask people to share ... personal ID card numbers, or other sensitive identifiers". Breaking it can end in a permanent ban.
- **Basis:** Evidence, from the policy text.
- **What would change it:** Meta changing the policy, or written approval from the provider.

## Decision

| Stays in WhatsApp | Leaves WhatsApp (upload page only) |
|---|---|
| Screening answers | Licence photo |
| Vehicle questions | Insurance and registration documents |
| Nudges and reminders | Spain DGT proof |
| Keep-me consent | Licence number |
| Outcomes and handover | DNI or NIE |
| Booking and booking reminders | CURP or INE |
| The upload link itself | Any other ID number |

Rules:
- The bot never asks for an ID number or document in chat.
- If a candidate sends an ID photo or number in chat anyway, delete it and reply with the upload link.
- WhatsApp Flows don't get around the rule. They still run inside WhatsApp.

## A typed ID number
**TL;DR:** the number is swapped for `[ID number removed]` before the message is stored and before Claude sees it. The rest of the answer still counts, and the reply opens with "not here, documents go through a secure link".

| Question | Answer |
|---|---|
| What's removed | DNI, NIE, CURP, INE voter key, RFC and passport numbers by their shape. Any document, licence or social security number by the word next to it ("mi licencia es la número...") |
| What stays | Phone numbers, postcodes, dates and years, each tested |
| Where | `record_inbound`, the one way into the message table, so the webhook, the catch-up job and stalled-turn retries all get the clean text. `run_turn` cleans the message, history and memory again before any model call |
| The reply | A pre-written line, then the next question. It gives the upload link when there is one. **There's no upload page yet**, so today it says a secure link comes later |
| A failed try? | The first message with only an ID number in it isn't one. After that it counts, so the chat can't go round in circles |

**Why redact, not drop the whole message (Judgment):** "Sí, soy española, mi DNI es..." answers the question too. Dropping it would make them say it all again.

**Known limits:**
- Eight bare digits with no letter and no document word stay, since they could be anything.
- Twilio and WhatsApp keep their own copy of the text. We only control ours.

## Why
- The policy is a "don't", not a suggestion. The enforcement ladder runs up to a permanent ban of the business number.
- Losing the number would stop all screening for the client.

## What would change it
- Written guidance from Meta or the WhatsApp provider that a specific document type is allowed.
