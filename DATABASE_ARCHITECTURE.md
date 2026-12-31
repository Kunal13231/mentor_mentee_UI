# Database Architecture

Phase 2 adds a normalized MySQL persistence foundation behind the existing Flask application. A subsequent account-management increment adds database-backed login, Admin user creation, and password changes; the existing demo login fallback and mock domain APIs remain available.

## Design

- MySQL 8.4 LTS is the target, with InnoDB tables and `utf8mb4` character encoding.
- Flask-SQLAlchemy models in `models.py` are the source metadata for Flask-Migrate and the checked-in MySQL DDL in `schema.sql`.
- `roles` contains the five supported role names. Each `users` row has one role, optional department membership, and a required one-way `password_hash`; application code must never persist raw passwords.
- `students`, `mentors`, and `staff` are role-specific profiles keyed to a user. HOD and Admin accounts use their `users` role and do not require a separate profile table.
- `student_enrollment_registry` maps an approved enrollment number to its official student name and department. Public student registration can only claim an unused roster entry; Staff, Mentor, HOD, and Admin accounts are created by an Admin.
- `pending_student_registrations` stores only an email, enrollment number, OTP hash/expiry/attempts, and verification time while a student completes email verification and password setup. No login account is created until the verified student sets a password. Students then sign in with enrollment number and password.
- `flask --app app create-initial-admin` bootstraps the supported role catalogue, the `CO` Computer Engineering department, and the first Admin on an empty installation. It is intentionally blocked once any user account exists; the password is entered locally through a hidden prompt.
- Departments own semesters, subjects, staff/student memberships, and optional device inventory. A semester is unique within a department, academic year, and term.
- `mentor_assignments` links one student to a mentor in a semester; the unique student/semester key prevents duplicate assignments for that period.
- `class_sessions` and `attendance_records` represent dated course sessions and one attendance result per student/session. Device and manual capture are both supported. A newly registered student has no attendance records; summary and history APIs therefore return zero until attendance is recorded.
- A student's semester is nullable so enrollment can be completed before the academic term is assigned. Division is optional.
- `class_sessions.status` tracks the `open`, `finalized`, and `cancelled` lifecycle. Finalization records its actor and timestamp; an absent notification is never queued before finalization.
- `students` optionally stores a guardian name, E.164 WhatsApp number, country calling code, consent, and an independent enabled flag. Existing records default to no consent and disabled notifications.
- `student_leaves` records a student's date range and decision state; only approved, date-overlapping leave suppresses an absent alert.
- `whatsapp_notification_logs` is a durable outbox and delivery-status log linked to the source attendance record. A unique attendance-record constraint prevents a second guardian-alert record for the same absence. Pending work survives application restarts.
- `tasks` and `task_submissions` support published work and one submission record per student/task. `instructions` stores department- and role-scoped guidance; `notifications` stores per-user messages and read timestamps.
- `iot_devices` stores device inventory and status. `fingerprint_mappings` stores only a module fingerprint slot ID mapped to a user and device; biometric images/templates are not stored.
- `audit_logs` records an optional actor, event/action, entity reference, and JSON details.
- Timestamps use database defaults. Foreign keys use restrictive deletion behavior for academic records; unique keys and check constraints guard common invalid or duplicate records.

## Account and authentication boundary

- Database accounts authenticate using their stored one-way password hash and receive a signed, time-limited token. A password change invalidates tokens issued against the previous hash.
- Admin account listing and creation require a signed database Admin token; demo tokens and non-Admin database users cannot use these endpoints.
- Admin-created accounts include the role-specific Student, Mentor, or Staff profile where applicable. HOD and Admin use their role on `users` and department assignment, without additional profile tables.
- Admin can create any supported role with an initial email/password and update any account password later. Only the password hash is stored; password changes invalidate the previous token/session credential fingerprint.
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
    STUDENTS ||--o{ STUDENT_LEAVES : requests
    STUDENTS ||--o{ WHATSAPP_NOTIFICATION_LOGS : guardian_alerts
    ATTENDANCE_RECORDS ||--o| WHATSAPP_NOTIFICATION_LOGS : queues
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

## Guardian WhatsApp notification boundary

- Guardian notification delivery uses the official Meta WhatsApp Cloud API only. `WHATSAPP_MODE=mock` is the default; a mock result is stored as `mocked`, not `sent`.
- The attendance API finalizes persisted sessions and commits eligible absent attendance records to a database outbox. It does not rewrite the existing sample attendance summary/history APIs.
- Run `flask --app app process-whatsapp-notifications --loop` as a separate worker. It claims durable outbox rows, rechecks consent/session/leave before sending, and keeps the Cloud API request outside the attendance request.
- Delivery callbacks use `/webhooks/whatsapp` with HMAC signature verification. Configure the public HTTPS callback URL in Meta and set `WHATSAPP_WEBHOOK_URL` to the same URL.
- Database uniqueness prevents duplicate queue records. MySQL and Meta do not share a transaction; a worker crash after Meta accepts a message but before its response is committed can leave an ambiguous external outcome. The worker retries bounded transient API failures but cannot promise exactly-once delivery across that failure window.
- See [GUARDIAN_NOTIFICATION_SETUP.md](./GUARDIAN_NOTIFICATION_SETUP.md) and [WHATSAPP_API_CONFIGURATION.md](./WHATSAPP_API_CONFIGURATION.md) before enabling production sends.
