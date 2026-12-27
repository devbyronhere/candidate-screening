---
title: Recruiter portal in Jinja templates and HTMX
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/portal-stack.md]
settings: none
---
# Recruiter portal in Jinja templates and HTMX

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** server-rendered Jinja pages in the FastAPI app, HTMX for filters and actions, one small CSS layer (Pico for speed, or Tailwind from the CDN for polish, not both).
- **Why:** one service, real mobile HTML, native camera upload, plain HTTP tests, and the stack Claude Code writes most reliably.
- **Basis:** Evidence for the Streamlit, HTMX and upload facts, Judgment for build speed ([portal stack](../investigations/portal-stack.md)).
- **What would change it:** the client wanting a long-lived product with its own front-end team. Then option D.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. FastAPI + Jinja + HTMX** | One service; full control of mobile layout; plain HTTP tests; little JavaScript | Plain unless styled; partials can sprawl | Internal tools that must work on phones, built fast |
| B. Streamlit | Fastest first screen | Weak on phones, columns stack with no control; login is OIDC only; looks like a data app | Desktop dashboards |
| C. NiceGUI or Reflex | No HTML or JS | Smaller example base; Reflex still pre-1.0 | Python teams avoiding front-end work |
| D. React or Next.js plus a FastAPI API | Most polished | Two codebases and deploys in two days | Long-lived products with a front-end team |

## Chosen and why
**A.** Gate 7 is the first thing a reviewer clicks, and recruiters use phones ([recruiter portal](recruiter-portal-and-whatsapp.md)).
- Design at 375 px first, sticky action bar on the candidate card.
- "Call" is a `tel:` link. Messages go from the portal through the company number, never `wa.me` links.
- Camera upload is plain HTML (`capture="environment"`), so the [upload page](document-upload-storage.md) needs no framework (Evidence).
- One template per component to stop partials sprawling.
- A few Playwright checks at phone size on top of TestClient tests.

## Risks
- Looks plain: give the queue and the candidate card a real design pass. See [risks](../risks.md).
