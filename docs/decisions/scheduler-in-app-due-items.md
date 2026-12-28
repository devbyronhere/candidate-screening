---
title: In-app scheduler ticking over a due-items table
status: proposed
date: 2026-12-27
basis: Judgment + Evidence
backed_by: [../investigations/hosting.md, ../investigations/twilio-inbound-delivery.md]
settings: [scheduler_tick_seconds]
---
# In-app scheduler ticking over a due-items table

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** APScheduler inside the app ticks every minute (`scheduler_tick_seconds`, 60). Each nudge, reminder, batch job and retention clean-up is a row with a due time. Each tick sends what is due and marks it done.
- **Why:** nothing extra to host. State lives in the database, so a restart loses nothing: the next tick picks up anything overdue.
- **Basis:** Judgment for the design, Evidence that platform cron on Vercel Hobby runs only once a day ([hosting](../investigations/hosting.md)).
- **What would change it:** more than one app instance. Then option C.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. APScheduler in the app, one-minute tick over a due-items table** | One service; restart-safe; works with the test clock | Single instance only (fine for the demo) | Single-instance apps |
| B. External cron hitting an endpoint | Survives app restarts | Another thing to configure; Vercel Hobby only daily | Serverless hosting |
| C. Separate worker with a queue (Celery beat or RQ) | Scales, robust | Extra services | The pilot at volume |

## Chosen and why
**A.** Gate 4 needs nudges that fire on time, and settings define many timed rules: `in_window_nudges`, `outside_window_nudges`, `upload_reminder_hours`, `recruiter_nudges`, `start_date_auto_promote` and the `retention_months` purge.
- A row is written when the rule is set up (for example "silence nudge due at 14:05"), and cancelled if the candidate replies first.
- The tick reads "now" from the [injectable clock](sender-interface-and-simulated-templates.md), so evals can jump ahead.
- One minute is fine because the shortest rule is about an hour of silence (Judgment, [journey](journey-order-booking-and-reprompts.md)).

**Jobs added on 28 Dec** by the timeouts and webhook decisions:
- Stalled-turn retries at 1, 5 and 15 minutes, suspected-stall flags, and the outage check ([timeouts](model-timeouts-and-fallback.md)).
- The inbound catch-up, every `inbound_reconcile_minutes` (5) and on start-up ([webhook](twilio-webhook-ack-then-reply.md)).
- Twilio send retries at 5 min, 30 min and 2 h. The 10 s and 1 min retries are too fine for a 60 s tick, so they run inside the background turn.

**Since the test clock design (28 Dec):** a [test clock](sender-interface-and-simulated-templates.md) jump runs a tick at once, so anything now due fires straight away. **Next event** reads the earliest open row in the due-items table and jumps to its time. Jumps go forward only.

**Since the hosting decision (28 Dec):** the scheduler runs in-process, so the [Railway](hosting-railway-always-on.md) service must never sleep (Hobby plan, serverless off). Every redeploy restarts it, so due items live in the database and the start-up pass picks up anything that fell due during the restart. An in-flight 10 s or 1 min send retry is lost on restart, and the 5 min retry covers it.

## Risks
- Server restarted: the next tick catches up on overdue rows. A second instance would double-send, so keep one machine. See [risks](../risks.md).
