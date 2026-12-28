---
title: Host on one always-on Fly.io machine in Frankfurt
status: proposed
date: 2026-12-27
basis: Evidence + Judgment + Assumption
backed_by: [../investigations/hosting.md, ../investigations/hosted-postgres-free-tiers.md, ../investigations/hosting-fly-vs-vercel.md, ../investigations/hosting-railway-vs-fly.md]
settings: none
---
# Host on one always-on Fly.io machine in Frankfurt

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** one Fly.io machine in Frankfurt, always on (`min_machines_running = 1`, auto-stop off), with a volume for SQLite and uploads and secrets in `fly secrets`. Railway Hobby is the drop-in fallback. Local development uses a tunnel.
- **Why:** a sleeping free server misses Twilio's 15 second window, and ephemeral disks wipe the database (Evidence, [hosting](../investigations/hosting.md)).
- **Basis:** Evidence for the sleep and timeout rules, Assumption that Fly's new free plan (November 2026) covers one small always-on machine, Judgment for the pick.
- **What would change it:** the first Fly bill showing real charges, or the client naming a cloud.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Fly.io, one always-on machine, Frankfurt** | No sleep; EU; persistent volume; about free | Free plan is new, check the bill; one volume, no replication | Small always-on apps with a disk |
| B. Railway Hobby | $5 a month, always on, 5 GB volume, easy deploys | Card needed | Same as Fly, less setup |
| C. Render free | Easy | Sleeps after 15 min, about 1 min to wake; no disk | Static or low-stakes demos |
| D. Cloud Run or Vercel | Scale to zero, cheap | No local disk; Vercel Hobby cron once a day | Stateless APIs |
| E. Laptop plus tunnel | Free, instant | Down when the laptop is | Development only |

## Chosen and why
**A**, with B ready if Fly's free plan turns out to bill.
- It has to stay up for at least two weeks after hand-in on 29 Dec, so reviewers can try it.
- Deploy is a Dockerfile. Keep the app free of Fly-specific code so Railway is a straight swap.

**For production:**
- Suggest the client's own cloud in an EU region if they have one, matched to the [LLM hosting](llm-choice.md) (AWS with Bedrock EU, and so on).
- Suggest a paid always-on EU instance, Postgres and a private bucket if they have no preference ([hosting](../investigations/hosting.md)).
- We assumed no stated cloud, so we chose Fly for the demo only.

## Risks
- Server asleep or restarted: always on, messages stored before processing, [restart-safe scheduler](scheduler-in-app-due-items.md). See [risks](../risks.md).
