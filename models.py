from datetime import date, datetime
from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Date, DateTime, Integer, JSON, Numeric, Text, Time

from extensions import db


MYSQL_TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


def mysql_table_args(*constraints):
    if constraints:
        return (*constraints, MYSQL_TABLE_OPTIONS.copy())
    return MYSQL_TABLE_OPTIONS.copy()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class Role(db.Model):
    __tablename__ = "roles"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "name IN ('student', 'mentor', 'staff', 'hod', 'admin')",
            name="ck_roles_supported_name",
        )
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="role")


class Department(TimestampMixin, db.Model):
    __tablename__ = "departments"
    __table_args__ = mysql_table_args()

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")

    users: Mapped[list["User"]] = relationship(back_populates="department")
    semesters: Mapped[list["Semester"]] = relationship(back_populates="department")
    subjects: Mapped[list["Subject"]] = relationship(back_populates="department")
    devices: Mapped[list["IoTDevice"]] = relationship(back_populates="department")


class Semester(TimestampMixin, db.Model):
    __tablename__ = "semesters"
    __table_args__ = mysql_table_args(
        UniqueConstraint("department_id", "academic_year", "term", name="uq_semester_period"),
        CheckConstraint("term BETWEEN 1 AND 12", name="ck_semester_term"),
        CheckConstraint("ends_on >= starts_on", name="ck_semester_date_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    academic_year: Mapped[str] = mapped_column(String(9), nullable=False)
    term: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="0")

    department: Mapped["Department"] = relationship(back_populates="semesters")
    students: Mapped[list["Student"]] = relationship(back_populates="semester")
    subjects: Mapped[list["Subject"]] = relationship(back_populates="semester")


class Subject(TimestampMixin, db.Model):
    __tablename__ = "subjects"
    __table_args__ = mysql_table_args(
        UniqueConstraint(
            "department_id", "semester_id", "code", name="uq_subject_semester_code"
        ),
        CheckConstraint("credits BETWEEN 1 AND 30", name="ck_subject_credits"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")

    department: Mapped["Department"] = relationship(back_populates="subjects")
    semester: Mapped["Semester"] = relationship(back_populates="subjects")
    class_sessions: Mapped[list["ClassSession"]] = relationship(back_populates="subject")
    tasks: Mapped[list["Task"]] = relationship(back_populates="subject")


class User(TimestampMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = mysql_table_args(
        CheckConstraint("length(email) > 3", name="ck_user_email_length"),
        Index("ix_users_role_department", "role_id", "department_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)

    role: Mapped["Role"] = relationship(back_populates="users")
    department: Mapped["Department | None"] = relationship(back_populates="users")
    student_profile: Mapped["Student | None"] = relationship(
        back_populates="user", uselist=False
    )
    mentor_profile: Mapped["Mentor | None"] = relationship(
        back_populates="user", uselist=False
    )
    staff_profile: Mapped["Staff | None"] = relationship(back_populates="user", uselist=False)
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="recipient", foreign_keys="Notification.recipient_user_id"
    )
    tasks_created: Mapped[list["Task"]] = relationship(
        back_populates="creator", foreign_keys="Task.created_by_user_id"
    )
    instructions_published: Mapped[list["Instruction"]] = relationship(
        back_populates="publisher"
    )
    audit_events: Mapped[list["AuditLog"]] = relationship(back_populates="actor")


class Student(TimestampMixin, db.Model):
    __tablename__ = "students"
    __table_args__ = mysql_table_args(
        UniqueConstraint("user_id", name="uq_student_user"),
        UniqueConstraint("roll_number", name="uq_student_roll_number"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'graduated', 'withdrawn')",
            name="ck_student_status",
        ),
        Index("ix_students_department_semester", "department_id", "semester_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int | None] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT")
    )
    roll_number: Mapped[str] = mapped_column(String(32), nullable=False)
    enrollment_number: Mapped[str | None] = mapped_column(String(32), unique=True)
    division: Mapped[str] = mapped_column(String(16), nullable=False)
    enrolled_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    guardian_name: Mapped[str | None] = mapped_column(String(160))
    guardian_whatsapp_number: Mapped[str | None] = mapped_column(String(16))
    guardian_country_code: Mapped[str | None] = mapped_column(String(4))
    guardian_whatsapp_consent: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="0"
    )
    guardian_notifications_enabled: Mapped[bool] = mapped_column(
        nullable=False, default=False, server_default="0"
    )

    user: Mapped["User"] = relationship(back_populates="student_profile")
    department: Mapped["Department"] = relationship()
    semester: Mapped["Semester"] = relationship(back_populates="students")
    mentor_assignments: Mapped[list["MentorAssignment"]] = relationship(back_populates="student")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="student")
    task_submissions: Mapped[list["TaskSubmission"]] = relationship(back_populates="student")
    fingerprint_mappings: Mapped[list["FingerprintMapping"]] = relationship(
        back_populates="student"
    )


class Mentor(TimestampMixin, db.Model):
    __tablename__ = "mentors"
    __table_args__ = mysql_table_args(
        UniqueConstraint("user_id", name="uq_mentor_user"),
        CheckConstraint("max_mentees > 0", name="ck_mentor_max_mentees"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    employee_number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    max_mentees: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")

    user: Mapped["User"] = relationship(back_populates="mentor_profile")
    assignments: Mapped[list["MentorAssignment"]] = relationship(back_populates="mentor")


class Staff(TimestampMixin, db.Model):
    __tablename__ = "staff"
    __table_args__ = mysql_table_args(UniqueConstraint("user_id", name="uq_staff_user"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    employee_number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)

    user: Mapped["User"] = relationship(back_populates="staff_profile")


class MentorAssignment(TimestampMixin, db.Model):
    __tablename__ = "mentor_assignments"
    __table_args__ = mysql_table_args(
        UniqueConstraint("student_id", "semester_id", name="uq_student_semester_mentor"),
        CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="ck_assignment_dates"),
        CheckConstraint(
            "status IN ('active', 'completed', 'cancelled')",
            name="ck_mentor_assignment_status",
        ),
        Index("ix_mentor_assignments_mentor_semester", "mentor_id", "semester_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    mentor_id: Mapped[int] = mapped_column(
        ForeignKey("mentors.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT"), nullable=False
    )
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")

    mentor: Mapped["Mentor"] = relationship(back_populates="assignments")
    student: Mapped["Student"] = relationship(back_populates="mentor_assignments")


class ClassSession(TimestampMixin, db.Model):
    __tablename__ = "class_sessions"
    __table_args__ = mysql_table_args(
        UniqueConstraint(
            "subject_id",
            "semester_id",
            "session_date",
            "starts_at",
            "section",
            name="uq_class_session_occurrence",
        ),
        CheckConstraint("ends_at > starts_at", name="ck_class_session_time_range"),
        CheckConstraint(
            "status IN ('open', 'finalized', 'cancelled')",
            name="ck_class_session_status",
        ),
        Index("ix_class_sessions_date_subject", "session_date", "subject_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT"), nullable=False
    )
    recorded_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(Time, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(Time, nullable=False)
    section: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", server_default="open")
    finalized_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)

    subject: Mapped["Subject"] = relationship(back_populates="class_sessions")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(
        back_populates="class_session"
    )


class IoTDevice(TimestampMixin, db.Model):
    __tablename__ = "iot_devices"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "device_type IN ('fingerprint_attendance', 'other')",
            name="ck_iot_device_type",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'maintenance')",
            name="ck_iot_device_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    device_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    device_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="fingerprint_attendance", server_default="fingerprint_attendance"
    )
    hardware_model: Mapped[str | None] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSON)

    department: Mapped["Department | None"] = relationship(back_populates="devices")
    fingerprint_mappings: Mapped[list["FingerprintMapping"]] = relationship(
        back_populates="device"
    )
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="device")


class AttendanceRecord(TimestampMixin, db.Model):
    __tablename__ = "attendance_records"
    __table_args__ = mysql_table_args(
        UniqueConstraint("class_session_id", "student_id", name="uq_attendance_session_student"),
        CheckConstraint("status IN ('present', 'absent', 'excused')", name="ck_attendance_status"),
        CheckConstraint(
            "source IN ('manual', 'device', 'import')",
            name="ck_attendance_source",
        ),
        Index("ix_attendance_student_created", "student_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    class_session_id: Mapped[int] = mapped_column(
        ForeignKey("class_sessions.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("iot_devices.id", ondelete="RESTRICT")
    )
    marked_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    marked_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual", server_default="manual")

    class_session: Mapped["ClassSession"] = relationship(back_populates="attendance_records")
    student: Mapped["Student"] = relationship(back_populates="attendance_records")
    device: Mapped["IoTDevice | None"] = relationship(back_populates="attendance_records")


class StudentLeave(TimestampMixin, db.Model):
    __tablename__ = "student_leaves"
    __table_args__ = mysql_table_args(
        CheckConstraint("ends_on >= starts_on", name="ck_student_leave_date_range"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_student_leave_status",
        ),
        Index(
            "ix_student_leaves_student_status_dates",
            "student_id",
            "status",
            "starts_on",
            "ends_on",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    approved_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)

    student: Mapped["Student"] = relationship()
    approved_by: Mapped["User | None"] = relationship()


class WhatsAppNotificationLog(TimestampMixin, db.Model):
    __tablename__ = "whatsapp_notification_logs"
    __table_args__ = mysql_table_args(
        UniqueConstraint("attendance_id", name="uq_whatsapp_attendance"),
        UniqueConstraint("whatsapp_message_id", name="uq_whatsapp_message_id"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'sent', 'delivered', 'read', "
            "'failed', 'skipped', 'mocked')",
            name="ck_whatsapp_notification_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_whatsapp_attempt_count"),
        Index("ix_whatsapp_status_retry", "status", "next_attempt_at"),
        Index("ix_whatsapp_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    attendance_id: Mapped[int] = mapped_column(
        ForeignKey("attendance_records.id", ondelete="RESTRICT"), nullable=False
    )
    guardian_number: Mapped[str | None] = mapped_column(String(16))
    template_name: Mapped[str | None] = mapped_column(String(128))
    whatsapp_message_id: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", server_default="pending")
    error_message: Mapped[str | None] = mapped_column(String(512))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime)

    student: Mapped["Student"] = relationship()
    attendance: Mapped["AttendanceRecord"] = relationship()


class FingerprintMapping(TimestampMixin, db.Model):
    __tablename__ = "fingerprint_mappings"
    __table_args__ = mysql_table_args(
        UniqueConstraint("device_id", "fingerprint_id", name="uq_fingerprint_device_id"),
        UniqueConstraint("device_id", "student_id", name="uq_fingerprint_device_student"),
        CheckConstraint("fingerprint_id > 0", name="ck_fingerprint_id_positive"),
        Index("ix_fingerprint_student_active", "student_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("iot_devices.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    fingerprint_id: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.current_timestamp()
    )

    device: Mapped["IoTDevice"] = relationship(back_populates="fingerprint_mappings")
    student: Mapped["Student"] = relationship(back_populates="fingerprint_mappings")


class Instruction(TimestampMixin, db.Model):
    __tablename__ = "instructions"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name="ck_instruction_status",
        ),
        Index("ix_instructions_department_published", "department_id", "published_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    author_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    audience_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    published_at: Mapped[datetime | None] = mapped_column(DateTime)

    publisher: Mapped["User"] = relationship(back_populates="instructions_published")
    department: Mapped["Department | None"] = relationship()
    audience_role: Mapped["Role | None"] = relationship()


class Task(TimestampMixin, db.Model):
    __tablename__ = "tasks"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "status IN ('draft', 'published', 'closed')",
            name="ck_task_status",
        ),
        Index("ix_tasks_department_due", "department_id", "due_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    created_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    semester_id: Mapped[int | None] = mapped_column(
        ForeignKey("semesters.id", ondelete="RESTRICT")
    )
    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")

    creator: Mapped["User"] = relationship(back_populates="tasks_created")
    department: Mapped["Department | None"] = relationship()
    semester: Mapped["Semester | None"] = relationship()
    subject: Mapped["Subject | None"] = relationship(back_populates="tasks")
    submissions: Mapped[list["TaskSubmission"]] = relationship(back_populates="task")


class TaskSubmission(TimestampMixin, db.Model):
    __tablename__ = "task_submissions"
    __table_args__ = mysql_table_args(
        UniqueConstraint("task_id", "student_id", name="uq_task_submission_student"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'late', 'graded')",
            name="ck_task_submission_status",
        ),
        CheckConstraint(
            "grade IS NULL OR grade BETWEEN 0 AND 100",
            name="ck_task_submission_grade",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), nullable=False
    )
    content: Mapped[str | None] = mapped_column(Text)
    attachment_url: Mapped[str | None] = mapped_column(String(500))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default="draft")
    grade: Mapped[float | None] = mapped_column(Numeric(5, 2))
    feedback: Mapped[str | None] = mapped_column(Text)

    task: Mapped["Task"] = relationship(back_populates="submissions")
    student: Mapped["Student"] = relationship(back_populates="task_submissions")


class Notification(TimestampMixin, db.Model):
    __tablename__ = "notifications"
    __table_args__ = mysql_table_args(
        Index("ix_notifications_recipient_created", "recipient_user_id", "created_at")
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recipient_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    sender_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)

    recipient: Mapped["User"] = relationship(
        back_populates="notifications", foreign_keys=[recipient_user_id]
    )
    sender: Mapped["User | None"] = relationship(foreign_keys=[sender_user_id])


class AuditLog(TimestampMixin, db.Model):
    __tablename__ = "audit_logs"
    __table_args__ = mysql_table_args(
        Index("ix_audit_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    ip_address: Mapped[str | None] = mapped_column(String(45))
    details: Mapped[dict | None] = mapped_column(JSON)

    actor: Mapped["User | None"] = relationship(back_populates="audit_events")


class EmailVerificationCode(db.Model):
    __tablename__ = "email_verification_codes"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "attempt_count BETWEEN 0 AND 5",
            name="ck_email_verification_attempt_count",
        )
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class StudentEnrollmentRegistry(db.Model):
    __tablename__ = "student_enrollment_registry"
    __table_args__ = mysql_table_args(
        Index("ix_enrollment_registry_department_active", "department_id", "is_active")
    )

    enrollment_number: Mapped[str] = mapped_column(String(32), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), unique=True
    )

    department: Mapped["Department"] = relationship()
    student: Mapped["Student | None"] = relationship()


class PendingStudentRegistration(db.Model):
    __tablename__ = "pending_student_registrations"
    __table_args__ = mysql_table_args(
        CheckConstraint(
            "attempt_count BETWEEN 0 AND 5",
            name="ck_pending_student_registration_attempt_count",
        ),
        Index("ix_pending_student_registration_expiry", "expires_at"),
    )

    enrollment_number: Mapped[str] = mapped_column(
        ForeignKey("student_enrollment_registry.enrollment_number", ondelete="CASCADE"),
        primary_key=True,
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sent_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)

    enrollment: Mapped["StudentEnrollmentRegistry"] = relationship()
