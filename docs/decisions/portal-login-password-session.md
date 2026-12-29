---
title: Portal login with a password and a signed session cookie
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/portal-stack.md, ../investigations/sqladmin-vs-django-admin.md]
settings: [session_cookie_days, login_max_failures, login_lockout_minutes, hsts_max_age_days]
---
# Portal login with a password and a signed session cookie

Status: agreed by Byron on 28 Dec 2026 (option A, marked on the review page). SSO is the stated upgrade for a real client.

## How we got here (28 Dec)
- **Byron's question:** what do "argon2 hashes, Secure HttpOnly SameSite cookie, CSRF tokens on forms" mean, and how do they tie to the rest? They are the three security parts of A, each against a different attack:
  - **argon2 hashes:** we store a slow, scrambled fingerprint of each password, never the password. A leaked database gives no readable passwords.
  - **The cookie flags:** Secure (HTTPS only, can't be sniffed), HttpOnly (JavaScript can't read it, so injected code can't steal it), SameSite (not sent when another site triggers the request).
  - **CSRF tokens:** a hidden code on every form, so another site can't make a logged-in recruiter's browser submit one.
- **How it ties in:** the CSRF tokens are the one CSRF layer agreed for the portal, admin and upload form; the cookie is the one session the portal and SQLAdmin share; the admin and recruiter roles ride on that session, which is how the Test clock panel stays admin-only.
- **Agreed:** A. Standard and well tested, and secure enough for synthetic data.

## Where the secrets live
- The session signing key and the demo accounts' passwords are Railway variables, never in the repo ([hosting](hosting-railway-always-on.md), [logging and privacy](logging-security-privacy.md)). Recruiter names and roles are seeded from config; only their argon2 hashes are stored.
- The demo password goes in the hand-in notes for reviewers.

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

## Update: login lockout and HSTS (agreed by Byron, 28 Dec)
**TL;DR:** the portal build left two gaps. Byron asked for both to be closed; session revoking waits for the pilot.
- **Login lockout:** after `login_max_failures` (5) wrong passwords for one username within `login_lockout_minutes` (15), that username is refused for 15 minutes without the password being checked. A good login clears the count. Counted per username, not per IP, because many recruiters behind one office or proxy address could share an IP. Kept in memory, which suits the single always-on service; a restart clears it (Judgment).
- **HSTS:** every response tells the browser to use HTTPS only for this host for `hsts_max_age_days` (365). No `includeSubDomains`, since the Railway host is a subdomain we don't own.
- **Not now, the pilot:** revoking a session on the server. Today the session lives entirely in the signed cookie, so a stolen cookie works until it expires (7 days), though removing a recruiter from config cuts them off at once. Revoking needs a sessions table checked on every click. Worth it with real candidate data and SSO, not for synthetic data and one demo account (Judgment).

## Risks
- Low with synthetic data. Hand-rolled login must not reach real candidate data without SSO or a review. See [risks](../risks.md).
