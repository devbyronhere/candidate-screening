---
title: WhatsApp buttons and lists, with a numbered text fallback
status: agreed
date: 2026-12-28
basis: Evidence + Assumption
backed_by: [../investigations/twilio-sandbox-limits.md]
settings: [interactive_messages_enabled]
---
# WhatsApp buttons and lists, with a numbered text fallback

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: buttons cut typing and misreads, and the text fallback behind a setting covers the risk that the sandbox refuses them. Still to test on day one with a working sandbox. Open point from the eval runner: a tap with no text is only read on some steps, logged in [open questions](../open-questions.md).

## At a glance
- **Decision:** use quick replies (up to 3 buttons) and list pickers (up to 10 rows) through Twilio's Content API. A setting, `interactive_messages_enabled`, switches every choice to "Reply 1, 2 or 3" text.
- **Why:** tap targets are better for candidates, and the store picker and yes or no questions are designed around them. The setting means a sandbox refusal costs nothing.
- **Basis:** Evidence for the limits (3 buttons of 20 characters, 10 rows of 24), Assumption that the sandbox sends our own interactive messages. That is unconfirmed ([Twilio sandbox](../investigations/twilio-sandbox-limits.md)).
- **What would change it:** the day-one test. If the sandbox refuses, the default flips to off.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Buttons and lists, numbered text fallback behind a setting** | Best candidate experience; typed answers parsed either way; safe if refused | Two render paths to test | Ours |
| B. Numbered text only | Works everywhere, one path | More typing, more misreads | If the day-one test fails |
| C. Interactive only | Less code | Breaks the demo if the sandbox refuses | Production senders |

## Chosen and why
**A.**
- A 30 minute test on day one: send one quick reply and one list picker from the sandbox. Record the result in [open questions](../open-questions.md).
- Typed answers are always accepted, even when buttons are shown, so a candidate who types "moto" still moves on.
- There is no location request button in Twilio, so we ask in text and read the pin (Evidence).
- List reply field names are undocumented (Weak evidence), so the webhook logs the raw payload of the first test reply before we rely on it.

## Risks
- Sandbox refuses our own buttons and lists (medium): numbered text behind the setting. See [risks](../risks.md).
