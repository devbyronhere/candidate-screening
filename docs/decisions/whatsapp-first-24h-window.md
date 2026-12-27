---
title: Design the flow around the WhatsApp 24 hour window
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/channels-whatsapp-vs-sms.md, ../investigations/queue-and-callbacks.md]
settings: [in_window_nudges, outside_window_nudges]
---
# Design the flow around the WhatsApp 24 hour window

## At a glance
- **Decision:** The candidate starts the chat (link or QR code). The AI collects everything while the 24 hour window is open, and qualified leads are handed off before it closes.
- **Why:** Inside the window, free-form messages are allowed and almost free. Outside it, only paid, pre-approved templates can go out.
- **Pricing note (corrected 27 Dec):** since 1 Oct 2026 Meta charges in-window service messages beyond the first 1,000 a month per number, and charges utility templates even inside the window. Twilio adds $0.005 per message either way ([Twilio sandbox](../investigations/twilio-sandbox-limits.md)). "Free" in these docs means "no Meta fee within that allowance". The design still holds: in-window messages stay far cheaper than templates.
- **Basis:** Evidence for the window rules, Judgment for the flow built on them.
- **What would change it:** A client that already has candidates' opt-in for templates, or a channel other than WhatsApp.

## Decision
- Entry is candidate-initiated: a link or QR code on job ads, posters and the Grupo Sazón careers page. That opens the 24 hour window.
- The AI aims to get every field in one sitting, several per message where it can.
- If the candidate goes quiet, free nudges inside the window. By default one after 60 minutes of silence and a last one 2 hours before the window closes. The list is tunable (`in_window_nudges`), see [journey order and re-prompts](journey-order-booking-and-reprompts.md).
- After the window closes, one utility template nudge by default (`outside_window_nudges`, also tunable). No more chasing after that.
- Qualified and verified candidates are handed to a recruiter while the window is still open, so the recruiter can reply without a template.

```
candidate taps link ─► window opens (24 h)
   │  AI screens, several fields per message
   │  quiet? free nudges (default: after 60 min, and 2 h before close)
   │  done ─► outcome + handoff while window open
   ▼
window closes ─► one utility template nudge (default), then stop
```

## Why
- WhatsApp is the main channel for the target candidates in Spain and Mexico.
- Messages inside the window carry no Meta fee up to 1,000 a month per number (then a small one), plus Twilio's $0.005; templates cost more and need approval.
- Speed matters. Delivery drivers apply to several platforms at once, and the first one to answer often wins.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| Candidate-initiated, collect in window (chosen) | Free, fast, no template approval for the core | Needs a clear entry point on ads |
| Business-initiated outreach via templates | Can chase cold leads | Paid, needs opt-in, feels spammy |
| SMS fallback | Works without WhatsApp | Costs per message, poor for long chats |

## What would change it
- If Grupo Sazón has a large opted-in list, template outreach becomes worth building.
- If a market turns out to use another app more, add that channel behind the same flow.
