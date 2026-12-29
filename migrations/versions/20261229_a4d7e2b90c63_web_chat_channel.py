"""which channel a candidate is on, and the quick replies sent with a message

Everyone already stored came in through WhatsApp. Older messages have no quick replies kept.

Revision ID: a4d7e2b90c63
Revises: f2a6c91e47d8
Create Date: 2026-12-29 23:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4d7e2b90c63"
down_revision: str | None = "f2a6c91e47d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("channel", sa.String(length=16), nullable=False, server_default="whatsapp")
        )
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.add_column(sa.Column("buttons", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.drop_column("buttons")
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.drop_column("channel")
