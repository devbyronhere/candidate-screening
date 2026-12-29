"""when a message the catch-up job found late was really sent

Empty for every message that came in through the webhook, and for all existing ones.

Revision ID: e58b3c7d9a04
Revises: d41f6a8c2b17
Create Date: 2026-12-29 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e58b3c7d9a04"
down_revision: str | None = "d41f6a8c2b17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.add_column(sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.drop_column("sent_at")
