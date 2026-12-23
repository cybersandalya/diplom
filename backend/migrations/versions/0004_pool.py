"""Резервы двух слотов Mock и регистрация процессов."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.add_column(
        "dispatch_state",
        sa.Column("distributed", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    workers = op.create_table(
        "workers",
        sa.Column("slot", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("instance", sa.String(36)),
        sa.Column("heartbeat", sa.BigInteger, nullable=False),
        sa.CheckConstraint("slot IN (1,2)"),
    )
    op.bulk_insert(workers, [{"slot": i, "heartbeat": 0} for i in (1, 2)])
    op.create_table(
        "reservations",
        sa.Column(
            "slot",
            sa.Integer,
            sa.ForeignKey("workers.slot"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column(
            "request_id",
            sa.Integer,
            sa.ForeignKey("requests.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("batch", sa.String(36), nullable=False),
        sa.Column("instance", sa.String(36), nullable=False),
        sa.Column("deadline", sa.BigInteger, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("cpu", sa.Integer, nullable=False),
        sa.Column("ram", sa.Integer, nullable=False),
        sa.UniqueConstraint("batch", "position"),
        sa.CheckConstraint(
            "cpu BETWEEN 1 AND 8 AND ram BETWEEN 1 AND 12 AND position > 0"
        ),
    )


def downgrade():
    op.drop_table("reservations")
    op.drop_table("workers")
    op.drop_column("dispatch_state", "distributed")
