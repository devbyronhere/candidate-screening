"""Alembic environment. Uses the app's own engine, so SQLite gets the same pragmas as at runtime,
and batch mode, so ALTER TABLE works on SQLite."""

from __future__ import annotations

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlmodel import SQLModel

import screening.models  # noqa: F401  (registers the tables on SQLModel.metadata)
from screening.db import make_engine
from screening.models import UTCDateTime
from screening.settings import load_settings

target_metadata = SQLModel.metadata


def _url() -> str:
    """The app's own database, or a scratch one from ``alembic -x url=sqlite:///...``. Never an
    environment variable: the app wouldn't read it, so the two could use different files."""
    return context.get_x_argument(as_dictionary=True).get("url") or load_settings().database_url


def _render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    """Write our UTC column type as a plain timezone-aware DateTime in migrations."""
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        render_item=_render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(load_settings(), _url())
    sqlite = engine.dialect.name == "sqlite"
    with engine.connect() as connection:
        if sqlite:
            # Batch mode rebuilds a table by dropping the old one, which SQLite refuses while
            # other rows point at it. The pragma does nothing inside a transaction, so commit.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            render_item=_render_item,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        if sqlite and (broken := connection.exec_driver_sql("PRAGMA foreign_key_check").all()):
            tables = sorted({str(row[0]) for row in broken})
            raise RuntimeError(f"rows point at missing rows after migrating, in {tables}")
    engine.dispose()  # the connection above still has foreign keys off


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
