---
title: SQLite on a persistent volume, through SQLModel
status: proposed
date: 2026-12-27
basis: Judgment
backed_by: [../investigations/hosting.md, ../investigations/hosted-postgres-free-tiers.md]
settings: none
---
# SQLite on a persistent volume, through SQLModel

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** one SQLite file on the host's volume, in WAL mode, with SQLModel (SQLAlchemy plus Pydantic) for the models. Candidates, messages, bookings, due items and later setting overrides all live there.
- **Why:** zero setup, one file to back up, trivial to seed and reset with synthetic data. SQLModel keeps the same models usable on Postgres later.
- **Basis:** Judgment. Free managed databases pause or expire (Evidence, [hosting](../investigations/hosting.md)).
- **What would change it:** the pilot, or needing more than one machine.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. SQLite on a volume, SQLModel** | No extra service; fast; easy seed and reset; same models move to Postgres | One writer at a time (fine for the demo); one machine only | Demos and single-instance apps |
| B. Managed Postgres (Neon or Supabase, EU) | Production-grade, scales out | Free tiers pause or suspend; another account and network hop | The pilot |
| C. JSON files | Simplest possible | No queries for portal filters; easy to corrupt | Throwaway prototypes |

## Chosen and why
**A** for the hand-in. Gate 5 needs conversation and data saved across restarts, and the volume does that.

**For production:**
- Suggest the client's own managed Postgres if they already run one (AWS RDS, Azure, Cloud SQL), in the EU.
- Suggest Neon or Supabase in the EU if they have no preference.
- We assumed no stated cloud (as in [which LLM](llm-choice.md)), so we chose SQLite now with SQLModel to keep the move to Postgres a config change plus a migration.

## Risks
- Volume lost: one volume is one machine with no replication. Back up the database and uploads before hand-in. See [risks](../risks.md).
