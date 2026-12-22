"""Пользователи, сессии, заявки и аудит переходов."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), unique=True, nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(15), nullable=False),
        sa.CheckConstraint("role IN ('user','approver','admin')"),
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires", sa.BigInteger, nullable=False),
    )
    op.create_table(
        "requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("owner", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("key", sa.String(36), nullable=False),
        sa.Column("params", sa.JSON, nullable=False),
        sa.Column("profile", sa.JSON, nullable=False),
        sa.Column("status", sa.String(24), nullable=False, index=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("queued", sa.DateTime(timezone=True)),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("result", sa.JSON),
        sa.UniqueConstraint("owner", "key"),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL','QUEUED','RUNNING','COMPLETED','FAILED','REJECTED','CANCELLED')"
        ),
    )
    op.create_table(
        "events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "request_id",
            sa.Integer,
            sa.ForeignKey("requests.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("actor", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
    )


def downgrade():
    for table in ["events", "requests", "sessions", "users"]:
        op.drop_table(table)
