"""Persist internal scheduling class across runtime restarts."""

import sqlalchemy as sa
from alembic import op

revision = "d1935b8012af"
down_revision = "c82d6f1a904e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tasks", sa.Column("scheduling_class", sa.String(16), nullable=False, server_default="background")
    )
    op.execute("UPDATE tasks SET scheduling_class = 'realtime' WHERE capability = 'chat'")
    op.create_index("ix_tasks_scheduler", "tasks", ["status", "model_id", "scheduling_class", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_tasks_scheduler", table_name="tasks")
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("scheduling_class")
