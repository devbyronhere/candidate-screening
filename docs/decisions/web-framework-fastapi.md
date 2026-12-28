---
title: One FastAPI service for the webhook, upload page, booking and portal
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/portal-stack.md, ../investigations/sqladmin-vs-django-admin.md]
settings: none
---
# One FastAPI service for the webhook, upload page, booking and portal

Status: agreed by Byron on 28 Dec 2026, as FastAPI plus SQLAdmin for the admin panel (see below).

## At a glance
- **Decision:** one FastAPI app serves the Twilio webhook, the upload page, booking and the recruiter portal.
- **Why:** async by default, which suits background turns and Claude calls. Pydantic is built in, so the same models serve extraction and routes. Plain HTTP tests, and a huge example base for Claude Code.
- **Basis:** Judgment, informed by the [portal stack note](../investigations/portal-stack.md).
- **What would change it:** a client mandate for another stack.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. FastAPI** | Async fits Twilio and Claude calls; Pydantic shared with extraction; TestClient for every route | No built-in admin or login | API-heavy apps with some HTML |
| B. Flask | Very familiar | Sync by default; no Pydantic integration | Small sync apps |
| C. Django | Admin and auth for free | Heavier, its own ORM and patterns; async less natural | Data-heavy back offices |

## Chosen and why
**A.**
- One service is simpler to host, test and explain than two (Judgment).
- The missing login is small to add ([portal login](portal-login-password-session.md)). Don't build on fastapi-users, which is in maintenance mode (Evidence, [portal stack](../investigations/portal-stack.md)).
- Fits the [webhook pattern](twilio-webhook-ack-then-reply.md), the [portal UI](portal-ui-htmx.md) and the [in-app scheduler](scheduler-in-app-due-items.md).

## How we got here: Django looked again, FastAPI plus SQLAdmin chosen (28 Dec)
- **Byron's challenge:** Django's built-in admin and login would help later, above all for tuning settings in a browser. Is FastAPI's simplicity worth giving that up?
- **What Django would buy:** a mature admin (filters, search, inline editing of child rows, per-group permissions, change history), built-in users, sessions, CSRF and password reset, and a Spanish admin UI. It would turn the v2 "full admin panel" idea (sized L) into a small job.
- **What it would cost:** the riskiest part of our build, the background turn (two Claude calls, up to 60 s, holding message, lock per candidate), is a plain asyncio task in FastAPI but needs a worker or thread in Django, whose ORM is only partly async. It would also mean reworking three proposed decisions (SQLModel, the hand-built login, admin timing) a day before hand-in.
- **Chosen: FastAPI plus [SQLAdmin](https://github.com/smithyhq/sqladmin)** (Judgment, checked against its docs in [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)). It keeps the async core simple and adds an admin panel over our own tables (settings overrides, stores, recruiters) behind our login. That brings settings editing forward from v2 to after the gate, at low cost.
- **What we give up against Django admin** (Evidence, [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)):
  - no inline editing of a store's zones and vehicle rules on one page, and no editing straight from the list
  - no Spanish admin UI
  - no CSRF token, so we add Starlette CSRF middleware (proposed)
  - no user model or password reset, which our plan hand-built anyway
  - no history page; we turn on its audit backend into our own table and add a read-only view
- **Not lost, which surprised us:** roles and groups, audit hooks, form errors from our Pydantic checks, search, filters, export, bulk actions, SQLModel and async. Pin the version, since it's still 0.x.
- **Would switch to Django if:** the client wants many admin users with fine-grained roles, or a self-serve Spanish back office run by their own staff.

## Risks
- Low. One process does everything, so a crash takes all of it down. The always-on [host](hosting-fly-always-on.md) restarts it. See [risks](../risks.md).
