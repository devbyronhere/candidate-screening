---
title: In-app scheduler ticking over a due-items table
status: agreed
date: 2026-12-28
basis: Judgment + Evidence
backed_by: [../investigations/hosting.md, ../investigations/twilio-inbound-delivery.md, ../investigations/hosting-fly-vs-vercel.md]
settings: [scheduler_tick_seconds, uploads_done_max_attempts]
---
# In-app scheduler ticking over a due-items table

Status: agreed by Byron on 28 Dec 2026. A for the hand-in, C (a worker with a queue) for the pilot.

## At a glance
- **Decision:** APScheduler inside the app ticks every minute (`scheduler_tick_seconds`, 60). Each timed job is a row with a due time. Each tick sends what is due and marks it done.
- **Built:** nudges, upload and call reminders, stalled-turn retries, and carrying the chat on after the last photo.
- **Not built yet** ([roadmap](../roadmap.md)): Twilio send retries, recruiter nudges, the suspected-stall flag and outage check, moving people back to qualified near their start date, and the [retention purge](../roadmap.md#compliance-must-be-done-before-launch).
- **Why:** nothing extra to host. State lives in the database, so a restart loses nothing: the next tick picks up anything overdue.
- **Basis:** Judgment for the design, Evidence that platform cron on Vercel Hobby runs only once a day ([hosting](../investigations/hosting.md)).
- **What would change it:** more than one app instance. Then option C.

## How we got here (28 Dec)
- **Byron's question:** does A mean things only happen every 60 seconds? Only timed jobs wait for the tick (nudges, reminders, stalled-turn retries), so at most about a minute late. Replies and the holding message run inside the turn and don't wait. A test clock jump runs a tick at once.
- **Restart safety comes from the table, not the scheduler.** A and B both survive a restart because due items are database rows. B only moves the trigger outside the app; if the app is down when the cron fires, the call fails and the next one catches up. So B adds nothing for us.
- **What C adds:** more than one server without double sends (A's real ceiling: two servers would both tick), slow jobs kept off the web process, built-in retries and job visibility.
- **Byron's justification:** "A for now, C later for scaling. For this demo A is perfect."
- **Why not start with C, if we'll move anyway?** Byron asked this. The move isn't a port of everything:

  | Part | In the move to C |
  |---|---|
  | Job logic (nudges, reminders, retries, purge) | Kept; each wrapped as a task, a line or two |
  | Due-items table, Clock and test clock, scenario tests | Kept |
  | The APScheduler tick, about 50 lines | Replaced by a tick that enqueues |

  Most of the 1 to 2 days is new infrastructure C needs whenever it's built. Starting with C would force it tomorrow: Postgres (a worker is a second service and a Railway volume attaches to one service only, so it can't share the SQLite file), a queue service, a second Railway service, row locking, and the test clock across two processes. About 1 to 1.5 extra days on hand-in day (Judgment), for a single server that doesn't need it. The expensive part to retrofit, queue-ready jobs, is done from day one through the coding rules.
- **Agreed:** A now for the demo, C later. Not much to port over when we need to scale.

## Moving to C later

**Blocked by two earlier moves.** A worker is a second Railway service, and a Railway volume attaches to one service only, so the worker can't reach anything on the web app's volume:

| Blocker | Why it blocks the worker | Unblocked by |
|---|---|---|
| The SQLite file is on the volume | The worker can't read or claim due items; safe row claiming also needs Postgres | Moving to Postgres ([database](database-sqlite-sqlmodel.md)) |
| Licence photos are on the volume | The retention purge, which deletes them, would run in the worker and can't reach them | Moving photos to a private bucket ([uploads](document-upload-storage.md#blocker-the-bucket-move-must-happen-before-any-worker-agreed-with-byron-28-dec)) |

Pilot order: 1. Postgres, 2. photos to the bucket, 3. the worker.

About 1 to 2 days (Judgment), best done together with the [webhook](twilio-webhook-ack-then-reply.md)'s move to a queue and after the [move to Postgres](database-sqlite-sqlmodel.md).
1. Add a queue: Redis on Railway with RQ or Celery, or a Postgres-backed queue (such as Procrastinate) to avoid Redis.
2. Wrap each job function as a task. The logic doesn't change.
3. The tick enqueues due rows instead of running them; workers send.
4. Workers claim rows with `FOR UPDATE SKIP LOCKED`, so two workers never send the same nudge. Needs Postgres.
5. Deploy a worker service on Railway from the same image with a different start command.
6. Tasks run inline in tests, so scenarios don't change.

**Rules from day one that keep this cheap** (in the [coding rules](../coding-rules.md)):
1. Each job is a plain function that takes a row id and keeps no in-memory state.
2. Jobs are idempotent: marked done in the same transaction as the send, so a rerun sends nothing.
3. Due items live in the database, never only in APScheduler's memory.
4. Time comes from the `Clock`, so workers see the same test clock.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. APScheduler in the app, one-minute tick over a due-items table** | One service; restart-safe; works with the test clock | Single instance only (fine for the demo) | Single-instance apps |
| B. External cron hitting an endpoint | Trigger lives outside the app | Restart safety is no better than A (both rely on the table); another thing to configure; Vercel Hobby only daily | Serverless hosting |
| C. Separate worker with a queue (Celery beat or RQ) | Several servers without double sends; slow jobs off the web process; retries and job visibility | Extra services; needs Postgres | The pilot |

## Chosen and why
**A.** Gate 4 needs nudges that fire on time, and settings define the timed rules: `in_window_nudges`, `outside_window_nudges`, `upload_reminder_hours` and `call_reminder_minutes_before`. Recruiter nudges, the move back to qualified and the purge would join them once built.
- A row is written when the rule is set up (for example "silence nudge due at 14:05"), and cancelled if the candidate replies first.
- The tick reads "now" from the [injectable clock](sender-interface-and-simulated-templates.md), so evals can jump ahead.
- One minute is fine because the shortest rule is about an hour of silence (Judgment, [journey](journey-order-booking-and-reprompts.md)).

**Jobs added on 28 Dec** by the timeouts and webhook decisions:
- Stalled-turn retries at 1, 5 and 15 minutes ([timeouts](model-timeouts-and-fallback.md)). The suspected-stall flags and the outage check are not built yet.
- The inbound catch-up, every `inbound_reconcile_minutes` (5) and on start-up ([webhook](twilio-webhook-ack-then-reply.md)). Built 29 Dec as its own loop inside the app rather than a due row: it needs no row, no test clock and no candidate lock, and it starts and stops with the app like the tick does.
- **Not built yet:** Twilio send retries at 5 min, 30 min and 2 h. The 10 s and 1 min ones are too fine for a 60 s tick, so they would run inside the background turn.

**The one row that's tried again (29 Dec, default taken, Byron to review):** `uploads_done`, which carries the chat on after the last photo. A lost nudge costs one message, but losing this one would leave someone with all their photos in and no call. If it fails, it stays open and the next tick tries again, up to `uploads_done_max_attempts` (3) tries, the upload page's own included. Then a recruiter gets a flag, which clears once times are offered. Each try is counted and saved before anything is sent, so a locked database can't send the list twice.

**Since the test clock design (28 Dec):** a [test clock](sender-interface-and-simulated-templates.md) jump runs a tick at once, so anything now due fires straight away. **Next event** reads the earliest open row in the due-items table and jumps to its time. Jumps go forward only.

**Since the hosting decision (28 Dec):** the scheduler runs in-process, so the [Railway](hosting-railway-always-on.md) service must never sleep (Hobby plan, serverless off). Every redeploy restarts it, so due items live in the database and the start-up pass picks up anything that fell due during the restart.

## Risks
- Server restarted: the next tick catches up on overdue rows. A second instance would double-send, so keep one machine. See [risks](../risks.md).
