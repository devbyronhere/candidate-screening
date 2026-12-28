"""message template and cost

Outbound messages record which template went and what it would cost, and sent_via grows to fit
"simulated_template" (docs/decisions/sender-interface-and-simulated-templates.md).

Revision ID: 76a05d0366dc
Revises: ce78c62797ad
Create Date: 2026-12-28 21:57:52.331890
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "76a05d0366dc"
down_revision: str | None = "ce78c62797ad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("template", sqlmodel.sql.sqltypes.AutoString(length=48), nullable=True)
        )
        batch_op.add_column(sa.Column("cost_usd", sa.Float(), nullable=True))
        batch_op.alter_column(
            "sent_via",
            existing_type=sa.VARCHAR(length=16),
            type_=sqlmodel.sql.sqltypes.AutoString(length=24),
            existing_nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.alter_column(
            "sent_via",
            existing_type=sqlmodel.sql.sqltypes.AutoString(length=24),
            type_=sa.VARCHAR(length=16),
            existing_nullable=True,
        )
        batch_op.drop_column("cost_usd")
        batch_op.drop_column("template")
