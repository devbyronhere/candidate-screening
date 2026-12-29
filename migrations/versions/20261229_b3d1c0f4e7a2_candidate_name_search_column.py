"""candidate name search column

Revision ID: b3d1c0f4e7a2
Revises: a9a85a1728a8
Create Date: 2026-12-29 12:00:00.000000
"""

import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "b3d1c0f4e7a2"
down_revision: str | None = "a9a85a1728a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MAX_LENGTH = 240


def _fold(text: str) -> str:
    """A copy of ``screening.text.fold`` as it was here, so a later change to it can't change
    what this migration does."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


def upgrade() -> None:
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "full_name_search",
                sqlmodel.sql.sqltypes.AutoString(length=_MAX_LENGTH),
                nullable=True,
            )
        )
    # Fill it for the candidates already there. Done in Python, since neither SQLite nor plain
    # Postgres can strip accents in SQL.
    candidate = sa.table(
        "candidate",
        sa.column("id", sa.Integer),
        sa.column("full_name", sa.String),
        sa.column("full_name_search", sa.String),
    )
    connection = op.get_bind()
    named = sa.select(candidate.c.id, candidate.c.full_name).where(
        candidate.c.full_name.is_not(None)
    )
    for row_id, name in connection.execute(named).all():
        connection.execute(
            sa.update(candidate)
            .where(candidate.c.id == row_id)
            .values(full_name_search=_fold(name)[:_MAX_LENGTH])
        )


def downgrade() -> None:
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.drop_column("full_name_search")
