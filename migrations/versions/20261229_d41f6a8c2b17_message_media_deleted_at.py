"""when a message's media was deleted from Twilio

Existing messages with media start as not deleted, so the catch-up loop checks each one once.

Revision ID: d41f6a8c2b17
Revises: c7e2a91b5d30
Create Date: 2026-12-29 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d41f6a8c2b17"
down_revision: str | None = "c7e2a91b5d30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("media_deleted_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.drop_column("media_deleted_at")
