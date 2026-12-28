---
title: Host on one always-on Railway service in Amsterdam
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/hosting.md, ../investigations/hosting-fly-vs-vercel.md, ../investigations/hosting-railway-vs-fly.md, ../investigations/hosted-postgres-free-tiers.md]
settings: [server_host, server_port]
---
# Host on one always-on Railway service in Amsterdam

Status: agreed by Byron on 28 Dec 2026. This replaces the earlier proposal of Fly.io in Frankfurt, which is now the fallback.

**Deploy prep built (29 Dec), not deployed:** a `Dockerfile` (Python 3.14 slim plus uv, nothing Railway-specific) and `railway.json` (Dockerfile build, one replica, health check on `/healthz`). The start command is `uv run screening-serve`: migrations, then the app on `PORT` with the scheduler and the catch-up inside. The SQLite file is `data/screening.db` under the app folder (`database_url`), so the volume mounts at `/app/data`. Steps and env var names: [setup checklist](../setup-twilio-and-deploy.md). The image wasn't built locally (no Docker running), so the first Railway build is its first test.

**The container runs as root (29 Dec, default taken, Byron to review):** Railway mounts the volume as root and says an image with a non-root user "will have permissions issues when performing operations within an attached volume" ([Railway volumes](https://docs.railway.com/reference/volumes)). Its fix is `RAILWAY_RUN_UID=0`, which is root again. With SQLite on that volume, a wrong permission means the app doesn't start, and the image can't be tested before the first deploy. The cleaner fix for the pilot: start as root, hand `/app/data` to an app user, then drop to it. Postgres and a bucket remove the volume, and the problem with it.

**Redeploys (29 Dec):** `railway.json` sets `drainingSeconds` to 30, the time between Railway's stop signal and its kill ([config reference](https://docs.railway.com/reference/config-as-code)). The app uses up to 20 s of it to [finish running turns](twilio-webhook-ack-then-reply.md).

## At a glance
- **Decision:** one Railway Hobby service ($5 a month, card on file) in the EU West region (Amsterdam), always on, with one volume for SQLite and uploads. Deployed from GitHub on push, using our Dockerfile. Secrets in Railway variables. Fly.io in Frankfurt is the fallback.
- **Why:** it runs the agreed design unchanged (background turn, in-process scheduler, SQLite on a volume, one instance for the lock), deploys like Vercel, which Byron knows, and takes about 30 minutes to set up on a deadline day ([Railway vs Fly](../investigations/hosting-railway-vs-fly.md)).
- **Basis:** Evidence for the plans, limits and outages; Judgment for the pick.
- **What would change it:** Railway outages during review, Amsterdam access missing on Hobby, or the client naming a cloud.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Railway Hobby, Amsterdam** | Git-push deploys like Vercel; about 30 min setup; always on; scheduled backups up to 89 days; $5 flat | Amsterdam only (still EU); 8 h platform-wide outage in May 2026; small downtime on each redeploy with a volume | Fast setup, small always-on apps with a disk |
| B. Fly.io, Frankfurt | Frankfurt; about $0 inside its $5 free usage; steadier record | Auto-stop must be turned off; `fly deploy` or a GitHub Action; about 1 to 2 h setup | The fallback |
| C. Vercel | Byron knows it; git-push previews | No disk, no in-process scheduler, 4.5 MB uploads, turns may freeze after the response; 3 to 5 days of redesign ([Fly vs Vercel](../investigations/hosting-fly-vs-vercel.md)) | The pilot, once Postgres and a queue exist |
| D. Render free | Easy | Sleeps after 15 min; no disk | Static demos |
| E. Laptop plus tunnel | Free, instant | Down when the laptop is | Development only |

## How we got here (28 Dec)
- **Byron leaned to Vercel,** which he knows. The check showed Vercel Hobby breaks four parts of our design (SQLite, scheduler, lock, 10 MB uploads), so it moved to the pilot.
- **Fly.io then looked like the winner,** until Railway was compared directly. With $5 a month not a concern ("it'll only be for the first month and I can disable it"), Byron picked Railway because it deploys on git push, much like Vercel, which he likes.
- **The outage risk is covered by our design:** while the app is unreachable Twilio stores inbound messages, and the catch-up job processes them when we're back ([inbound delivery](../investigations/twilio-inbound-delivery.md)). Late replies, not lost ones.

## Setup rules
- **Hobby plan, not Trial or Free:** both of those sleep, which would kill the scheduler.
- **Serverless (app sleeping) off** on the service.
- **One replica only:** the in-memory per-candidate lock and the SQLite file need it, and Railway doesn't allow replicas with a volume anyway.
- **Region EU West (Amsterdam).** Check it's selectable on Hobby at setup.
- **Volume mounted** for the SQLite file and uploads. Turn on scheduled backups if Hobby allows, and take a manual backup before hand-in.
- **No Railway-specific code:** the Dockerfile and settings work anywhere, so Fly is a straight swap.
- **Don't deploy on hand-in day** if it can be avoided: each redeploy has a short downtime.
- **A worker later is a second Railway service** from the same image. Volumes attach to one service only, so the volume blocks the worker: Postgres and the private photo bucket must be in place first ([scheduler](scheduler-in-app-due-items.md#moving-to-c-later), [uploads](document-upload-storage.md)).
- **Cancel after review if wanted:** deployments stop; volume data is deleted 60 days later.

## For production
- Suggest the client's own cloud in an EU region if they have one, matched to the [LLM hosting](llm-choice.md).
- Otherwise a paid always-on EU service with managed Postgres in the EU ([database](database-sqlite-sqlmodel.md)) and a private bucket. Vercel becomes a real option once turns are queue jobs.

## Risks
- Platform outage during review: candidate messages recovered by the catch-up job, but a reviewer would see a dead demo for the length of it. Fly is the fallback.
- Volume lost: one volume, back up before hand-in. See [risks](../risks.md).
