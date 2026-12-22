"""Запись решения планировщика в момент захвата заявки."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.create_table(
        "assignments",
        sa.Column(
            "request_id",
            sa.Integer,
            sa.ForeignKey("requests.id"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("batch", sa.String(36), nullable=False, index=True),
        sa.Column("policy", sa.String(16), nullable=False),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.Column("ram_limit", sa.Integer, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("started", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("batch", "position"),
        sa.CheckConstraint("slot IN (1,2) AND ram_limit IN (6,12)"),
    )


def downgrade():
    op.drop_table("assignments")
