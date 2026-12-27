---
title: One FastAPI service for the webhook, upload page, booking and portal
status: proposed
date: 2026-12-27
basis: Judgment
backed_by: [../investigations/portal-stack.md]
settings: none
---
# One FastAPI service for the webhook, upload page, booking and portal

Status: proposed, waiting on Byron's review in the technical decisions review page.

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

## Risks
- Low. One process does everything, so a crash takes all of it down. The always-on [host](hosting-fly-always-on.md) restarts it. See [risks](../risks.md).
