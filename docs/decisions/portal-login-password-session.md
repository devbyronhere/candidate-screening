---
title: Portal login with a password and a signed session cookie
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/portal-stack.md, ../investigations/sqladmin-vs-django-admin.md]
settings: [session_cookie_days, login_max_failures, login_lockout_minutes, login_max_parallel_checks, hsts_max_age_days]
---
# Portal login with a password and a signed session cookie

Status: agreed by Byron on 28 Dec 2026 (option A, marked on the review page). SSO is the stated upgrade for a real client.

## How we got here (28 Dec)
- **Byron's question:** what do "argon2 hashes, Secure HttpOnly SameSite cookie, CSRF tokens on forms" mean, and how do they tie to the rest? They are the three security parts of A, each against a different attack:
  - **argon2 hashes:** we store a slow, scrambled fingerprint of each password, never the password. A leaked database gives no readable passwords.
  - **The cookie flags:** Secure (HTTPS only, can't be sniffed), HttpOnly (JavaScript can't read it, so injected code can't steal it), SameSite (not sent when another site triggers the request).
  - **CSRF tokens:** a hidden code on every form, so another site can't make a logged-in recruiter's browser submit one.
- **How it ties in:** the CSRF tokens are one layer for the portal and the upload form, and the admin panel too once it's built; the admin panel would share the portal's session cookie; the admin and recruiter roles ride on that session, which is how the Test clock panel stays admin-only.
- **Agreed:** A. Standard and well tested, and secure enough for synthetic data.
- **Turning point on sessions (reason agreed 29 Dec 2026, Byron is reviewing it on the decisions review page and may change it):** revoking was first left for the pilot, then built the same day, because a copied cookie working for 7 days isn't acceptable, even on a demo.

## Where the secrets live
Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).

- **The session signing key** is a Railway variable, never in the repo ([hosting](hosting-railway-always-on.md), [logging and privacy](logging-security-privacy.md)). There's no way to start without one: a local run makes a random one on the command line. The old `PORTAL_LOCAL_DEV` switch is gone, since a switch that loosens security can end up on in a deploy.
- **Recruiters live in config** (`config/portal.yaml`): name, role and the argon2 hash of the password. The password itself is nowhere in the repo or on Railway.
- **The demo hash is public if the repo is**, so the demo password is long and random. Guessing it from an argon2 hash isn't practical, and the data behind it is synthetic (Judgment).
- The demo password goes in the hand-in notes for reviewers.
- **How we got here:** the code review questioned the local-dev switch, and found the hash in config while this page still said demo passwords were Railway variables. We dropped the switch and changed the page: only the hash is in the repo, behind a long random password. Moving it out would add a setup step for little gain on synthetic data.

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
**The admin panel is not built yet** ([roadmap](../roadmap.md)). The CSRF layer is, and covers the portal and the upload form.

- **Why it came up:** the plan for the admin panel is SQLAdmin ([web framework](web-framework-fastapi.md)), and SQLAdmin adds no CSRF token. It relies on SameSite=Lax cookies only (Evidence, [SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)). An admin page acts on candidate data, so it needs the same protection as the portal.
- **Chosen:** one CSRF check for the whole FastAPI app, written by us (`web/csrf.py`), so the admin will be covered the same way. The admin will use the same login and session cookie as the portal (Judgment).
- **Left out on purpose:** the Twilio webhooks. They're checked by Twilio's signature instead ([logging and privacy](logging-security-privacy.md)), and CSRF doesn't apply to server-to-server calls.
- **Tests:** a form post without the token is refused.

**Added by the test clock design (28 Dec):** the Test clock panel is admin-only, and its buttons are form posts, so they carry the CSRF token like any other form. Each jump is written to the event log ([sender interface](sender-interface-and-simulated-templates.md)).

## Update: login lockout and HSTS (agreed by Byron, 28 Dec)
**TL;DR:** the portal build left two gaps. Byron asked for both to be closed. Session revoking was first left for the pilot, then built the same day (next section).
- **Login lockout:** after `login_max_failures` (5) wrong passwords for one username within `login_lockout_minutes` (15), that username is refused for 15 minutes without the password being checked. A good login clears the count. Counted per username, not per IP, because many recruiters behind one office or proxy address could share an IP. Kept in memory, which suits the single always-on service; a restart clears it (Judgment). Each try counts before its password is checked, so a burst sent at once gets no extra guesses, and it runs on real time, so a test clock jump can't end a lockout.
- **HSTS:** every response tells the browser to use HTTPS only for this host for `hsts_max_age_days` (365). No `includeSubDomains`, since the Railway host is a subdomain we don't own.
- **Built 28 Dec (Byron's call):** revoking a session on the server. It was first left for the pilot, since the session lived entirely in the signed cookie and a copied cookie worked until it expired. Byron asked for it now. How it works is in the next section.

### Only a few password checks at once (added 29 Dec, default taken)
An argon2 check uses 64 MiB, and the lockout is per username, so a flood of made-up usernames ran about 40 checks at once and took 3.3 GB in a local test. The bot shares that memory. Now `login_max_parallel_checks` (2) run at a time and the rest wait their turn, without holding up the rest of the portal.

### Known cost: anyone can keep the demo account locked
**Accepted for the demo (29 Dec, default taken, Byron to review).**
- **The problem:** the demo username is public, in `config/portal.yaml`. Five wrong passwords every 15 minutes keep it locked, even for someone with the right password. It's the only account, so reviewers couldn't log in.
- **Why we live with it:** the other choice is unlimited guesses. Someone would have to target a demo with synthetic data, and it opens nothing to them.
- **If it happens:** restart the service, which clears the count, or add a second recruiter to the config.
- **For a real client:** SSO, where the identity provider handles this.

## Update: sessions can be revoked on the server (Byron's call, 28 Dec)
**TL;DR:** a login now stores a row in a `portal_session` table and the cookie holds only its random id. Every click looks the row up, so logout, "Log out everywhere" and expiry really end a session, even for a copied cookie. No new settings.

```
login ──► new random id ──► sha256(id) stored in portal_session ──► id (plus CSRF token) in the signed cookie
click ──► id from cookie ──► row found, not revoked, younger than session_cookie_days? ──► recruiter still in config? ──► page
logout ──► this row revoked          "Log out everywhere" ──► every row of this recruiter revoked, logged as an event
```

- **The table:** `id_hash` (sha256 of the id, the primary key), `username`, `created_at`, `revoked_at`, with UTC times and typed lengths. Only the hash is stored, so a leaked database gives no live sessions (Judgment, standard practice).
- **The id:** `secrets.token_urlsafe(32)`, fixed in code like the CSRF token, since it's a security floor, not tuning.
- **Lifetime:** a session ends `session_cookie_days` (7) after login, active or not. The cookie's own max-age stays as a second limit (Judgment: a copied cookie can't be kept alive by using it).
- **Real time, not the test clock:** sessions are timed on the system clock, so jumping the demo's test clock a week forward doesn't log everyone out (Judgment).
- **"Log out everywhere":** a button in the portal header, a CSRF-protected POST to `/logout-everywhere`. It revokes every session of the current recruiter, this one included, and writes a `logout_everywhere` event with how many it ended.
- **Removing a recruiter from config** still cuts them off on their next click: the row is found, but the username no longer is.
- **No `last_seen_at`:** keeping it would mean a database write on every click, and nothing reads it yet. Expiry runs from `created_at`. Add it, throttled by a setting, if a "your sessions" list is ever wanted (Judgment).
- **Cost:** one primary-key read per request. Fine for one always-on service on SQLite or Postgres (Judgment).
- **Old cookies:** a cookie from before this change has no session id, so it simply means logged out.
- **Logging in again** ends the session that browser had, so a copy of the old cookie dies too.
- **Tests** in `tests/test_web.py`: a copied cookie stops working after logout and after a new login, "Log out everywhere" ends other sessions of that recruiter only and needs the CSRF token, an expired session is refused, a test clock jump doesn't expire one, and the id is stored hashed.

## Risks
- Low with synthetic data. Hand-rolled login must not reach real candidate data without SSO or a review. See [risks](../risks.md).
