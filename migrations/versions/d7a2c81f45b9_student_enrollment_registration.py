"""Add enrollment-number roster and student password setup.

Revision ID: d7a2c81f45b9
Revises: c6d12a9e83f0
Create Date: 2026-12-31
"""

from alembic import op
import sqlalchemy as sa


revision = "d7a2c81f45b9"
down_revision = "c6d12a9e83f0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("students") as batch_op:
        batch_op.add_column(sa.Column("enrollment_number", sa.String(length=32), nullable=True))
        batch_op.create_unique_constraint(
            "uq_students_enrollment_number",
            ["enrollment_number"],
        )
        batch_op.alter_column(
            "semester_id",
            existing_type=sa.Integer(),
            nullable=True,
        )

    op.create_table(
        "student_enrollment_registry",
        sa.Column("enrollment_number", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("enrollment_number"),
        sa.UniqueConstraint("student_id"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="RESTRICT"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_enrollment_registry_department_active",
        "student_enrollment_registry",
        ["department_id", "is_active"],
    )

    op.create_table(
        "pending_student_registrations",
        sa.Column("enrollment_number", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 5",
            name="ck_pending_student_registration_attempt_count",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_number"],
            ["student_enrollment_registry.enrollment_number"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("enrollment_number"),
        sa.UniqueConstraint("email"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_pending_student_registration_expiry",
        "pending_student_registrations",
        ["expires_at"],
    )


def downgrade():
    op.drop_index(
        "ix_pending_student_registration_expiry",
        table_name="pending_student_registrations",
    )
    op.drop_table("pending_student_registrations")
    op.drop_index(
        "ix_enrollment_registry_department_active",
        table_name="student_enrollment_registry",
    )
    op.drop_table("student_enrollment_registry")
    with op.batch_alter_table("students") as batch_op:
        batch_op.alter_column(
            "semester_id",
            existing_type=sa.Integer(),
            nullable=False,
        )
        batch_op.drop_constraint("uq_students_enrollment_number", type_="unique")
        batch_op.drop_column("enrollment_number")
