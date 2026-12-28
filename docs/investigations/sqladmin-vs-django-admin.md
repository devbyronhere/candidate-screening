---
title: SQLAdmin against Django admin, for our admin panel
question: What would we give up by using SQLAdmin on FastAPI instead of switching to Django for its admin?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/web-framework-fastapi.md, ../decisions/settings-in-config-admin-panel-after-gate.md, ../decisions/portal-login-password-session.md, ../decisions/agent-logic-independent-of-framework.md]
supersedes: none
superseded_by: none
---
# SQLAdmin against Django admin, for our admin panel

## At a glance
- **SQLAdmin fits better than expected.** Version 0.34.0 (14 Dec 2026) is actively maintained, BSD licensed, works with SQLModel and async SQLite, and now ships roles and groups, an audit log backend and form errors from our own validation. Basis: Evidence.
- **Real gaps for us:** no inline editing of child rows, no editing from the list page, no CSRF token, no Spanish UI, no user model or password reset, no history page. Basis: Evidence.
- **Strength:** Moderate. Read from docs and source on 28 Dec 2026; no code run. The project moved from `aminalaee` to [smithyhq/sqladmin](https://github.com/smithyhq/sqladmin), docs at [smithyhq.github.io/sqladmin](https://smithyhq.github.io/sqladmin/).

## Comparison
| Need | SQLAdmin 0.34 | Django admin | Hurts us? |
|---|---|---|---|
| Settings edited with Pydantic checks | Raise `ModelValidationError` in `on_model_change`; errors show under the field, nothing saved | Django forms `clean()` | No |
| Who changed what | Opt-in `audit_backend` writing to our own table (action, user, record, submitted values, time). No history page, and no before and after diff | `LogEntry` plus a History page per record | Small: a read-only view over our table |
| Roles | `AuthorizationBackend` per action, plus `contrib.rbac` groups with a permission screen | Groups and per-model permissions | No |
| Users and passwords | Login backend only; no user model, hashing or reset (a cookbook page covers hashing) | All built in | Small: was hand-built in our plan anyway |
| Store with its zones and vehicle rules on one page | No inlines (upstream requests open); related rows via select fields, children in their own view | Tabular and stacked inlines | Some: more clicks for ops |
| Quick edits on many rows | No list-page editing; bulk `@action` yes | `list_editable` | Minor |
| Search, filters, sort, export, import | All present (CSV and JSON export, CSV import; change hooks don't run on import) | All present | No |
| CSRF | No token; relies on SameSite=Lax cookies | Built in, on by default | Covered: one CSRF middleware for the admin and portal (agreed 28 Dec, [portal login](../decisions/portal-login-password-session.md)) |
| Spanish UI | Ships az, de, en, fr, ja, ru, tr only | es and es_MX ship | Only if client staff run the admin |
| Maturity | 0.x, breaking notes each release | Very mature | Pin the version |

Sources (read 28 Dec 2026): SQLAdmin docs pages [authentication](https://smithyhq.github.io/sqladmin/authentication/), [authorization](https://smithyhq.github.io/sqladmin/authorization/), [configurations](https://smithyhq.github.io/sqladmin/configurations/), [audit logging](https://smithyhq.github.io/sqladmin/cookbook/audit_logging/), [internationalization](https://smithyhq.github.io/sqladmin/internationalization/); [PyPI](https://pypi.org/project/sqladmin/); Django [admin docs](https://docs.djangoproject.com/en/stable/ref/contrib/admin/) and [CSRF](https://docs.djangoproject.com/en/stable/howto/csrf/).

## Not checked
- The rbac mixins with SQLModel (documented with plain SQLAlchemy).
- Whether a third-party Spanish catalog exists.
- No code run.
