---
title: What stays in WhatsApp and what leaves it
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/whatsapp-id-document-policy.md, ../investigations/whatsapp-document-intake.md]
settings: [delete_inbound_media]
---
# What stays in WhatsApp and what leaves it

**Built (29 Dec):** the webhook never reads or stores a photo or voice note sent in chat. It keeps only how many came (`media_count`) and, with `delete_inbound_media` on, deletes them from Twilio unread. All media is deleted, not only ID photos, since code can't tell them apart without opening them. Replying with the upload link is still the agent's job and not built yet ([open questions](../open-questions.md)).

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

## Why
- The policy is a "don't", not a suggestion. The enforcement ladder runs up to a permanent ban of the business number.
- Losing the number would stop all screening for the client.

## What would change it
- Written guidance from Meta or the WhatsApp provider that a specific document type is allowed.
