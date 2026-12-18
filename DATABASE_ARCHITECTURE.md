# Database Architecture

Phase 2 adds a normalized MySQL persistence foundation behind the existing Flask application. A subsequent account-management increment adds database-backed login, Admin user creation, and password changes; the existing demo login fallback and mock domain APIs remain available.

## Design

- MySQL 8.4 LTS is the target, with InnoDB tables and `utf8mb4` character encoding.
- Flask-SQLAlchemy models in `models.py` are the source metadata for Flask-Migrate and the checked-in MySQL DDL in `schema.sql`.
- `roles` contains the five supported role names. Each `users` row has one role, optional department membership, and a required one-way `password_hash`; application code must never persist raw passwords.
- `students`, `mentors`, and `staff` are role-specific profiles keyed to a user. HOD and Admin accounts use their `users` role and do not require a separate profile table.
- Departments own semesters, subjects, staff/student memberships, and optional device inventory. A semester is unique within a department, academic year, and term.
- `mentor_assignments` links one student to a mentor in a semester; the unique student/semester key prevents duplicate assignments for that period.
- `class_sessions` and `attendance_records` represent dated course sessions and one attendance result per student/session. Device and manual capture are both supported.
- `tasks` and `task_submissions` support published work and one submission record per student/task. `instructions` stores department- and role-scoped guidance; `notifications` stores per-user messages and read timestamps.
- `iot_devices` stores device inventory and status. `fingerprint_mappings` stores only a module fingerprint slot ID mapped to a user and device; biometric images/templates are not stored.
- `audit_logs` records an optional actor, event/action, entity reference, and JSON details.
- Timestamps use database defaults. Foreign keys use restrictive deletion behavior for academic records; unique keys and check constraints guard common invalid or duplicate records.

## Account and authentication boundary

- Database accounts authenticate using their stored one-way password hash and receive a signed, time-limited token. A password change invalidates tokens issued against the previous hash.
- Admin account listing and creation require a signed database Admin token; demo tokens and non-Admin database users cannot use these endpoints.
- Admin-created accounts include the role-specific Student, Mentor, or Staff profile where applicable. HOD and Admin use their role on `users` and department assignment, without additional profile tables.
- Admin supplies the initial password. It is never returned by the API or stored in browser local storage. Users can change their own password after confirming the current one.
- The database-backed account flow does not convert the existing attendance, task, notification, or mentor-student mock APIs into live database APIs.

## Entity relationship diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    DEPARTMENTS o|--o{ USERS : groups
    DEPARTMENTS ||--o{ SEMESTERS : schedules
    DEPARTMENTS ||--o{ SUBJECTS : offers
    SEMESTERS ||--o{ SUBJECTS : includes
    USERS ||--o| STUDENTS : profiles
    USERS ||--o| MENTORS : profiles
    USERS ||--o| STAFF : profiles
    DEPARTMENTS ||--o{ STUDENTS : enrolls
    SEMESTERS ||--o{ STUDENTS : registers
    MENTORS ||--o{ MENTOR_ASSIGNMENTS : receives
    STUDENTS ||--o{ MENTOR_ASSIGNMENTS : assigned
    SEMESTERS ||--o{ MENTOR_ASSIGNMENTS : scopes
    SUBJECTS ||--o{ CLASS_SESSIONS : schedules
    SEMESTERS ||--o{ CLASS_SESSIONS : scopes
    CLASS_SESSIONS ||--o{ ATTENDANCE_RECORDS : records
    STUDENTS ||--o{ ATTENDANCE_RECORDS : attends
    IOT_DEVICES o|--o{ ATTENDANCE_RECORDS : captures
    DEPARTMENTS o|--o{ IOT_DEVICES : owns
    IOT_DEVICES ||--o{ FINGERPRINT_MAPPINGS : enrolls
    STUDENTS ||--o{ FINGERPRINT_MAPPINGS : maps
    USERS ||--o{ INSTRUCTIONS : publishes
    DEPARTMENTS o|--o{ INSTRUCTIONS : scopes
    ROLES o|--o{ INSTRUCTIONS : targets
    USERS ||--o{ TASKS : creates
    SUBJECTS o|--o{ TASKS : relates
    SEMESTERS o|--o{ TASKS : scopes
    TASKS ||--o{ TASK_SUBMISSIONS : receives
    STUDENTS ||--o{ TASK_SUBMISSIONS : submits
    USERS ||--o{ NOTIFICATIONS : receives
    USERS o|--o{ NOTIFICATIONS : sends
    USERS o|--o{ AUDIT_LOGS : acts
```

`schema.sql` is a direct MySQL DDL export from the model metadata; it does not create, drop, or replace a database. Prefer `flask db upgrade` for normal setup and do not apply both schema creation methods to the same empty schema.

## IoT readiness boundary

The schema can register ESP32-WROOM-32/R307S-class devices and associate a module slot number with a user. Attendance records can identify their source device. This phase does not implement device communication, fingerprint enrollment, image/template storage, or hardware-driven attendance writes.
