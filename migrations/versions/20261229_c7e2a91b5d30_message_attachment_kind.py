"""message attachment kind, and no coordinates kept after a turn

Revision ID: c7e2a91b5d30
Revises: b3d1c0f4e7a2
Create Date: 2026-12-29 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "c7e2a91b5d30"
down_revision: str | None = "b3d1c0f4e7a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("attachment", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=True)
        )
    message = sa.table(
        "message",
        sa.column("id", sa.Integer),
        sa.column("attachment", sa.String),
        sa.column("latitude", sa.Float),
        sa.column("longitude", sa.Float),
        sa.column("media_count", sa.Integer),
    )
    trace = sa.table(
        "turn_trace", sa.column("message_id", sa.Integer), sa.column("stalled", sa.Boolean)
    )
    # The type of the files already counted was never kept, so they are "other".
    op.execute(sa.update(message).where(message.c.media_count > 0).values(attachment="other"))
    op.execute(sa.update(message).where(message.c.latitude.is_not(None)).values(attachment="pin"))
    # Pins whose turn already ran aren't needed any more. This can't be undone, on purpose.
    answered = sa.select(trace.c.message_id).where(
        trace.c.message_id.is_not(None), trace.c.stalled.is_(sa.false())
    )
    op.execute(
        sa.update(message).where(message.c.id.in_(answered)).values(latitude=None, longitude=None)
    )


def downgrade() -> None:
    with op.batch_alter_table("message", schema=None) as batch_op:
        batch_op.drop_column("attachment")
