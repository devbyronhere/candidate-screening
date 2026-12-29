---
title: One FastAPI service for the webhook, upload page, booking and portal
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/portal-stack.md, ../investigations/sqladmin-vs-django-admin.md]
settings: none
---
# One FastAPI service for the webhook, upload page, booking and portal

Status: agreed by Byron on 28 Dec 2026, as FastAPI plus SQLAdmin for the admin panel (see below). FastAPI is built. The admin panel is **not built yet** ([roadmap](../roadmap.md)), and SQLAdmin isn't in the app.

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
- **Chosen: FastAPI plus [SQLAdmin](https://github.com/smithyhq/sqladmin)** (Judgment, checked against its docs in [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)). It keeps the async core simple and would add an admin panel over our own tables behind our login (not built yet).
- **Updated 28 Dec:** Byron chose no live tuning ([settings as YAML](settings-yaml-pydantic.md)), so the admin will never edit anything that lives in `config/` (settings, stores, recruiters). It would show those read-only, and be used to browse and act on data: candidates, messages, traces, events and the admin audit log.
- **What we give up against Django admin** (Evidence, [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)):
  - no inline editing of a store's zones and vehicle rules on one page, and no editing straight from the list
  - no Spanish admin UI
  - no CSRF token, so our one CSRF layer would cover the admin too (agreed 28 Dec, [portal login](portal-login-password-session.md))
  - no user model or password reset, which our plan hand-built anyway
  - no history page; we would turn on its audit backend into our own table and add a read-only view
- **Not lost, which surprised us:** roles and groups, audit hooks, form errors from our Pydantic checks, search, filters, export, bulk actions, SQLModel and async. Pin the version, since it's still 0.x.
- **Would switch to Django if:** the client wants many admin users with fine-grained roles, or a self-serve Spanish back office run by their own staff.

## Long-term path: Django becomes the likely pick (Byron, 28 Dec)
**TL;DR:** FastAPI is right for a one-day MVP. For a long-term product, Django for the web and back office is the likely pick, because the reason for FastAPI goes away.

- **Why FastAPI now:** the riskiest part is the async chat turn, and in FastAPI it's a plain asyncio task inside the web app.
- **Why that fades:** a long-term product moves turns to a queue and worker anyway (option C in the [webhook decision](twilio-webhook-ack-then-reply.md), and the [pilot upgrade path](../technical-design.md#pilot-upgrade-path)). Once turns run in a worker, the web app only stores the message and queues the job, so Django's weaker async stops mattering.
- **What then pays off:** the back office is what grows (stores, recruiters, client staff in Spain and Mexico, roles, audit, password resets). Django's admin, auth, CSRF, inline editing and Spanish UI give that for free.
- **Would keep FastAPI long term if:** the product stays mostly the agent with a small back office, the team is already a FastAPI and Pydantic shop, or the client wants an API-first back end with its own front end.
- **Design rule that keeps the switch cheap:** the agent logic (extraction, state machine, reply checks, memory, matching) lives in plain Python modules with no framework imports. Routes and admin call them. Switching framework rewrites the routes and admin, not the agent.

**How Byron frames it in the interview** (agreed wording):
> "For a one-day MVP I picked FastAPI because the risky part is the async chat turn. If this became a long-term product, I'd expect to move turns to a queue and worker anyway. At that point Django's admin, auth and Spanish UI would pay for themselves, so I'd seriously consider Django for the web and back office, with the agent logic in plain Python modules that either framework can call."

## Risks
- Low. One process does everything, so a crash takes all of it down. The always-on [host](hosting-railway-always-on.md) restarts it. See [risks](../risks.md).
