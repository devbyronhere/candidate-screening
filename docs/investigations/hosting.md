---
title: Hosting for the demo and a pilot
question: Where should the demo run so Twilio's webhook always gets a fast answer, data survives, and it costs near zero?
date: 2026-12-27
strength: Moderate
status: settled
feeds_decisions: [../decisions/hosting-railway-always-on.md, ../decisions/database-sqlite-sqlmodel.md, ../decisions/scheduler-in-app-due-items.md, ../decisions/twilio-webhook-ack-then-reply.md, ../decisions/document-upload-storage.md]
supersedes: none
superseded_by: none
---
# Hosting for the demo and a pilot

## At a glance
- **Question:** where can a FastAPI app run with a public HTTPS webhook, a small database, photo storage and a background scheduler, always on, near free, in the EU?
- **Answer:** one always-on Fly.io machine in Frankfurt, with SQLite and uploads on a Fly volume and an in-app scheduler. Fallback: Railway Hobby ($5 a month). Local development through a tunnel.
- **Why:** free tiers that sleep (Render, Koyeb, Hugging Face) take longer to wake than Twilio's 15 second timeout, and several wipe files on restart.
- **Confidence:** Strong on the timeout and sleep rules, Moderate on Fly's free plan (new in November 2026).

## Comparison
| Platform | Cheapest | Sleeps | Persistent disk | Scheduler | EU |
|---|---|---|---|---|---|
| Fly.io | Free plan, $5 usage a month | Optional, can stay on | Volumes | In-app | Frankfurt, Amsterdam |
| Railway | Hobby $5 a month | Hobby always on | 5 GB | Cron | EU West |
| Render | Free | After 15 min, about 1 min to wake | Not on free | No free workers | Frankfurt |
| Koyeb | 1 free instance | After 1 h, can't turn off | Not confirmed | Not confirmed | Frankfurt |
| Cloud Run | Generous free quota | Scales to zero unless paid | None | Cloud Scheduler | Belgium |
| Vercel (Python) | Hobby free | Low cold starts | None | Cron once a day on Hobby | Selectable |
| Hugging Face Spaces | Free CPU (may need PRO now) | After 48 h | Ephemeral | No | Not stated |
| PythonAnywhere | Free | No | Yes | Limited | Yes, but ASGI in beta and outbound calls blocked on free |
| ngrok, Cloudflare Tunnel | Free | Needs a laptop on | Laptop | Laptop | n/a, development only |

## Conclusions
- **Twilio waits 15 seconds and retries once,** so a sleeping server misses the first message after a quiet spell (Strong, [Twilio](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides)).
- **Render free is out:** about 1 minute to wake, no disk, free Postgres expires after 30 days, which could land mid-review (Strong, [Render](https://render.com/docs/free)).
- **Fly's free plan can run one small always-on machine with a volume** (Moderate, new plan, check the bill after deploy, [Fly](https://fly.io/changelog/introducing-the-free-plan.md)).
- **Railway Hobby** gives an always-on service and a 5 GB volume for $5, card required (Moderate, [Railway](https://docs.railway.com/pricing/plans)).
- **Vercel Hobby cron runs once a day,** too rare for nudges (Strong, [Vercel](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing)).
- **Quick tunnels** give a random URL with no uptime promise, fine for development only (Strong, [Cloudflare](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/)).
- **Free managed databases pause or expire:** Supabase pauses after a week idle, Neon suspends after 5 minutes but resumes fast ([Supabase](https://supabase.com/pricing), [Neon](https://neon.com/pricing)).
- **Free object storage:** Cloudflare R2 gives 10 GB with no egress fees ([R2](https://developers.cloudflare.com/r2/pricing/)).

## Recommendation
- **Demo:** one Fly.io machine in Frankfurt, always on (`min_machines_running = 1`, auto-stop off). SQLite and uploads on a Fly volume, APScheduler in the app, secrets in `fly secrets`. Fallback Railway Hobby with the same setup. Develop locally with a tunnel.
- **Update 28 Dec:** the free tiers were checked in more depth in [Supabase vs Neon free tiers](hosted-postgres-free-tiers.md). Neon Free doesn't fit our 60 s scheduler, and Supabase is now the default pilot database.
- **Pilot:** a paid always-on EU instance, Postgres from Neon or Supabase in the EU (now Supabase by default, see the update above), photos in a private EU bucket with signed links, and nudges in a separate worker so a web restart doesn't drop them.

## Risks
- **Slow replies vs Twilio's 15 s:** answer the webhook straight away and send the reply through Twilio's API afterwards, so a slow model call never times out. Set a Twilio fallback URL.
- **Ephemeral disks** on Render free, Cloud Run, Vercel and Hugging Face wipe SQLite and uploads.
- **Free tiers expiring mid-review:** pick something that stays up for at least two weeks after 29 Dec.
- **One Fly volume is one machine:** no replication, so back up before hand-in.

## Sources
All accessed 2026-12-27, linked inline above. Also [Fly cost management](https://fly.io/docs/about/cost-management/), [Koyeb scale to zero](https://www.koyeb.com/docs/run-and-scale/scale-to-zero), [Cloud Run pricing](https://cloud.google.com/run/pricing), [Vercel Python](https://vercel.com/docs/functions/runtimes/python), [HF Spaces storage](https://huggingface.co/docs/hub/spaces-storage), [PythonAnywhere FastAPI](https://help.pythonanywhere.com/pages/FastAPI), [ngrok limits](https://ngrok.com/docs/pricing-limits/free-plan-limits).

Searched and found nothing: an official 2026 Render Starter price, Cloud Run cold start times, Koyeb free volumes or cron, Neon's regions, an R2 EU jurisdiction, official confirmation of the Hugging Face free tier change.
