"""Add guardian contacts, attendance lifecycle, and WhatsApp outbox.

Revision ID: c6d12a9e83f0
Revises: b4e1c08d93a7
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa


revision = "c6d12a9e83f0"
down_revision = "b4e1c08d93a7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("students", sa.Column("guardian_name", sa.String(length=160), nullable=True))
    op.add_column(
        "students",
        sa.Column("guardian_whatsapp_number", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "students",
        sa.Column("guardian_country_code", sa.String(length=4), nullable=True),
    )
    op.add_column(
        "students",
        sa.Column(
            "guardian_whatsapp_consent",
            sa.Boolean(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "students",
        sa.Column(
            "guardian_notifications_enabled",
            sa.Boolean(),
            server_default="0",
            nullable=False,
        ),
    )

    with op.batch_alter_table("class_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("status", sa.String(length=16), server_default="open", nullable=False)
        )
        batch_op.add_column(
            sa.Column("finalized_by_user_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(sa.Column("finalized_at", sa.DateTime(), nullable=True))
        batch_op.add_column(
            sa.Column("cancelled_by_user_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(sa.Column("cancelled_at", sa.DateTime(), nullable=True))
        batch_op.create_check_constraint(
            "ck_class_session_status",
            "status IN ('open', 'finalized', 'cancelled')",
        )
        batch_op.create_foreign_key(
            "fk_class_sessions_finalized_by_user_id_users",
            "users",
            ["finalized_by_user_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_class_sessions_cancelled_by_user_id_users",
            "users",
            ["cancelled_by_user_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    op.create_table(
        "student_leaves",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("approved_by_user_id", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("ends_on >= starts_on", name="ck_student_leave_date_range"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_student_leave_status",
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_student_leaves_student_status_dates",
        "student_leaves",
        ["student_id", "status", "starts_on", "ends_on"],
    )

    op.create_table(
        "whatsapp_notification_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("attendance_id", sa.Integer(), nullable=False),
        sa.Column("guardian_number", sa.String(length=16), nullable=True),
        sa.Column("template_name", sa.String(length=128), nullable=True),
        sa.Column("whatsapp_message_id", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("error_message", sa.String(length=512), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("processing_started_at", sa.DateTime(), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'sent', 'delivered', 'read', "
            "'failed', 'skipped', 'mocked')",
            name="ck_whatsapp_notification_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_whatsapp_attempt_count"),
        sa.ForeignKeyConstraint(["attendance_id"], ["attendance_records.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attendance_id", name="uq_whatsapp_attendance"),
        sa.UniqueConstraint("whatsapp_message_id", name="uq_whatsapp_message_id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_whatsapp_status_retry",
        "whatsapp_notification_logs",
        ["status", "next_attempt_at"],
    )
    op.create_index(
        "ix_whatsapp_created",
        "whatsapp_notification_logs",
        ["created_at"],
    )


def downgrade():
    op.drop_index("ix_whatsapp_created", table_name="whatsapp_notification_logs")
    op.drop_index("ix_whatsapp_status_retry", table_name="whatsapp_notification_logs")
    op.drop_table("whatsapp_notification_logs")
    op.drop_index("ix_student_leaves_student_status_dates", table_name="student_leaves")
    op.drop_table("student_leaves")
    with op.batch_alter_table("class_sessions") as batch_op:
        batch_op.drop_constraint(
            "fk_class_sessions_cancelled_by_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_class_sessions_finalized_by_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_constraint("ck_class_session_status", type_="check")
        batch_op.drop_column("cancelled_at")
        batch_op.drop_column("cancelled_by_user_id")
        batch_op.drop_column("finalized_at")
        batch_op.drop_column("finalized_by_user_id")
        batch_op.drop_column("status")
    op.drop_column("students", "guardian_notifications_enabled")
    op.drop_column("students", "guardian_whatsapp_consent")
    op.drop_column("students", "guardian_country_code")
    op.drop_column("students", "guardian_whatsapp_number")
    op.drop_column("students", "guardian_name")
