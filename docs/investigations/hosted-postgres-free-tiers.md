---
title: Supabase Free against Neon Free for a demo that must stay up
question: If we use hosted Postgres for the hand-in, which free tier stays up for reviewers, given a scheduler that queries the database every 60 seconds?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/database-sqlite-sqlmodel.md, ../decisions/hosting-railway-always-on.md, ../decisions/document-upload-storage.md]
supersedes: none
superseded_by: none
---
# Supabase Free against Neon Free for a demo that must stay up

## At a glance
- **Supabase Free suits us, Neon Free doesn't** (Evidence). Our scheduler queries every 60 s, 24/7.
  - **On Neon** that keeps the compute awake, which uses up the 100 CU-hours a month in about 16.7 days. Then the database is suspended until the next month, around mid-January, when reviewers may open it.
  - **On Supabase** the same queries count as activity, so the project never pauses.
- **Supabase trade-offs:** no backups on Free, 500 MB, and use the IPv4 session pooler from Fly.
- **Main risk:** if the Fly app stops, nothing queries the database, and the project pauses after about a week until someone clicks Resume.
- **Strength:** Moderate. Docs and pricing read on 28 Dec 2026, nothing tried. Supabase's exact activity threshold isn't published.

## Supabase Free
| Item | Value | Source |
|---|---|---|
| Pause | After about 1 week of too little database activity; email warning a week before | [Pricing](https://supabase.com/pricing), [pausing docs](https://supabase.com/docs/guides/platform/free-project-pausing), [KB](https://supabase.com/kb/faqs/platform/free-project-pausing) |
| What counts | Database queries, API calls, app requests, dashboard visits. Idle connections don't (staff reply, not docs) | Same, plus [GitHub discussion](https://github.com/orgs/supabase/discussions/33121) |
| Restore | Dashboard, Resume project, within 1 year; time not documented | Pausing docs |
| Limits | 500 MB database, shared CPU and 500 MB RAM always on, 2 active projects, 5 GB egress | Pricing |
| Backups | None on Free | Pricing |
| Region | Frankfurt `eu-central-1` (pick it explicitly) | [Regions](https://supabase.com/docs/guides/platform/regions) |
| Connecting from Fly | Direct is IPv6 only; the shared pooler is IPv4. Use session mode (port 5432), which keeps prepared statements working with SQLAlchemy | [Connecting](https://supabase.com/docs/guides/database/connecting-to-postgres) |

Fly reaches IPv6 hosts ([changelog](https://fly.io/changelog/machines-ipv6-nat/)), but Frankfurt IPv6 egress failed for part of a day on 6 May 2026 ([forum](https://community.fly.io/t/ipv6-outbound-from-fra-to-public-aaaa-hosts-100-timeout-no-v6-default-route/27812)). So use the IPv4 pooler.

## Neon Free
| Item | Value | Source |
|---|---|---|
| Scale to zero | After 5 min idle, fixed on Free; wakes in a few hundred ms | [Scale to zero](https://neon.com/docs/introduction/scale-to-zero) |
| Compute | 100 CU-hours per project per month; smallest 0.25 CU | [Plans](https://neon.com/docs/introduction/plans) |
| Out of compute | Suspended until next billing period; data kept | Plans |
| Storage, history | 1 GB per project; 6 hours of restore history | Plans, [pricing](https://neon.com/pricing) |
| Region | Frankfurt `aws-eu-central-1` | [Regions](https://neon.com/docs/introduction/regions) |

**The arithmetic:** awake 24/7 at 0.25 CU is 0.25 × 24 × 31 = 186 CU-hours, against 100 allowed. The allowance lasts 400 hours, about 16.7 days.

## Not checked
- Supabase restore time, and what happens after the 1-year window.
- Supabase's exact activity threshold ("usually enough, not guaranteed").
- Neon's default autoscaling range on Free.
