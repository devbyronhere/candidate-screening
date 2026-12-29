---
title: Recruiter portal in Jinja templates and HTMX
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/portal-stack.md]
settings: none
---
# Recruiter portal in Jinja templates and HTMX

Status: agreed by Byron on 28 Dec 2026, for the reasons below plus portability to Django, which is planned for the future.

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
- Design at 375 px first. A sticky action bar on the candidate card is not built yet.
- "Call" is a `tel:` link. Messaging a candidate from the portal is not built yet ([roadmap](../roadmap.md)). It would go through the company number, never `wa.me` links.
- Camera upload is plain HTML (`capture="environment"`), so the [upload page](document-upload-storage.md) needs no framework (Evidence).
- One template per component to stop partials sprawling.
- Tested with TestClient. Playwright checks at phone size are not built yet.

**Candidate lists on a phone (Byron asked for this, 29 Dec):** the table was hard to use on a phone, so below 1024 px each candidate is a card. It shows the name, the status and **To review** when it applies. **More information** opens the rest, with empty fields left out.
- **Why 1024 px:** the table needs about 880 px. Below 1024 px the page gives it 700 or less.
- **Why `<details>`:** the browser opens it, so it works without JavaScript, with a keyboard and with a screen reader. A small script only keeps it open when a filter refreshes the list.
- **One source:** the table and the cards take every value from the same template macro, so they can't drift. The cost is that the page carries each value twice, with one copy hidden.
- **Default taken, Byron to confirm:** on **To review**, whose table has no status column, the card also shows the status, and **Overdue** when it's late.

**Added by the test clock design (28 Dec):** when `test_clock_enabled` is on, admins see a **Test clock** panel (Next event, presets, a custom amount, Reset) and every page shows a banner with the offset, such as "Test clock: +25 h". Simulated template sends appear in the transcript labelled **Simulated**, with the text, category and cost ([sender interface](sender-interface-and-simulated-templates.md)). Recruiters don't see the panel.

## Also chosen for portability to Django (Byron, 28 Dec)
- **The situation we're simulating:** a deadline tomorrow, then improve, with a later move of the web and back office to Django if this becomes a real product ([web framework](web-framework-fastapi.md)).
- **Why A ports best:** Django templates look almost the same as Jinja, and Django can run Jinja directly. HTMX is widely used with Django. So templates and HTMX carry over, and only the routes become Django views.
- **The others:** Streamlit, NiceGUI and Reflex are dead ends in a Django move and would be rewritten. React or Next would survive, since it only talks to an API, but costs two codebases now.
- **Django admin is not the portal.** After a move, Django admin does the job planned for SQLAdmin (not built yet), for ops staff (settings, stores, recruiters). Recruiters keep this custom portal, because Django itself says its admin isn't meant to be an app's front end.
- **How the move goes, step by step:** [agent logic independent of the framework](agent-logic-independent-of-framework.md).

## Risks
- Looks plain: give the queue and the candidate card a real design pass. See [risks](../risks.md).
