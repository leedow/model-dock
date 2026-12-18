"""Fence model state writes across Runtime Worker handoffs."""

import sqlalchemy as sa
from alembic import op

revision = "9ec78d2cab41"
down_revision = "e61fa3b20d94"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("models", sa.Column("runtime_worker_id", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("models") as batch:
        batch.drop_column("runtime_worker_id")
