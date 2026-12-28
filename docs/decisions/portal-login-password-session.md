---
title: Portal login with a password and a signed session cookie
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/portal-stack.md, ../investigations/sqladmin-vs-django-admin.md]
settings: [session_cookie_days]
---
# Portal login with a password and a signed session cookie

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** recruiters are seeded from config with argon2 password hashes. Login sets a signed session cookie (Secure, HttpOnly, SameSite=Lax) that lasts `session_cookie_days` (7). Every form has a CSRF token.
- **Why:** secure enough for synthetic data, no email provider, and reviewers can log in with a demo account.
- **Basis:** Evidence for the cookie rules (OWASP) and the magic-link drawbacks, Judgment for the pick ([portal stack](../investigations/portal-stack.md)).
- **What would change it:** a real client with an identity provider. Then SSO.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Password plus signed session cookie** | No external service; easy demo login; standard and testable | Hand-rolled, labelled demo-grade | Demos and small internal tools |
| B. Magic link by email | No passwords | Needs an email provider and deliverability; awkward for reviewers | Consumer apps |
| C. Google or Microsoft SSO (Authlib) | Best for a real client | Needs an identity tenant | The pilot |

## Chosen and why
**A** for the hand-in, labelled as demo-grade in the README.
- The demo account's password goes in the hand-in notes, never in the repo.
- Route tests check that every portal page and every upload file needs a session.

**For production:**
- Suggest Microsoft SSO if the client runs Microsoft 365, Google SSO if they run Google Workspace.
- Suggest keeping passwords plus a second factor if recruiters have no company accounts.
- We assumed no identity provider is known, so we chose passwords for the demo with SSO as the stated upgrade.

## Update: one CSRF layer covers the portal and the admin (agreed by Byron, 28 Dec)
- **Why it came up:** the admin panel is SQLAdmin ([web framework](web-framework-fastapi.md)), and SQLAdmin adds no CSRF token. It relies on SameSite=Lax cookies only (Evidence, [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)). The admin changes how the bot behaves, so it needs the same protection as the portal.
- **Chosen:** one CSRF middleware for the whole FastAPI app, so the portal and the admin are covered the same way. The admin uses the same login and session cookie as the portal. Library picked when the code starts (Judgment).
- **Left out on purpose:** the Twilio webhooks. They're checked by Twilio's signature instead ([logging and privacy](logging-security-privacy.md)), and CSRF doesn't apply to server-to-server calls.
- **Tests:** a form post without the token is refused, on a portal page and on an admin page.

**Added by the test clock design (28 Dec):** the Test clock panel is admin-only, and its buttons are form posts, so they carry the CSRF token like any other form. Each jump is written to the admin audit table ([sender interface](sender-interface-and-simulated-templates.md)).

## Risks
- Low with synthetic data. Hand-rolled login must not reach real candidate data without SSO or a review. See [risks](../risks.md).
