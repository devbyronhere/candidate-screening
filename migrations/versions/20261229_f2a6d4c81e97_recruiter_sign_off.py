"""recruiter decisions on candidates, how long a review has waited, and sample candidates

Revision ID: f2a6d4c81e97
Revises: e58b3c7d9a04
Create Date: 2026-12-29 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
import sqlmodel.sql.sqltypes
from alembic import op

revision: str = "f2a6d4c81e97"
down_revision: str | None = "e58b3c7d9a04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sign_off",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False),
        sa.Column("decision", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("decided_by", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("old_status", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("new_status", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("reason", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("note", sqlmodel.sql.sqltypes.AutoString(length=300), nullable=True),
        sa.Column("notice", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["candidate.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("candidate_id", "round"),
    )
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.add_column(sa.Column("waiting_since", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("is_sample", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    # Candidates already there: the event log knows when their status last changed. Without an
    # event it never did, so it's when they were created.
    candidate = sa.table(
        "candidate",
        sa.column("id", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("waiting_since", sa.DateTime(timezone=True)),
        sa.column("is_sample", sa.Boolean),
    )
    event = sa.table(
        "event",
        sa.column("candidate_id", sa.Integer),
        sa.column("kind", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    last_change = (
        sa.select(sa.func.max(event.c.created_at))
        .where(event.c.candidate_id == candidate.c.id, event.c.kind == "status_changed")
        .scalar_subquery()
    )
    op.execute(
        sa.update(candidate).values(
            waiting_since=sa.func.coalesce(last_change, candidate.c.created_at)
        )
    )
    # Sample candidates added before the mark existed: only screening-seed sent as "sample".
    message = sa.table(
        "message", sa.column("candidate_id", sa.Integer), sa.column("sent_via", sa.String)
    )
    seeded = sa.select(message.c.candidate_id).where(message.c.sent_via == "sample")
    op.execute(sa.update(candidate).where(candidate.c.id.in_(seeded)).values(is_sample=sa.true()))
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.alter_column(
            "waiting_since", existing_type=sa.DateTime(timezone=True), nullable=False
        )
        batch_op.alter_column("is_sample", existing_type=sa.Boolean(), server_default=None)


def downgrade() -> None:
    # Without the decisions, everyone already rejected would look like a draft nobody has told, and
    # could be rejected a second time.
    decisions = sa.select(sa.func.count()).select_from(sa.table("sign_off"))
    if op.get_bind().execute(decisions).scalar():
        raise RuntimeError(
            "sign_off holds recruiter decisions, so this migration can't be undone. "
            "Go back to a backup instead."
        )
    with op.batch_alter_table("candidate", schema=None) as batch_op:
        batch_op.drop_column("is_sample")
        batch_op.drop_column("waiting_since")
    op.drop_table("sign_off")
