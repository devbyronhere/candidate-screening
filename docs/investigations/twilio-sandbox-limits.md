---
title: What the Twilio WhatsApp sandbox allows
question: Which parts of our WhatsApp design work on the Twilio sandbox, and what has to be simulated?
date: 2026-12-27
strength: Strong
status: on-site needed
feeds_decisions: [../decisions/twilio-webhook-ack-then-reply.md, ../decisions/sender-interface-and-simulated-templates.md, ../decisions/interactive-messages-with-text-fallback.md, ../decisions/logging-security-privacy.md, ../decisions/web-chat-for-the-demo.md]
supersedes: none
superseded_by: none
---
# What the Twilio WhatsApp sandbox allows

**Note, 29 Dec:** this comes from Twilio's docs. We never got to use a sandbox: its link sends our account to the new console, which doesn't have one. So nothing below was tested, and the demo runs on a web chat ([decision](../decisions/web-chat-for-the-demo.md)).

## At a glance
- **Question:** what works on the sandbox, and what must the demo fake?
- **Answer:** almost everything inside the 24 h window works: text, quick replies, list pickers, a URL button, inbound location, photos and button replies, status callbacks. Our own templates after the window do not: only Twilio's three built-in templates are allowed. So the after-window nudge and recruiter template nudges are simulated behind one sending interface.
- **Two surprises:** since 1 Oct 2026 Meta charges for in-window utility templates and for service messages past 1,000 a month per number, so "in-window messages are free" is no longer exactly true. And the sandbox sends at most one message every 3 seconds.
- **Open:** whether our own quick replies and list pickers send from the sandbox. Test on day one; numbered text options are the fallback.

## Conclusions
- **Joining:** users send `join <code>` to the sandbox number; only joined numbers can be messaged (error 63015); a session expires 3 days after joining (Strong, [sandbox](https://www.twilio.com/docs/whatsapp/sandbox)).
- **Templates:** "You can't use custom message templates with the Sandbox." Only Appointment Reminders, Order Notifications and Verification Codes (Strong, [sandbox](https://www.twilio.com/docs/whatsapp/sandbox)). Free-form after the window fails with 63016 (Strong, [63016](https://www.twilio.com/docs/api/errors/63016)).
- **Interactive messages in session:** quick reply (3 buttons, 20 characters), list picker (up to 10 rows, 24 character titles), call to action (1 URL button unapproved) (Strong, [quick reply](https://www.twilio.com/docs/content/twilio-quick-reply), [list picker](https://www.twilio.com/docs/content/twiliolist-picker), [CTA](https://www.twilio.com/docs/content/twilio-call-to-action)). Whether the sandbox accepts our own ones is unconfirmed; the Content API quickstart says a registered sender is needed (Weak, [quickstart](https://www.twilio.com/docs/content/create-and-send-your-first-content-api-template)).
- **No location request button** in Twilio; ask in text and read the pin (Moderate, [features](https://www.twilio.com/docs/whatsapp/message-features)).
- **Inbound fields:** `Latitude`, `Longitude`, `MediaUrl0`, `ButtonPayload`, `InteractiveData`, `WaId`, `ProfileName` (Strong, [webhook request](https://www.twilio.com/docs/messaging/guides/webhook-request)). List reply field names are undocumented (Weak).
- **Throughput:** one message every 3 seconds (Strong, [sandbox](https://www.twilio.com/docs/whatsapp/sandbox)).
- **Webhook:** 15 s total timeout, one retry on connect failures only (Strong, [overrides](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides)). Validate `X-Twilio-Signature` with `RequestValidator` against the exact public URL (Strong, [security](https://www.twilio.com/docs/usage/webhooks/webhooks-security)).
- **Status callbacks** work in the sandbox (Strong).
- **Cost:** Twilio fee $0.005 per message; trials include 100 WhatsApp messages (Strong, [Twilio pricing](https://www.twilio.com/en-us/whatsapp/pricing)). Meta: in-window utility templates paid and service messages free only up to 1,000 a month since 1 Oct 2026 (Strong, [Meta pricing](https://developers.facebook.com/docs/whatsapp/pricing)).
- **Production sender:** needs Meta business verification, which "can take several weeks" (Strong, [self sign-up](https://www.twilio.com/docs/whatsapp/self-sign-up)).

## What the sandbox can't do, and the workaround
| Can't do | Workaround |
|---|---|
| Our utility template after 24 h | One sending interface; the sandbox version logs the rendered template, category and cost, and marks it sent |
| Recruiter template nudges | Same stub; for the demo the recruiter joins the sandbox so nudges go as free text in an open window |
| Show the window closing live | An injectable clock, so "25 hours later" runs in seconds |
| Location request button | Ask in text, read the pin |
| More than 3 buttons | List picker up to 10 rows |
| Long sessions | Rejoin before the demo; script the join step in the README |

## Risks
- Our own interactive messages may be refused: keep numbered text options behind a setting.
- LLM latency vs the 15 s limit: answer the webhook at once, reply through the REST API.
- One message per 3 s: one message per turn.
- Cost notes in the design assume free in-window messages: correct them.

## Sources
All accessed 2026-12-27, linked inline above.

Searched and found nothing: confirmation that our own Content API messages send from the sandbox, `ListId` in inbound docs, a location request content type, a sandbox participant cap.
