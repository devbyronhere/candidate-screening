---
title: Agent logic stays free of the web framework and the database code
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/sqladmin-vs-django-admin.md, ../investigations/portal-stack.md]
settings: none
---
# Agent logic stays free of the web framework and the database code

Status: agreed by Byron on 28 Dec 2026, as part of planning a later move to Django.

## At a glance
- **Decision:** the agent (extraction, state machine, reply checks, memory, matching, outcomes) imports neither FastAPI nor the database models. It works on plain Pydantic objects. A few small storage functions load and save them.
- **Why:** if this becomes a long-term product we expect to move the web and back office to Django ([web framework](web-framework-fastapi.md)). With this rule, a move rewrites the routes, the admin and the storage functions, never the agent.
- **Cost today:** none beyond discipline. It also makes the agent easier to unit test, since tests need no database or web app.
- **Basis:** Judgment.

## The rule in the code
- `src/screening/agent/` and `src/screening/llm/` never import `fastapi`, `sqlmodel` or `models.py`.
- They take and return Pydantic objects: the candidate's fields and memory in, the next step and updates out.
- `src/screening/store/` holds the storage functions (load candidate, save turn, save memory changes). Only these touch SQLModel.
- Routes, the webhook, the scheduler and the admin call the agent through those functions.
- A lint check (ruff's banned-imports rule, or a small test) fails the build if the agent imports the framework or the models.

## How a move to Django would go
1. **Pilot first:** turns move to a queue and worker, and the database to Postgres. Needed anyway.
2. **Django alongside FastAPI,** on the same database. Django can generate its models from the existing tables.
3. **Django admin replaces SQLAdmin** for ops staff: inline editing of a store's rows, Spanish UI, roles, history.
4. **Port the recruiter portal:** routes become Django views; the templates and HTMX carry over almost as-is ([portal UI](portal-ui-htmx.md)).
5. **Decide on the webhook:** move it into Django (it only stores the message and queues a job) or keep a small FastAPI service. Both are common.
6. **Rewrite `store/`** for the Django ORM. The agent doesn't change.

One step at a time, no big-bang rewrite.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Agent on plain objects, storage functions in between** | Framework or ORM swap leaves the agent alone; fast unit tests | A thin extra layer to keep tidy | Code that may outlive its framework |
| B. Agent reads and writes SQLModel objects directly | Fewer files today | A move to Django rewrites the agent too | Throwaway prototypes |

## What would change it
- A firm decision never to leave FastAPI. Even then, the testing benefit keeps the rule worth having.
