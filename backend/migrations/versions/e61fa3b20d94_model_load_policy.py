"""Persist local model load policy and bounded recovery state."""

import sqlalchemy as sa
from alembic import op

revision = "e61fa3b20d94"
down_revision = "d1935b8012af"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "models", sa.Column("load_policy", sa.String(16), nullable=False, server_default="on_demand")
    )
    op.add_column("models", sa.Column("load_retry_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("models", sa.Column("next_load_retry_at", sa.Float(), nullable=True))
    op.add_column("models", sa.Column("control_id", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("models") as batch:
        for name in ("control_id", "next_load_retry_at", "load_retry_count", "load_policy"):
            batch.drop_column(name)
