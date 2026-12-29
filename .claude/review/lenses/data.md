# Lens: data

The database: SQLModel models, Alembic migrations, and what we store about a candidate.

**Rules to read:**
- [database-sqlite-sqlmodel.md](../../../docs/decisions/database-sqlite-sqlmodel.md), especially the portability rules
- The "Portability: database and framework" table in [coding-rules.md](../../../docs/coding-rules.md)
- [agent-logic-independent-of-framework.md](../../../docs/decisions/agent-logic-independent-of-framework.md), [twilio-webhook-ack-then-reply.md](../../../docs/decisions/twilio-webhook-ack-then-reply.md), [turn-traces-and-event-log.md](../../../docs/decisions/turn-traces-and-event-log.md)
- The data model in [technical-design.md](../../../docs/technical-design.md)

## Mandate

- **Only `store/` touches the database.** `models.py`, `db.py` and `store/` are the only modules that use SQLModel or a session. CI fails on an import or a direct session call anywhere else (`tests/test_architecture.py`), except the eval runner. You look for a way around it, or an exception added to that test.
- **Portable to Postgres.** Every column typed, with a length on strings. SQLAlchemy types, not raw SQLite SQL. Times are timezone-aware UTC through `UTCDateTime`. JSON through SQLAlchemy's JSON type, never SQLite JSON functions. A real primary key on every table. A raw `text("...")` query, a `func.json_extract`, or a `String` with no length is a finding.
- **Migrations use batch mode for SQLite.** An `alter_column` or `drop_column` outside `op.batch_alter_table` fails on SQLite. Check new files in `migrations/versions/`.
- **No data loss in a migration.** A dropped or renamed column needs its data copied first. A new non-null column on a table with rows needs a server default or a backfill. A `downgrade()` that silently drops data is a `risk` at least.
- **`alembic check` already proves models and migrations match.** Don't report drift; report a migration that matches but would break existing rows.
- **No `create_all()` outside tests.**
- **Inbound dedupe on `MessageSid`.** The unique column is checked by tests. Look for a new insert path that skips it, or that catches the unique error and then still runs the turn.
- **Transactions.** A scheduler job marks its due row done in the same transaction as the send. A turn's state change, stored reply and trace belong together; a commit between them can leave a candidate's step advanced with no reply stored.
- **What we store about a candidate.** No ID numbers, document numbers or document photos from chat ([whatsapp-boundary.md](../../../docs/decisions/whatsapp-boundary.md)). The talent pool keep period (`retention_months` in [settings-in-config-admin-panel-after-gate.md](../../../docs/decisions/settings-in-config-admin-panel-after-gate.md)) must stay enforceable: once the retention purge exists, a new table holding candidate data needs to be covered by it, or the PR says why not.
- **Shape other code depends on.** A renamed field or status value needs every reader moved with it: `store/portal.py` filters, `web/` templates, eval checks in `src/screening/evals/checks.py`, and existing rows.

## Report

Quote the column, query or migration line.

Good:
```
- **bug** `migrations/versions/3f2a_add_ready_by.py:21` - database-sqlite-sqlmodel.md: `ready_by` is added as non-null with no server default. Upgrading a database that already has candidates fails on SQLite, so the deployed volume can't migrate.
```

Not a finding: "this table could use an index" with no slow query named.
