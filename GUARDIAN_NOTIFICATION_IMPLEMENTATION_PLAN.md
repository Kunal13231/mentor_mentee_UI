# Guardian WhatsApp Notification Implementation Plan

## Existing architecture

- Flask 3 application entry point: `app.py`; routes are registered directly on the application rather than through existing feature blueprints.
- SQLAlchemy models live in `models.py`, the extension objects are in `extensions.py`, and Flask-Migrate/Alembic migrations are under `migrations/versions`.
- MySQL/InnoDB with `utf8mb4` is the configured database target. Existing tests use isolated SQLite databases.
- Authentication resolves a database-backed user into `g.authenticated_user`; `login_required`, `roles_required`, an API bearer/session check, and CSRF protection are already available.
- Roles are Student, Mentor, Staff, HOD, and Admin. The current Admin APIs are restricted to Admin.
- Student profiles (`students`) relate to `users`; class sessions relate to attendance records, with one attendance record per student/session. Attendance endpoints and profile/workspace pages currently use preview/sample data rather than live database records.
- There is no existing guardian information, leave approval model, attendance finalization/cancellation state, WhatsApp integration, or background scheduler.
- Frontend templates, CSS, and JavaScript are separated under `frontend/templates` and `frontend/static`; the current visual language is the ColorOS-inspired glass/gradient workspace theme.

## Database changes

Create an additive Alembic migration; do not modify or replace existing tables:

- Add nullable guardian name, E.164 WhatsApp number, country calling code, consent, and enabled fields to `students`. Defaults preserve existing student records and do not enable messaging.
- Add session lifecycle state (`open`, `finalized`, `cancelled`) and finalization/cancellation actor/timestamps to `class_sessions`.
- Add an approved student leave table with student, date range, decision status, approver, and timestamps because no leave model currently exists.
- Add a WhatsApp notification outbox/log table linked uniquely to an attendance record, with recipient snapshot, template, status, Meta message ID, attempt count, retry/lease timestamps, safe error summary, and sent/delivered timestamps. The unique attendance-record key is the database-level duplicate guard.
- Add indexes and foreign keys consistent with existing MySQL model conventions.

The migration will be created and tested against isolated SQLite/model metadata. It will not be applied to any configured live database in this implementation without explicit confirmation of the target database.

## New files and modules

- `whatsapp_service.py`: environment-based Cloud API configuration, safe validation, mock mode, approved template request construction, bounded HTTP timeout, and safe response/error handling.
- `guardian_notifications.py`: notification eligibility, transactional finalization/outbox creation, database-backed worker/retry scheduling, webhook status processing/signature checks, and E.164 normalization/validation.
- `migrations/versions/<revision>_guardian_whatsapp_notifications.py`: additive migration.
- `frontend/templates/admin/guardian-notifications.html`, `frontend/static/css/guardian-notifications.css`, and `frontend/static/js/pages/guardian-notifications.js`: Admin contact management and notification dashboard.
- `tests/test_guardian_notifications.py`: isolated tests for contact validation, eligibility, finalization, duplicates, API mock/failure, retries, webhooks, authorization, and existing attendance API behavior.
- `GUARDIAN_NOTIFICATION_SETUP.md`, `WHATSAPP_API_CONFIGURATION.md`, and `GUARDIAN_NOTIFICATION_TEST_REPORT.md`: setup, Cloud API configuration, and verification notes.

## Existing files to modify

- `models.py`: student guardian fields and leave/session/notification models.
- `app.py`: register notification/admin routes and the attendance finalize/cancel API; preserve the existing sample attendance routes.
- `.env.example` and `.gitignore`: add non-secret WhatsApp variables and ensure local environment files remain ignored.
- `requirements.txt`: declare the HTTP client if not already available as a project dependency.
- `frontend/templates/workspace.html`, `frontend/static/js/components/navigation.js`, and `frontend/static/js/core/endpoints.js`: expose the Admin interface using existing navigation/API patterns.
- `tests/test_database.py`: extend schema/route contract coverage only where needed.

## API and processing approach

- Admin-only APIs create/update guardian contact details, list masked guardian numbers, return notification statistics/search/filter/pagination, and enqueue safe retries for failed notifications.
- An authenticated Staff/HOD/Admin attendance-session API finalizes a database-backed session. It checks department scope, records finalization atomically, and creates at most one notification record per explicitly absent attendance record. A separate cancellation action prevents dispatch for cancelled sessions.
- Eligibility requires an absent attendance record, finalized/non-cancelled session, no overlapping approved leave, configured contact, consent, and enabled notifications. Ineligible absences are recorded as skipped; present/excused records are not sent.
- Sending runs in a database-backed CLI worker rather than inside the attendance request. Pending work survives restarts; row locking/leases avoid concurrent workers claiming the same notification; bounded retries and manual retry are supported.
- Mock mode is the default and does not contact Meta or report a real delivery. Cloud mode requires explicit activation and complete token, phone-number ID, API version, template, webhook verification token, and app-secret configuration.
- Meta webhook GET verifies the configured challenge token. POST verifies `X-Hub-Signature-256` against the raw request body and updates notification status idempotently.

## Security and privacy requirements

- Never put Meta credentials in frontend code, source control, URLs, or logs. Keep `.env` ignored and remove any credential-like values from checked-in examples.
- Default to mock/no-send mode. Cloud sending only occurs when explicitly configured; set conservative HTTP timeouts.
- Use ORM/parameterized database operations, role/department checks, and CSRF protection for authenticated mutations.
- Store contact numbers in E.164 form, keep consent and enabled state independent, and mask numbers in list views.
- Verify webhook signatures in constant time, reject malformed/unauthenticated webhook requests, and avoid storing raw webhook payloads.
- Recheck consent, session state, leave, and current guardian contact immediately before sending; never dispatch for present students, approved leave, or cancelled sessions.
- Enforce duplicate prevention with a database unique constraint and avoid claiming mock sends as actual Meta delivery.

## Testing strategy

- Use the existing `unittest` suite and isolated SQLite databases; mock outbound HTTP.
- Cover guardian create/update and E.164 errors; missing number/consent; present/absent/approved leave; unfinalized/cancelled sessions; duplicate finalization; success/failure, temporary retry, and explicit retry; webhook signature/status/idempotency; role and CSRF denial.
- Preserve regression assertions for current mock attendance summaries/history and route behavior.
- Validate the migration/model schema and Python/JavaScript syntax, run focused tests, then run the existing complete test suite.
- Do not claim real WhatsApp delivery; production activation and a test message require Meta-approved credentials/template and a configured webhook URL.
