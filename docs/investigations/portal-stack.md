---
title: Recruiter portal stack and login
question: What should the mobile recruiter portal, upload page and login be built in, given two days and Claude Code?
date: 2026-12-27
strength: Moderate
status: settled
feeds_decisions: [../decisions/web-framework-fastapi.md, ../decisions/portal-ui-htmx.md, ../decisions/portal-login-password-session.md, ../decisions/document-upload-storage.md, ../decisions/agent-logic-independent-of-framework.md]
supersedes: none
superseded_by: none
---
# Recruiter portal stack and login

## At a glance
- **Question:** which stack builds a mobile-friendly recruiter portal, upload page and booking flow fastest and safest?
- **Answer:** FastAPI with Jinja2 templates and HTMX, one small CSS layer, as one service. Login is a hashed password plus a signed HttpOnly session cookie.
- **Why not the others:** Streamlit is weak on phones and only supports OIDC login. NiceGUI is fine but has a smaller code corpus, and Reflex is still pre-1.0. Django adds a second backend. React means two codebases in two days.
- **Confidence:** Strong on the Streamlit, HTMX and upload facts, Judgment on build speed and Claude Code fit.

## Comparison
| | FastAPI + Jinja + HTMX | Streamlit | NiceGUI / Reflex | Django + admin | React + FastAPI |
|---|---|---|---|---|---|
| Speed in 2 days | Fast | Fastest at first, slows on custom UI | NiceGUI fast, Reflex slower | Fast admin, second backend | Slowest |
| Mobile | Good, we control the markup | Weak | Fair to good | Desktop-first | Best |
| Login | Our choice | OIDC only | DIY | Built in | DIY |
| Looks to a reviewer | Product-like if styled | A data app | Decent | A back office | Most polished |
| Testing | Plain HTTP tests | Awkward | Moderate | Good | Two suites |
| Deploy | One service | Separate process | One process | Two services | Two services |

## Conclusions
- **Streamlit login is OIDC only,** with a 30-day cookie you can't change (Strong, [Streamlit auth](https://docs.streamlit.io/develop/concepts/connections/authentication)). Its columns stack on phones with no control (Moderate, [forum](https://discuss.streamlit.io/t/feature-request-mobile-st-columns-layout-control/117460)).
- **Phone camera upload needs no framework:** `<input type="file" accept="image/*" capture="environment">` opens the camera, and falls back to a file picker where `capture` is ignored (Strong, [MDN](https://developer.mozilla.org/en-US/docs/Web/HTML/Attributes/capture)). HTMX uploads take one attribute (Strong, [htmx](https://htmx.org/examples/file-upload/)).
- **NiceGUI is active** (3.14, June 2026) (Strong, [Zenodo](https://zenodo.org/records/21072921)). **Reflex is pre-1.0** (Moderate, [registry](https://www.ox.security/ox-radar/pypi/reflex/)).
- **fastapi-users is in maintenance mode,** so don't build on it (Strong, [PyPI](https://pypi.org/project/fastapi-users/15.0.3/)).
- **Session cookies must be Secure, HttpOnly and SameSite** (Strong, [OWASP](https://owasp.org/www-project-web-security-testing-guide/stable/4-Web_Application_Security_Testing/06-Session_Management_Testing/02-Testing_for_Cookies_Attributes)).
- **Magic links don't fit the demo:** they need an email provider and a token store, and reviewers couldn't log in easily (Judgment).
- **Server-rendered HTML with HTMX suits Claude Code:** small files, little JavaScript, many examples, plain HTTP tests (Judgment).

## Recommendation
- **Stack:** FastAPI + Jinja2 + HTMX, one CSS layer (Pico for speed, or Tailwind from the CDN for polish; not both).
- **Login:** argon2 or bcrypt password, recruiters seeded from config, signed session cookie (Secure, HttpOnly, SameSite=Lax), CSRF tokens on forms. SSO through Authlib is the upgrade path for a real client.
- **Upload page:** public link with a single-use signed token per candidate, native camera input, size and type checked on the server.
- **Mobile:** design at 375 px first, sticky action bar on the candidate card. "Call" is a `tel:` link. Messages go from the portal through the company number, not `wa.me` links, which would open the recruiter's personal WhatsApp ([recruiter portal](../decisions/recruiter-portal-and-whatsapp.md)).
- **Tests:** FastAPI TestClient for routes and login guards, a few Playwright checks at phone size.

## Risks
- Plain looks unless styled: give the queue and candidate card a design pass (Judgment).
- HTMX partials can sprawl: one template per component (Judgment).
- Licence photos are sensitive: store outside the static folder, serve only behind login, strip EXIF data (Judgment).
- Hand-rolled login is fine for a demo but labelled as such (Judgment).
- Some browsers ignore `capture`: test on a real iPhone and Android (Moderate, [MDN](https://developer.mozilla.org/en-US/docs/Web/HTML/Attributes/capture)).

## Sources
All accessed 2026-12-27, linked inline above. Also [Streamlit login scopes issue](https://github.com/streamlit/streamlit/issues/11703).

Not sourced: the React and Django points rest on general knowledge.
