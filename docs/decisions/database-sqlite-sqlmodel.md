---
title: SQLite on a persistent volume, through SQLModel
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/hosting.md, ../investigations/hosted-postgres-free-tiers.md, ../investigations/hosting-fly-vs-vercel.md]
settings: none
---
# SQLite on a persistent volume, through SQLModel

Status: agreed by Byron on 28 Dec 2026: SQLite now, managed Postgres for the pilot (Supabase by default), with the portability rules below enforced in the build.

## At a glance
- **Decision:** one SQLite file on the host's volume, in WAL mode, with SQLModel (SQLAlchemy plus Pydantic) for the models. Candidates, messages, bookings and due items all live there (settings don't: they stay in `config/*.yaml` with no database overrides, [settings as YAML](settings-yaml-pydantic.md)), plus the [test clock](sender-interface-and-simulated-templates.md) offset (one row, so the webhook and scheduler read the same time and it survives a restart).
- **Why:** zero setup, one file to back up, trivial to seed and reset with synthetic data. SQLModel keeps the same models usable on Postgres later.
- **Basis:** Judgment. Free managed databases pause or expire (Evidence, [hosting](../investigations/hosting.md)).
- **What would change it:** the pilot, or needing more than one machine.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. SQLite on a volume, SQLModel** | No extra service; fast; easy seed and reset; same models move to Postgres | One writer at a time (fine for the demo); one machine only | Demos and single-instance apps |
| B. Managed Postgres (Supabase in the EU; Neon Free ruled out) | Production-grade, scales out | Supabase Free pauses if the app stops and has no backups; Neon Free runs out of compute in about 16.7 days with our scheduler; another account and network hop | The pilot |
| C. JSON files | Simplest possible | No queries for portal filters; easy to corrupt | Throwaway prototypes |

## Chosen and why
**A** for the hand-in. Gate 5 needs conversation and data saved across restarts, and the volume does that.

**For production:**
- Suggest the client's own managed Postgres if they already run one (AWS RDS, Azure, Cloud SQL), in the EU.
- Suggest Supabase in Frankfurt on a paid plan if they have no preference (no pause, with backups). Supabase has no Amsterdam region, and Frankfurt is its closest EU region to our [Railway](hosting-railway-always-on.md) host (Judgment). Neon Free is ruled out for our scheduler (see below); a paid Neon plan would also work, but Supabase is the default.
- We assumed no stated cloud (as in [which LLM](llm-choice.md)), so we chose SQLite now with SQLModel to keep the move to Postgres a config change plus a migration.

## How we got here (28 Dec)
- **Byron's worry:** "one machine only" sounded like the app would only run on his laptop, so reviewers couldn't use it. **Correction:** it means one *server*. The SQLite file sits on the always-on server (first planned as Fly in Frankfurt, now [Railway](hosting-railway-always-on.md) in Amsterdam), and reviewers use the app over the internet like any website. What SQLite can't do is serve two servers side by side, which only matters at pilot scale.
- **Supabase vs Neon, if hosted:** checked against their docs ([free tiers](../investigations/hosted-postgres-free-tiers.md)). Neon Free is out: our 60 s scheduler keeps it awake 24/7 and uses up its 100 CU-hours a month in about 16.7 days, so it would be suspended around mid-January. Supabase Free works (the scheduler's queries count as activity), but has no backups, needs the IPv4 pooler from our host (checked for Fly; assumed the same for Railway), and still pauses if the app ever stops. So if hosted, Supabase.
- **Why not Supabase right now:** the pause risk and a reminder to babysit it; no backups on Free; more setup on a tight deadline (an extra account, the pooler, a network hop).
- **Chosen:** the same pattern as the [web framework](web-framework-fastapi.md) and [portal](portal-ui-htmx.md): the simplest solid thing for tomorrow, built so the later move is cheap.

## The path
```
Hand-in:  SQLite file on the Railway server  (no extra account, no pause, nothing to babysit)
Pilot:    Postgres in Frankfurt              (Supabase is the likely pick; paid plan, so no pause and with backups)
Later:    the same Postgres under Django     (Django's preferred database)
```
- **Why the move is cheap:** SQLModel works with both, so moving is mostly a change of connection string plus copying the data across. Only the `store/` folder touches the database ([agent logic independent of the framework](agent-logic-independent-of-framework.md)), so the agent doesn't change. Django is happiest on Postgres, so the pilot step also sets up the Django move.
- **Supabase is the default host, not a fixed choice.** Under Django, Supabase is only a Postgres host (Django brings its own login and admin); Supabase Storage for uploads is the extra we'd still use. If the client already runs AWS, Azure or Google Cloud, use their managed Postgres in the EU instead. Our code doesn't care: it's standard Postgres behind one storage layer.
- **Paid Supabase** removes the pause and adds backups. Price not checked today (Assumption: about $25 a month).

## Name search ignores accents
**Status:** Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).

- **Decision:** each candidate has a `full_name_search` column with the name in lower case and no accents, written on every save. The portal's search folds what the recruiter types the same way.
- **Why:** half the names have an accent and recruiters won't type it. SQLite only lower-cases plain letters, so "álvaro" didn't even find "Álvaro", (Evidence, run on SQLite). Postgres lower-cases it but still keeps the accent (Judgment, not run).
- **Not:** folding in Python after the query. It breaks the list limit, since the filter would run on an already cut list.
- A migration adds the column and fills it for the candidates already there.
- **How we got here:** the first search used the database's own lower-casing, and the code review found it missed names with accents.

## Rules that keep the move cheap (enforced in the build)
These go into [coding rules](../coding-rules.md), each with how it's enforced.
1. **Migrations from day one** with Alembic, so the same table definitions build both SQLite and Postgres. No `create_all()` outside tests. On SQLite, foreign keys are off while they run, because changing a table means rebuilding it, and dropping the old one fails while other rows point at it. Every link is checked again at the end, and a broken one stops the start-up.
2. **No SQLite-only habits:** declare every column type and length, use SQLAlchemy types (not raw SQLite SQL), store times as timezone-aware UTC, use SQLAlchemy's JSON type rather than SQLite JSON functions, and give every table a real primary key.
3. **A CI run against Postgres before the pilot** catches anything that slipped through. **Not built yet:** CI only runs on SQLite today.
4. **Only `store/` touches SQLModel** (from the agent logic decision).

**Order of the pilot moves:** Postgres before the worker. A worker is a second service, a Railway volume can't be shared between services, and safe row claiming (`FOR UPDATE SKIP LOCKED`) needs Postgres ([scheduler](scheduler-in-app-due-items.md#moving-to-c-later)).

## Future stack, as planned
| Part | Hand-in | Long-term product |
|---|---|---|
| Web and back office | FastAPI (the SQLAdmin panel is [not built yet](../roadmap.md)) | Django + Django admin, if the back office grows |
| Settings | YAML, changed only by a push | Tunable in Django admin with history and permissions, starting from the YAML defaults ([settings](settings-yaml-pydantic.md)) |
| Recruiter portal | Jinja + HTMX | Same templates and HTMX, as Django views |
| Agent | Plain Python modules | Unchanged |
| Background turns | asyncio task | Queue and worker |
| Nudges and reminders | In-app tick over the due-items table ([scheduler](scheduler-in-app-due-items.md)) | Same worker; the table carries over |
| Database | SQLite on the Railway server | Managed Postgres in the EU (Supabase by default, or the client's cloud) |
| Uploads | Railway volume | Private bucket (Supabase Storage, or S3 or R2) |
| Monitoring | Our own traces | Sentry for errors and alerts, Langfuse for prompts and evals |

**How Byron frames it in the interview:**
> "SQLite on the server's disk for the hand-in, because it's zero setup and can't pause. SQLModel and migrations keep it portable, and the pilot moves to Postgres in Frankfurt, likely Supabase on a paid plan, which is also what a later Django move wants."
>
> "Long term I'd expect Django on managed Postgres in the EU. Supabase is my default host, but if the client already runs AWS or Azure I'd use their Postgres. The code doesn't care, because it's standard Postgres behind one storage layer."

## Risks
- Volume lost: one volume with no replication. Low impact for the hand-in, since it holds only synthetic test data and production moves to managed Postgres and a bucket (Byron, 28 Dec). Reseeding restores the demo. Whether Railway's volume backups come with our plan is [still to check](../open-questions.md). See [risks](../risks.md).
