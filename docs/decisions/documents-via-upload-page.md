---
title: Documents arrive through one secure upload page
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/whatsapp-id-document-policy.md, ../investigations/whatsapp-document-intake.md, ../investigations/document-upload-drop-off.md]
settings: [upload_reminder_hours]
---
# Documents arrive through one secure upload page

**Built (29 Dec),** with required slots only: optional documents aren't asked for yet. The page shows no name and no photo, so a link that ends up with someone else gives nothing away. It needs `PUBLIC_BASE_URL`; without it the chat says a recruiter will send a link. How files and links are kept safe is in [upload storage](document-upload-storage.md).

## At a glance
- **Decision:** One secure link opens one mobile upload page with a slot per document. Progress is saved and there's no login. WhatsApp only sends the link and reminders.
- **Why:** The WhatsApp policy forbids asking for ID in chat, and one page with everything is less work than several.
- **Basis:** Evidence for the policy. Judgment for the page design, because no real drop-off data was found.
- **What would change it:** Real drop-off data from a pilot, or a policy change.

## Decision
- One link per candidate, unique and time-limited.
- One page, a slot per required or optional document, clear labels in Spanish and English.
- Progress saved, so they can come back.
- No login or password.
- ID photos sent in chat are deleted and answered with the link (see [WhatsApp boundary](whatsapp-boundary.md)).
- Reminders at 24 h and 72 h if a required upload is missing.

## Why
- **Policy.** The WhatsApp Business Policy says "Don't share or ask people to share ... personal ID card numbers, or other sensitive identifiers". It's a prohibition, with an enforcement ladder up to a permanent ban.
- **Effort.** One page with all slots beats several links or several chat steps.

## The failed search for drop-off data
- We looked for public numbers on how many people drop off at a document upload step in driver or gig hiring. None turned up that were specific, recent and sourced.
- What we did find was general form and onboarding advice: fewer steps, save progress, no forced login.
- So the page design is Judgment, not Evidence. The on-site step is to measure drop-off at the upload page in the pilot.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| One upload page (chosen) | Policy-safe, one place, saved progress | Leaves the chat |
| Photos in WhatsApp chat | Feels easiest | Breaks the policy, risks a ban |
| WhatsApp Flows | Stays in the app | Still inside WhatsApp, same rule |
| Email | Familiar | Slow, many riders don't check email |

## Does this break "collect through WhatsApp"?
No. The screening still happens in WhatsApp. Only documents leave it, and WhatsApp still carries the link and the reminders.

## What would change it
- Pilot data showing high drop-off at the page. Then look at fewer slots or a later ask.
