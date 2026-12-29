---
title: WhatsApp buttons, with a text fallback
status: agreed
date: 2026-12-28
basis: Evidence + Assumption
backed_by: [../investigations/twilio-sandbox-limits.md]
settings: [interactive_messages_enabled, quick_reply_keep_seconds]
---
# WhatsApp buttons, with a text fallback

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: buttons cut typing and misreads, and the text fallback behind a setting covers the risk that they're refused. Still to check: whether they arrive in WhatsApp. Our live test couldn't show it, because WhatsApp blocked the replies. In the demo, the [web chat](web-chat-for-the-demo.md) stands in.

**Built (29 Dec):** quick replies go through Twilio's Content API: the sender makes a `twilio/quick-reply` content item for the text and buttons, sends its `ContentSid`, and deletes the item `quick_reply_keep_seconds` (60) later. If Twilio refuses one, that reply and every later one go as text with the labels on a last line (`Sí / No`), so a number that can't send our buttons costs one failed call. Labels over 20 characters or more than 3 buttons go as text too. Other steps with more than 3 options put them in the text.

**List pickers aren't built, on purpose (29 Dec, default taken, Byron to review):** call times, the one long list we have, go as numbered text and the candidate types a number, "la segunda" or "martes a las 10".
- **Why:** Twilio documents how to send a list but not what a tap sends back. Its [webhook guide](https://www.twilio.com/docs/messaging/guides/webhook-request) names only the button fields, and we had no working account to test a tap. A guess there could lose someone's booking.
- **To add it later:** send one, tap it, log the payload, then read that field. [Lists](https://www.twilio.com/docs/content/twiliolist-picker) take up to 10 rows, each with an `id` (200 characters), an `item` (24) and a required `description` (72), and only go out inside the 24 hour window. Keep the numbered text as the fallback.

**Why the content item is deleted (29 Dec, Byron to review):** the text can hold the candidate's name or their whole read-back, and Twilio keeps content items until someone deletes them, outside the reach of our own deletion.
- **Why wait 60 seconds:** Twilio doesn't say when it reads the item of a queued message, so deleting it at once could lose the buttons (Assumption). Check on the first live send.
- **Not:** the text as a template variable. It keeps the text out of the item, but Twilio's rules on variables, like no line breaks, are written for approved templates and it's unclear which apply here.
- **Known gap:** a restart inside those 60 seconds, or a delete Twilio refuses, leaves the item behind. A refused delete is logged.

**Taps are read by code on every step (28 Dec, Byron's call):** the eval runner found that a tap arriving as just a button id, with no text, was only read on the store choice, commute and confirm steps, so a Yes on "are you 18 or over?" was lost. Now every step that offers buttons takes the tapped id as the answer, with or without text, and it wins over what the model read from the label. An id that isn't an answer for the current step, such as an old button tapped later, is ignored.

## At a glance
- **Decision:** use quick replies (up to 3 buttons) through Twilio's Content API. A setting, `interactive_messages_enabled`, switches them to plain text with the options on the last line (`Sí / No`). List pickers (up to 10 rows) were part of the plan and aren't built.
- **Why:** tapping is easier for candidates, and the store choice and yes or no questions are designed around it. The setting means a refusal costs nothing.
- **Basis:** Evidence for the limits (3 buttons of 20 characters, 10 rows of 24), Assumption that our buttons arrive ([Twilio limits](../investigations/twilio-sandbox-limits.md)).
- **What would change it:** the first WhatsApp send that arrives. If buttons are refused, the default flips to off.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Buttons and lists, text fallback behind a setting** (lists later) | Best candidate experience; typed answers parsed either way; safe if refused | Two render paths to test | Ours |
| B. Text only | Works everywhere, one path | More typing, more misreads | If buttons are refused |
| C. Interactive only | Less code | Breaks the demo if buttons are refused | Production senders |

## Chosen and why
**A.**
- Still to do, when WhatsApp goes [live](web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs): check that the buttons arrive on a real phone. Record the result in [open questions](../open-questions.md).
- Typed answers are always accepted, even when buttons are shown, so a candidate who types "moto" still moves on.
- There is no location request button in Twilio, so we ask in text and read the pin (Evidence).
- What a tapped list row sends back is undocumented (Weak evidence), which is why lists wait.

## Risks
- Our own buttons are refused (medium): the text fallback. See [risks](../risks.md).
