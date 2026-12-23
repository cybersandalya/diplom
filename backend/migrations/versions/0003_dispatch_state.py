"""Единственный активный запуск локального пула Mock."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    state = op.create_table(
        "dispatch_state",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("batch", sa.String(36)),
        sa.Column("owner", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("spec", sa.JSON(none_as_null=True)),
        sa.Column("elapsed", sa.Integer, nullable=False),
        sa.CheckConstraint("id = 1 AND elapsed >= 0"),
        sa.CheckConstraint(
            "(batch IS NULL AND owner IS NULL AND spec IS NULL) OR "
            "(batch IS NOT NULL AND owner IS NOT NULL AND spec IS NOT NULL)"
        ),
    )
    op.bulk_insert(state, [{"id": 1, "elapsed": 0}])


def downgrade():
    op.drop_table("dispatch_state")
