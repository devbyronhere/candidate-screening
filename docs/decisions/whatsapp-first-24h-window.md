---
title: Design the flow around the WhatsApp 24 hour window
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/channels-whatsapp-vs-sms.md, ../investigations/queue-and-callbacks.md]
settings: [nudge_in_window_minutes, template_nudge_after_window]
---
# Design the flow around the WhatsApp 24 hour window

## At a glance
- **Decision:** The candidate starts the chat (link or QR code). The AI collects everything while the 24 hour window is open, and qualified leads are handed off before it closes.
- **Why:** Inside the window, free-form messages are allowed and free. Outside it, only paid, pre-approved templates can go out.
- **Basis:** Evidence for the window rules, Judgment for the flow built on them.
- **What would change it:** A client that already has candidates' opt-in for templates, or a channel other than WhatsApp.

## Decision
- Entry is candidate-initiated: a link or QR code on job ads, posters and the Grupo Sazón careers page. That opens the 24 hour window.
- The AI aims to get every field in one sitting, several per message where it can.
- If the candidate goes quiet, one free nudge inside the window.
- After the window closes, one utility template nudge. No more chasing after that.
- Qualified and verified candidates are handed to a recruiter while the window is still open, so the recruiter can reply without a template.

```
candidate taps link ─► window opens (24 h)
   │  AI screens, several fields per message
   │  quiet? one free nudge
   │  done ─► outcome + handoff while window open
   ▼
window closes ─► one utility template nudge, then stop
```

## Why
- WhatsApp is the main channel for the target candidates in Spain and Mexico.
- Free messages inside the window cost nothing; templates cost money and need approval.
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
