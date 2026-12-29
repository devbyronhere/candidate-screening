---
title: Railway against Fly.io for this app
question: With $5 a month not a concern, is Railway or Fly.io the better host for the hand-in?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/hosting-railway-always-on.md]
supersedes: none
superseded_by: none
---
# Railway against Fly.io for this app

## At a glance
- **Both run our design unchanged:** an always-on container, a volume for SQLite and uploads, a background turn and an in-process scheduler. Basis: Evidence.
- **Railway wins on deploys:** connect GitHub and push, the closest to Vercel, about 30 minutes to set up. Basis: Evidence plus Judgment on effort.
- **Fly wins on region and record:** Frankfurt (Railway's only EU region is Amsterdam), and no platform-wide outage found, against Railway's 8 hour total outage in May 2026. Basis: Evidence, the outage from a third-party report.
- **Cost is a wash:** Railway Hobby is $5 flat (worst case about $5.55); Fly is covered by its $5 free usage.
- **Strength:** Moderate. Docs read 28 Dec 2026; nothing deployed.

## Railway findings
| Topic | Finding | Source |
|---|---|---|
| Plans | Trial: $5 credit for 30 days, sleeps. Free: sleeps when idle. **Hobby: $5 a month including $5 of usage, card needed, always on**, 7 days of logs, 5 GB volume | [pricing](https://railway.com/pricing), [plans](https://docs.railway.com/reference/pricing/plans) |
| Over the credit | Charged the difference; an optional hard cap takes everything offline at the limit (minimum $10) | [plans](https://docs.railway.com/reference/pricing/plans), [cost control](https://docs.railway.com/pricing/cost-control) |
| Cancelling | Deployments stop; Hobby volume data deleted 60 days later | [FAQ](https://docs.railway.com/reference/pricing/faqs) |
| EU region | Amsterdam (EU West Metal) only, no Frankfurt. Hobby access assumed, not stated | [regions](https://docs.railway.com/reference/deployment-regions) |
| Sleep | Hobby is always on; keep the per-service Serverless setting off | [pricing](https://railway.com/pricing), [app sleeping](https://docs.railway.com/reference/app-sleeping) |
| Volumes | One per service, no replicas with a volume, "a small amount of downtime" on each redeploy | [volumes](https://docs.railway.com/reference/volumes) |
| Backups | Manual plus scheduled daily, weekly and monthly (6, 27, 89 days); whether Hobby can schedule them not stated | [backups](https://docs.railway.com/reference/backups) |
| Deploys | Dockerfile or Railpack (Python out of the box); opt-in PR environments | [Dockerfiles](https://docs.railway.com/builds/dockerfiles), [Railpack](https://docs.railway.com/reference/railpack), [environments](https://docs.railway.com/reference/environments) |
| Request limits | Up to 15 min with data flowing, uploads must finish in 5 min, 32 KB headers; no body cap published | [limits](https://docs.railway.com/networking/public-networking/specs-and-limits) |
| Terms | No Hobby commercial ban found; Pro recommended for commercial apps | [fair use](https://railway.com/legal/fair-use), [FAQ](https://docs.railway.com/reference/pricing/faqs) |
| Reliability | Several 2025 control-plane incidents; 19 May 2026 about 8 hours platform-wide, apps unreachable | [incident report](https://blog.railway.com/p/incident-report-oct-28th-2025), [InfoQ](https://www.infoq.com/news/2026/05/railway-gcp-account-outage/) |

**Cost for our setup:** RAM $10 per GB-month, CPU $20 per vCPU-month, volume $0.15 per GB-month, billed by use. Worst case 0.5 GB all month: $5.00 + about $0.40 + $0.15 = $5.55. Realistic: under the $5 credit, so $5.

## Side by side
| | Railway Hobby | Fly.io Free plan |
|---|---|---|
| Cost | $5 flat | About $0 (inside $5 free usage) |
| EU region | Amsterdam | Frankfurt |
| Always on | Default on Hobby | Turn auto-stop off |
| Volume, backups | 5 GB, scheduled backups up to 89 days | Daily snapshots, 5 days default (up to 60) |
| Deploy | Git push, dashboard, PR environments | `fly deploy`; git push needs a GitHub Action |
| Logs | 7 days | Not rechecked |
| Setup effort | About 30 min | About 1 to 2 h |
| Reliability | 8 h total outage May 2026 | Management outage Jan 2026, running apps stayed up |

## What the outages and redeploy downtime mean for us
Both are covered by the agreed webhook design. While the app is unreachable, Twilio stores the inbound messages, and our catch-up job lists and processes them once we're back ([inbound delivery](twilio-inbound-delivery.md)). Candidates get a late reply, not a lost one. A long outage during a reviewer's test would still look bad.

## Verdict
- **Suggest Railway if** a Vercel-like git-push setup and speed matter most, and Amsterdam is fine (it's in the EU, so GDPR is the same).
- **Suggest Fly if** Frankfurt matters, or you'd rather avoid Railway's 2026 outage record, at the cost of about an hour more setup.

## Not checked
Hobby access to Amsterdam; scheduled backups on Hobby; Railway's body size cap; PR environments per plan; Railway's full terms; whether billing is by use or by size; Fly's Frankfurt price, log retention and request limits.
