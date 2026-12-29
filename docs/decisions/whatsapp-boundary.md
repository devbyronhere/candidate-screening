---
title: What stays in WhatsApp and what leaves it
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/whatsapp-id-document-policy.md, ../investigations/whatsapp-document-intake.md]
settings: [delete_inbound_media]
---
# What stays in WhatsApp and what leaves it

**Built (29 Dec):** the webhook never reads or stores a photo or voice note sent in chat. It keeps only how many came (`media_count`) and, with `delete_inbound_media` on, deletes them from Twilio unread. All media is deleted, not only ID photos, since code can't tell them apart without opening them. Every photo, file or voice note gets [a short reply](#a-photo-file-or-voice-note).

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
- If a candidate sends an ID photo or number in chat anyway, delete it and say documents only go through the secure link. People who qualified get the link in that reply, everyone else hears it comes later.
- WhatsApp Flows don't get around the rule. They still run inside WhatsApp.

## A typed ID number
**TL;DR:** the number is swapped for `[ID number removed]` before the message is stored and before Claude sees it. The rest of the answer still counts, and the reply opens with "not here, documents go through a secure link".

| Question | Answer |
|---|---|
| What's removed | DNI, NIE, CURP, INE voter key, RFC and passport numbers by their shape. Any document, licence or social security number by the word next to it ("mi licencia es la número...") |
| What stays | Phone numbers, postcodes, dates and years, each tested. After a document word, a phone-shaped number stays only if punctuation splits them ("tengo INE, 5512345678") or the document can't have one that long ("DNI 612345678") |
| How people really type it (added 29 Dec) | Also caught: "dni12345678Z", "12345678 - Z", "DNI (12345678)", "\*DNI\* 12345678", "D.N.I. 12345678", "pasaporte PAA 123456", "RFC GARC-850101-AB1", "NSS 28/12345678/40", and "licencia 12345678" with no "número" |
| Where | `record_inbound`, the one way into the message table, so the webhook, the catch-up job and stalled-turn retries all get the clean text. `run_turn` cleans the message, history and memory again before any model call |
| The reply | A pre-written line, then the next question. It gives the upload link to people who are qualified. Before that it says a secure link comes later, since we don't yet know if we need their documents (default taken 29 Dec, Byron to review) |
| A failed try? | The first message with only an ID number in it isn't one. After that it counts, so the chat can't go round in circles |

**Why redact, not drop the whole message (Judgment):** "Sí, soy española, mi DNI es..." answers the question too. Dropping it would make them say it all again.

**How we got here:** the rule was "delete it and reply with the link", but the first build stored the message as typed and sent it to Claude. The code review caught that, so the number now comes out before either happens.

**Known limits:**
- Eight bare digits with no letter and no document word stay, since they could be anything.
- A phone number straight after "INE" or "pasaporte" with nothing between goes too, since nine or ten digits there can be the document. Judgment: losing a phone number we already have costs less than keeping an ID number.
- Twilio and WhatsApp keep their own copy of the text. We only control ours.

## A photo, file or voice note
**TL;DR:** it's never opened or kept, and it always gets a reply: one pre-written line, then the pending question again. Built 29 Dec, default taken in the build, Byron to review.

| What came | How we know | What the reply opens with |
|---|---|---|
| Voice note | Twilio's type starts with `audio/` | "I can only read text", please type it |
| Photo or PDF | `image/` or `application/` | Please don't send documents here, we'll send a secure link if you go through to the next step. Someone who qualified gets the link right after it |
| Sticker, video, or no type given | Everything else. WhatsApp stickers are WebP. The catch-up job gets no type from Twilio | "I can only read text", and a secure link if it was a document |

- **Only the type is read.** The message keeps how many files came and which kind (`attachment`), never a link or the file.
- **Deleted for sure, not once and hope (29 Dec).** The message keeps when its files were deleted from Twilio (`media_deleted_at`). If Twilio fails, or the app restarts first, the catch-up loop tries again every `inbound_reconcile_minutes` until it works. With `inbound_reconcile_enabled` off there's only the one try.
- **Never a failed try.** A voice note may well hold the answer. Not reading it is our limit, so it doesn't use up a try.
- **A location pin** is fine to share. Its coordinates are cleared as soon as the turn has turned them into a postcode. The transcript shows "[location pin]".

## Why
- The policy is a "don't", not a suggestion. The enforcement ladder runs up to a permanent ban of the business number.
- Losing the number would stop all screening for the client.

## What would change it
- Written guidance from Meta or the WhatsApp provider that a specific document type is allowed.
