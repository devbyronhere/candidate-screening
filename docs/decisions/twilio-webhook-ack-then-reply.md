---
title: Answer Twilio's webhook at once, reply through the REST API
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md, ../investigations/hosting.md, ../investigations/twilio-inbound-delivery.md, ../investigations/hosting-fly-vs-vercel.md]
settings: [send_min_interval_seconds, twilio_whatsapp_from, twilio_http_timeout_seconds, inbound_reconcile_enabled, inbound_reconcile_minutes, inbound_reconcile_overlap_minutes, inbound_reconcile_page_size, shutdown_drain_seconds]
---
# Answer Twilio's webhook at once, reply through the REST API

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: a model turn can run past Twilio's 15 second webhook limit, so answering at once and replying through the API is the only way that never drops a reply. Built on 29 Dec.

**This is the production path, switched off for the demo.** In a live test on 29 Dec two messages came in and were answered, but WhatsApp blocked the replies, so the demo uses a [web chat](web-chat-for-the-demo.md).

## What was built (29 Dec)
**TL;DR:** option A as written, plus the catch-up job and restart recovery. Send retries and the status callback are not built yet.

| Part | Built as |
|---|---|
| Route | `POST /twilio/whatsapp` (`web/webhook.py`): signature check, store by `MessageSid`, 200 with empty TwiML, turn in a background task. Outside the portal login and the CSRF check |
| Turn on a stored id | `run_stored_turn` in `conversation.py`, a plain function on a message id. Skips a message that already has a trace, so a rerun sends nothing |
| Taps, pins, media | `ButtonPayload` becomes the tap's id; `Latitude` and `Longitude` stay on the message only until its turn is saved; media is counted and its type noted, nothing more (see [WhatsApp boundary](whatsapp-boundary.md)) |
| The number (29 Dec) | Replies go from the registered WhatsApp sender in `twilio_whatsapp_from`. A client's verified number goes there. It has to be the number candidates write to, or replies fail |
| Spacing between sends | The Twilio sender waits `send_min_interval_seconds` (3) between any two sends. Set for the sandbox limit and kept as a safe default, since a registered sender allows far more |
| Catch-up job | `inbound.py`: at start-up and every `inbound_reconcile_minutes` (5), lists inbound messages to our number since the last run, minus `inbound_reconcile_overlap_minutes` (10), and stores and answers any `MessageSid` we don't have. The checkpoint is a database row in real time. The very first run only sets it, so a fresh database never replays an account's history. Runs as its own loop in the app, not a scheduler due item, since it needs no rows and no test clock |
| Run command | `uv run screening-serve` runs migrations, then uvicorn with the scheduler and the catch-up inside |
| Restart recovery | `stall_retry.py` (`queue_interrupted`): at start-up, each candidate's latest message from the last 24 h with no trace gets a stall retry row due now, so the first tick runs it through `run_stored_turn`, the same path as a [stalled turn](model-timeouts-and-fallback.md). A stalled trace doesn't count as answered, so a stalled message can be rerun |
| Recovered messages (29 Dec, after the review) | Saved with the time Twilio got them, not the time we found them, so the 24 hour window and the nudges count from when the candidate really wrote. If the window has already closed, nothing is sent and the candidate is flagged for a recruiter. Messages from the same second keep Twilio's order, and the chat is ordered by message id |
| Shutdown (29 Dec, after the review) | The app waits up to `shutdown_drain_seconds` (20) for running turns, retries and nudges, so a redeploy doesn't cut one off between sending the reply and saving it, which would send it twice. Anything still running is left to restart recovery |
| A turn that crashes (29 Dec, after the review) | It used to be only logged, so the candidate heard nothing until the next restart. Now it gets a stall retry row, like a turn the model failed |

**Not built yet** (listed in [open questions](../open-questions.md)):
- `twilio_send_retry_schedule`: a failed send is stored as failed, with Twilio's error code, and not retried.
- Two quick messages are answered as two turns, in order, not read together in one turn. The later one can't answer a gate, consent or yes or no question that went out after it was sent (29 Dec), so a "sí" to the first question never passes the second.
- The status callback webhook and `twilio_webhook_overrides`.

## At a glance
- **Decision:** the webhook checks the signature, stores the message and returns 200 straight away. A background task then runs the turn and sends the reply with the Twilio API.
- **Why:** Twilio gives up after 15 seconds total and retries only on connect failures (Evidence, [Twilio sandbox](../investigations/twilio-sandbox-limits.md)). Two model calls plus a fallback can pass that, and then the reply is lost.
- **Basis:** Evidence for the Twilio limits, Judgment for in-process tasks over a queue.
- **What would change it:** pilot volume, or restarts mid-turn becoming common. Then move to option C.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Ack at once, background task, reply via REST** | No timeout risk; message stored before processing, so nothing is lost; FastAPI background or asyncio task | Needs a per-candidate lock so two quick messages run in order; a restart mid-turn kills the task (rare, recoverable) | Any chat bot with slow back ends |
| B. Reply inside the webhook (TwiML) | Simplest code | Slow turns hit the 15 s limit, reply lost | Instant replies with no LLM |
| C. Separate queue and worker (Redis plus RQ or Celery) | Survives restarts, scales out | Extra service to host and pay for | Production at volume, the pilot path |

## Chosen and why
**A.** Details:
- One lock per candidate. A second message that lands mid-turn waits, then gets its own turn. Reading several quick messages together is not built yet.
- Messages are stored first. On start-up, any stored message with no reply is picked up again.
- A turn sends one message, because the sandbox allows one every 3 seconds (Evidence). `send_min_interval_seconds` (3) spaces any extra sends.
- No Twilio fallback URL is set. It's for production ([hosting](../investigations/hosting.md)).
- Signature check details are in [logging and privacy](logging-security-privacy.md).

**Updated after the timeouts, traces and agent architecture decisions (28 Dec):**
- **A turn can now last up to `turn_budget_seconds` (60).** The lock per candidate is held for the whole turn, so it matters more: each turn also updates the candidate memory, and two turns at once could edit the same item.
- **A slow turn sends two messages:** "Un segundo…" at `holding_message_after_seconds` (10), then the reply. The gap between sends is kept there too.
- **Restart recovery uses the traces.** On start-up, any stored message whose turn has no finished trace is run again. Turns that failed extraction are retried by the scheduler on `stalled_turn_retry_minutes`, not by the webhook.
- **Twilio send failures: staggered retries (agreed by Byron, 28 Dec). Not built yet** ([roadmap](../roadmap.md)): today a failed send is stored as failed and not retried. The points below are the design. One retry would lose the reply in any Twilio outage longer than a few seconds. So a 429 or 5xx on send would be retried on `twilio_send_retry_schedule` (10 s, 1 min, 5 min, 30 min, 2 h): the early tries catch blips, the later ones ride out an outage.
  - **Flag early, keep trying.** After the 5 minute retry fails, the candidate is flagged `system_stalled` in the portal, but retries carry on. If one works, the flag clears itself.
  - **No retry on a 4xx** (for example a bad number): Twilio has said it will never work, so it's flagged at once.
  - **The holding message isn't retried.** Sent late, "Un segundo…" would only confuse.
  - **Stale reply rule:** if the candidate has written since the failed send, the old reply is dropped and a fresh turn runs with everything they've said.
  - **Closing window rule:** a retry never lands after the 24 hour window closes, because free-form messages aren't allowed then. Retries stop and the candidate moves to the template nudge (simulated for now) and the recruiter.
  - Every attempt is an event row and timed in the trace.
  - **Where the retries run (proposed, found while checking knock-on effects):** the scheduler ticks every 60 s, too coarse for a 10 s retry. So the first two retries (10 s, 1 min) run inside the background turn, and the later ones (5 min, 30 min, 2 h) are due items for the [scheduler](scheduler-in-app-due-items.md).
  - **Why we don't worry about inbound messages during a Twilio outage (Byron, 28 Dec):** if Twilio is down, we stop receiving candidates' messages too. They arrive once Twilio is back, and a new message supersedes the failed reply under the stale reply rule: the old reply is dropped and a fresh turn answers everything. Checked on 28 Dec ([inbound delivery](../investigations/twilio-inbound-delivery.md)): Meta retries delivery to the provider for up to 7 days and Twilio describes such outages as delays, so this holds, though no Twilio doc promises it (Evidence for Meta, Assumption for Twilio).
- **Built: catching up on messages missed while our server is down.** The same check found Twilio does not redeliver to us later: its retries fit inside 15 seconds, and by default only a connect failure gets one retry. But Twilio stores every inbound message, listable for 400 days.
  - **Catch-up job:** on start-up and every `inbound_reconcile_minutes` (5), list inbound messages to our WhatsApp number since the last checkpoint and process any `MessageSid` we haven't stored. This is the real safety net.
  - **No duplicates:** handling is keyed on `MessageSid` (already unique in the data model), because Twilio retries, a fallback URL, Meta's redelivery and the catch-up job can all deliver the same message twice.
  - **Not built yet: webhook retries tuned** with Twilio's URL settings, as a setting (`twilio_webhook_overrides`, for example retry up to 3 times on connect failure, timeout or 5xx, within 15 s). Which combinations Twilio accepts still needs checking.
  - **Production only, not built yet:** a fallback URL on separate hosting that just stores the payload. The sandbox doesn't offer one.
- **Proposed, not built yet: delivery status** ([roadmap](../roadmap.md)). Twilio's status callback (sent, delivered, read, failed) would go to a second small webhook and into the event log. A failed delivery would be treated like a failed send. Until then the portal says "Sent on WhatsApp" for anything Twilio accepts, as it did for the replies WhatsApp blocked in our live test.
- **In a pilot,** the [observability tool](../investigations/observability-tools.md) would alert on crashes in background turns, which is exactly the silent failure this design risks.

**Since the scheduler decision (28 Dec):** option C here and the scheduler's worker are one move, done together for the pilot, after Postgres and the private bucket. Same reasoning as the [scheduler](scheduler-in-app-due-items.md): not now, because a worker would force Postgres, a queue and a second service on hand-in day. The turn runs as a plain function on a stored message id, so it can become a queue task without rewriting.

**Since the hosting decision (28 Dec):** Railway has a short downtime on every redeploy (one replica with a volume), and had an 8 hour outage in May 2026 ([Railway vs Fly](../investigations/hosting-railway-vs-fly.md)). A message arriving then gets no answer within Twilio's 15 s, so the catch-up job is what recovers it.

## Risks
- Model call slower than 15 s: removed by this design. Restart mid-turn: recovered from stored messages. See [risks](../risks.md).
