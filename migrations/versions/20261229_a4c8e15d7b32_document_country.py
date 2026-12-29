"""the country each uploaded document was sent for

Revision ID: a4c8e15d7b32
Revises: f2a6c91e47d8
Create Date: 2026-12-29 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "a4c8e15d7b32"
down_revision: str | None = "f2a6c91e47d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COUNTRY = sqlmodel.sql.sqltypes.AutoString(length=2)


def upgrade() -> None:
    with op.batch_alter_table("document", schema=None) as batch_op:
        batch_op.add_column(sa.Column("country", _COUNTRY, nullable=True))
    document = sa.table(
        "document", sa.column("candidate_id", sa.Integer), sa.column("country", sa.String)
    )
    candidate = sa.table("candidate", sa.column("id", sa.Integer), sa.column("country", sa.String))
    # Nobody recorded it, so the best we know is the country their candidate is in now.
    theirs = (
        sa.select(candidate.c.country)
        .where(candidate.c.id == document.c.candidate_id)
        .scalar_subquery()
    )
    op.execute(sa.update(document).values(country=theirs))
    with op.batch_alter_table("document", schema=None) as batch_op:
        batch_op.alter_column("country", existing_type=_COUNTRY, nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("document", schema=None) as batch_op:
        batch_op.drop_column("country")
