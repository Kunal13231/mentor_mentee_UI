"""Persist student email verification OTPs.

Revision ID: b4e1c08d93a7
Revises: e8b864f347a4
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa


revision = "b4e1c08d93a7"
down_revision = "e8b864f347a4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "email_verification_codes",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 5",
            name="ck_email_verification_attempt_count",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )


def downgrade():
    op.drop_table("email_verification_codes")
