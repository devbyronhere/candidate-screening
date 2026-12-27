---
title: Answer Twilio's webhook at once, reply through the REST API
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md, ../investigations/hosting.md]
settings: [send_min_interval_seconds]
---
# Answer Twilio's webhook at once, reply through the REST API

Status: proposed, waiting on Byron's review in the technical decisions review page.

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
- One lock per candidate. A second message that lands mid-turn waits, then joins the next turn, so several quick messages are read together.
- Messages are stored first. On start-up, any stored message with no reply is picked up again.
- The sandbox sends at most one message every 3 seconds (Evidence), so a turn sends one message. `send_min_interval_seconds` (3) spaces any extra sends.
- A Twilio fallback URL is set as well ([hosting](../investigations/hosting.md)).
- Signature check details are in [logging and privacy](logging-security-privacy.md).

## Risks
- Model call slower than 15 s: removed by this design. Restart mid-turn: recovered from stored messages. See [risks](../risks.md).
