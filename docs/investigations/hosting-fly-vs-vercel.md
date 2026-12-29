---
title: Fly.io against Vercel for this app
question: Can the agreed design run on Vercel (which Byron knows), or does Fly.io fit better, and what would each cost us?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/hosting-railway-always-on.md, ../decisions/scheduler-in-app-due-items.md, ../decisions/database-sqlite-sqlmodel.md, ../decisions/document-upload-storage.md, ../decisions/twilio-webhook-ack-then-reply.md]
supersedes: none
superseded_by: none
---
# Fly.io against Vercel for this app

## At a glance
- **Fly.io runs the agreed design unchanged** on one always-on machine with a volume in Frankfurt, for about $4 to $5 a month. That's covered by Fly's Free plan ($5 a month of usage, launched 23 Nov 2026, card needed). Basis: Evidence.
- **Vercel Hobby breaks four parts of the design:** the SQLite file, the in-process scheduler, the per-candidate lock and the 10 MB upload. The 60 s background turn is also at risk. Making it work is about 3 to 5 days of redesign, partly on beta products. Basis: Evidence for the limits, Judgment for the effort.
- **Vercel fits the pilot phase better than the hand-in,** once Postgres, a queue and object storage exist anyway.
- **Strength:** Moderate. Docs and pricing read 28 Dec 2026; nothing deployed.

## What each Vercel limit does to us
| Vercel limit | Effect on this app | Fix |
|---|---|---|
| No persistent disk ([Daemons limits](https://vercel.com/docs/daemons/limits)) | Each instance and deploy gets a throwaway filesystem, so the SQLite file is lost | Supabase Postgres from day one |
| Instances pause when the last request finishes; `waitUntil` is Node and Edge only ([pricing](https://vercel.com/docs/functions/usage-and-pricing), [functions package](https://vercel.com/docs/functions/functions-api-reference/vercel-functions-package)) | The background turn after the 200 may freeze mid-way, so the candidate gets no reply | Vercel Queues (Python SDK in beta) or keep the request open with `BackgroundTasks` (unverified) |
| No in-process scheduler ([background workers](https://vercel.com/docs/background-workers)) | Nudges, reminders, retries, catch-up and clean-up never run | Schedules or Cron calling a `/tick` route |
| Hobby Cron once a day; Schedules (beta) every 15 min with 15 min jitter ([cron](https://vercel.com/docs/cron-jobs/usage-and-pricing), [schedules](https://vercel.com/docs/schedules/limits)) | Retries at 1, 5 and 15 min and the 5 min catch-up become 15 to 30 min | Queue delays per item, or Pro ($20 a month) for per-minute cron |
| Many instances at once ([fluid compute](https://vercel.com/docs/fluid-compute)) | The in-memory lock fails, so two messages from one candidate can run out of order | A Postgres advisory or row lock |
| 4.5 MB request body ([limitations](https://vercel.com/docs/functions/limitations)) | 10 MB licence photos fail | Direct browser upload to Vercel Blob |
| Hobby paused on overage, no auto-resume ([pricing](https://vercel.com/docs/functions/usage-and-pricing)) | The demo can go dark for 30 days | Watch usage, or Pro |
| 1 hour of runtime logs on Hobby ([Hobby](https://vercel.com/docs/plans/hobby)) | A reviewer's failed run can't be debugged the next day | Log to the database, or a drain on Pro |
| Hobby is personal or non-commercial only ([terms §4](https://vercel.com/legal/terms)) | A grey area for a demo built for a company's hiring | Pro, or accept and note it |

Redesign effort, roughly: Postgres 0.5 to 1 day, queue-based turns 1 to 1.5, locks 0.5, Blob uploads 0.5 to 1, scheduler rework 0.5 to 1, retesting 0.5. About 3 to 5 days, and it would change agreed decisions (SQLite for hand-in, retry timings).

## Fly.io
| Topic | Finding | Source |
|---|---|---|
| Free plan | $5 of usage a month with a card; without a card, $1 credit for 7 days; 3 machines | [changelog](https://fly.io/changelog/introducing-the-free-plan.md), [pricing](https://docs.fly.io/about/pricing) |
| Cost | shared-cpu-1x 512 MB about $3.69 a month (US), Frankfurt a little more; volume $0.15 per GB | [pricing](https://docs.fly.io/about/pricing) |
| Always on | Scale-to-zero is on by default; set `auto_stop_machines = "off"`. The auto-stop proxy only sees HTTP, so leaving it on would kill the scheduler | [autostop](https://docs.fly.io/launch/autostop-autostart/) |
| Disk | Volumes survive deploys, daily snapshots kept 5 days (1 to 60), not replicated | [volumes](https://docs.fly.io/volumes/overview/) |
| Background work, scheduler, lock, uploads | A normal long-running process, so all work as designed; no body limit documented | Judgment |
| Region | Frankfurt `fra` is a recommended region | [regions](https://docs.fly.io/reference/regions/) |
| Terms | No commercial-use restriction found in the acceptable use policy (full terms not read) | [AUP](https://fly.io/legal/acceptable-use-policy) |
| Reliability | A 15 h management outage on 5 Jan 2026 (running apps stayed up) | [third-party tracker](https://isdown.app/status/fly-io/outage-history) |

**Fly cons and their cost:** card needed (about $0 net); one unreplicated volume (raise snapshot retention, back up before hand-in); auto-stop must be turned off (5 minutes); brief downtime on deploy; a Dockerfile and `fly.toml` to write (about half a day); use 512 MB, not 256 (sizing unverified).

## When Vercel would be the better pick
Postgres is already the store, turns are already queue jobs, uploads go straight to object storage, the scheduler is stateless tick routes, and per-minute timing isn't needed (or Pro is fine). That describes the pilot, not the hand-in.

## Not checked
- Fly's Frankfurt price for 512 MB; whether Starlette `BackgroundTasks` keep a Vercel Python call alive; Vercel Queues on Hobby; Fly's full terms; outage lists are third-party.
