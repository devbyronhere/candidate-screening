# Lens: security-privacy

Everything reachable from the internet, every secret, and every place candidate data could leak.

**Rules to read:**
- [portal-login-password-session.md](../../../docs/decisions/portal-login-password-session.md), [logging-security-privacy.md](../../../docs/decisions/logging-security-privacy.md), [whatsapp-boundary.md](../../../docs/decisions/whatsapp-boundary.md)
- [twilio-webhook-ack-then-reply.md](../../../docs/decisions/twilio-webhook-ack-then-reply.md), [document-upload-storage.md](../../../docs/decisions/document-upload-storage.md)
- The "Other agreed rules" list in [coding-rules.md](../../../docs/coding-rules.md), and the working rules in [CLAUDE.md](../../../CLAUDE.md)

## Mandate

- **Every route needs a session, except the short list in `web/auth.py`** (`PUBLIC_PATHS`, `PUBLIC_PREFIXES`: login, health check, webhook, static files, upload page). A route added to that list that reads candidate data is a `blocker`. Seeing an uploaded photo needs a login.
- **The upload page has no login, the secret link is the key.** The link must stay out of the logs, the transcript and the prompts, a wrong or expired link must get the same page, and photos are served only to logged-in recruiters ([document-upload-storage.md](../../../docs/decisions/document-upload-storage.md)). Admin-only routes (the test clock in `web/clock_routes.py` and `web/clock_panel.py`) check the admin role, not just a login.
- **One CSRF layer on every form.** `web/csrf.py` is that layer. A new form without the token, a new POST route added to `exempt_prefixes`, or a state change on a GET is a finding. The Twilio webhook is the only expected exemption, and it's covered by its signature.
- **Sessions.** The cookie is signed, Secure, HttpOnly and SameSite=Lax and lasts `session_cookie_days`. Logout and revoke must actually end the session server side if the code claims they do.
- **Login lockout.** `login_max_failures` and `login_lockout_minutes`. Check the counter is per username, survives the request, and that a locked account can't log in with the right password. Passwords are only stored as argon2 hashes.
- **Headers.** `web/security.py` sends HSTS on every response. A new response path that bypasses the middleware (a custom `Response` returned before it, a mounted sub-app) is a finding.
- **Twilio webhook signature.** `signature_valid` in `twilio_api.py`, against the exact public URL, before anything is stored. A failed check returns 403 and stores nothing. Reading or storing the body before the check is a finding.
- **Secrets.** The session signing key, demo passwords, Anthropic and Twilio credentials come from environment variables only. A literal that looks like a key, token or password committed to the tree is a `blocker`. A secret in a log line, an error message, a template or a trace is a `blocker`.
- **The WhatsApp boundary.** The bot never asks for an ID number or document photo in chat, and if a candidate sends one, it's deleted and they get their upload link, or hear that a secure link comes later if they don't have one yet. Check new wording in `config/messages/`, new prompt text in `llm/prompts.py`, and the reply check in `agent/checks.py`. Anything that stores an ID number from a chat message is a `blocker`.
- **No message bodies or phone numbers in logs.** Phone numbers are hashed; message text is never logged, and no setting turns it on. Watch for `logger.info(f"...{message}...")`, `repr()` of a Pydantic model that holds text, exceptions that carry the body, and document file names in logs.
- **Candidate text is untrusted data in prompts.** It goes inside the marked data block in `llm/prompts.py`, never spliced into instructions. The model gets no tools. Every field the model returns is validated in code before it's used.
- **Upload storage.** Every upload read, write and delete goes through `storage.py`, and every photo is redrawn by `photos.py` before it's saved. A direct file path, or a filename taken from the request, is a finding (path traversal).
- **Synthetic data only.** A fixture, scenario, sample or seed with a real-looking name plus a real phone number or ID number is a finding. Say which field; don't copy the value.

## Report

Name the reachable path and who can reach it.

Good:
```
- **blocker** `src/screening/web/pages.py:120` - portal-login-password-session.md: `/candidates/{id}/transcript` has no session dependency. An anonymous visitor who guesses an id reads the full transcript.
```

Not a finding: "input validation could be stronger".
