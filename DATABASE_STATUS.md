# Database Development Status

Updated: 2026-12-18

## Completed database development

- Added Flask-SQLAlchemy and Flask-Migrate setup with MySQL Connector/Python and `python-dotenv`.
- Added a normalized, 18-table model foundation, an initial Alembic migration, MySQL DDL, and hashed demo seed records.
- Configured local `.env` loading, required external DB settings with no hard-coded credentials/database fallback, UTF-8/utf8mb4, InnoDB table options, and ignored local secrets.
- Added a sanitized database connectivity diagnostic and SQLite-backed model/API regression tests.
- Added database-backed login for real database accounts while retaining the existing demo login fallback and mock APIs.
- Added Admin-only account listing/creation for all five roles, including required role profiles, unique-value handling, password hashing, and account-creation audit events.
- Added signed, time-limited account sessions, a hidden-prompt CLI for setting an existing account's password, and self-service password changes that invalidate old sessions; account creation and password changes are audited without logging password values.
- Added the Admin Users database UI and a Security page/navigation entry for every role; other preview pages and their behavior remain unchanged.
- Documented the schema and Mermaid ER diagram in [DATABASE_ARCHITECTURE.md](./DATABASE_ARCHITECTURE.md).
- Existing demo credentials and mock domain API contracts remain available. Database-backed account endpoints do not replace the mock domain APIs, and no device communication was added.

## Database tables and relationships

| Table | Purpose and main relationships |
|---|---|
| `roles` | The five supported roles; referenced by users and instruction audiences. |
| `users` | Unique email and required password hash; references role and optional department. |
| `departments` | Organizational parent for users, students, subjects, instructions, and devices. |
| `semesters` | Academic year and term within a department; referenced by students, subjects, and assignments. |
| `subjects` | Department/semester course catalogue; referenced by class sessions and tasks. |
| `students` | Student profile, unique roll number, department and semester. |
| `mentors` | Mentor profile keyed to a user; referenced by mentor assignments. |
| `staff` | Staff profile keyed to a user. HOD and Admin use their role on `users`. |
| `mentor_assignments` | Student-to-mentor assignment per semester; unique student/semester key. |
| `class_sessions` | Dated subject sessions and recording staff reference. |
| `attendance_records` | One result per student/session; optional device and staff references. |
| `instructions` | Authored guidance scoped to an optional department and audience role. |
| `tasks` | Work created by a user, optionally scoped to department, semester, and subject. |
| `task_submissions` | Student work for a task; unique task/student key. |
| `notifications` | Per-user messages with optional sender and read timestamp. |
| `iot_devices` | Device inventory, hardware model, location, status, and optional department. |
| `fingerprint_mappings` | Unique device/student fingerprint slot mapping; no fingerprint images/templates. |
| `audit_logs` | Optional actor, action, entity reference, and JSON event details. |

Primary/foreign keys, unique constraints, common-query indexes, status/value/date checks, server-generated timestamps, InnoDB and utf8mb4 table options are defined in the models and initial migration. See [schema.sql](./schema.sql), [seed.sql](./seed.sql), and [models.py](./models.py).

## Created files

- `.env.example`, `.gitignore`
- `extensions.py`, `models.py`, `database_check.py`
- `migrations/` including the initial migration
- `schema.sql`, `seed.sql`
- `tests/test_database.py`
- `DATABASE_ARCHITECTURE.md`, `DATABASE_STATUS.md`
- `frontend/static/js/pages/admin-users.js`, `frontend/static/js/pages/account-security.js`
- `frontend/templates/account-security.html`

## Modified files

- `app.py` — explicit database configuration, migration initialization, database-backed account login/creation/password APIs, and a hidden-prompt password setup command; existing mock domain routes were retained.
- `requirements.txt` — added database dependencies.
- `README.md` — added safe database setup, migration, seed, check, and run instructions.
- `FRONTEND_STATUS.md` — documented the Admin account and Security UI, integration scope, and verification.
- `frontend/templates/workspace.html`, `frontend/static/js/core/endpoints.js`, `frontend/static/js/components/navigation.js`, `frontend/static/css/role-pages.css` — specialized Admin Users and added account-security navigation/styles.
- `tests/test_database.py` — added isolated API integration coverage for account creation and password/session behavior.

## Testing results

| Test | Result | Actual result |
|---|---|---|
| Python syntax compilation | **PASS** | `python -m py_compile app.py extensions.py models.py tests\test_database.py` completed successfully. |
| Pylance Python syntax checks | **PASS** | No syntax errors found in `app.py` or `tests/test_database.py`. |
| Focused suite | **PASS** | `python -m unittest discover -s tests -v`: all 7 tests passed. |
| SQLite migration/table creation | **PASS** | Generated and applied the initial Flask-Migrate revision to a temporary SQLite validation database; it created all 18 model tables. |
| Migration/model drift | **PASS** | A subsequent `flask db migrate` check reported “No changes in schema detected.” |
| MySQL DDL generation | **PASS** | Compiled all model tables with the MySQL dialect; verified InnoDB/utf8mb4 table options. |
| Foreign keys and relationships | **PASS** | SQLite tests inserted linked users, roles, departments, semester, mentor assignment, session, attendance, task/submission, notification, device, fingerprint mapping, instruction, and audit records. |
| Duplicate prevention and constraints | **PASS** | SQLite tests verified duplicate email, student roll number, student/semester mentor assignment, session/student attendance, task/student submission, fingerprint device/student mapping, and invalid foreign key rejection. |
| Sample CRUD | **PASS** | SQLite test created and queried related records, updated a notification read timestamp, and read it back. |
| Flask role pages | **PASS** | Test client rendered all 38 role-navigation pages, including the five Security pages. |
| Admin account API | **PASS** | Isolated SQLite test authenticated a database Admin, created Student/Mentor/Staff/HOD/Admin accounts with role profiles, and verified duplicate-email rejection and password hashes. |
| Account authorization | **PASS** | Non-admin database account was denied Admin endpoints; demo Admin token was denied database-only Admin endpoints. |
| Password change/session invalidation | **PASS** | Current-password verification, password update, old-token invalidation, hidden-prompt CLI reset, no password echo, and login with each new password passed against isolated SQLite. |
| Password audit events | **PASS** | Self-service changes and CLI resets create audit events without password values in their details. |
| Existing mock API contracts | **PASS** | Tests confirmed unauthenticated API rejection, existing HOD demo login response, mentor-student response, attendance, notifications, and task endpoints. |
| Admin account UI | **PASS** | Integrated-browser check signed in a database Admin, loaded the account list, created a Student with department/semester, and showed the new account. |
| Account Security UI | **PASS** | Integrated-browser check changed the Admin password and confirmed sign-out/redirect to `/login`. |
| Live MySQL account/API integration | **NOT TESTED** | New account/auth endpoints were tested against isolated SQLite only; no live MySQL writes were made. |
| Git whitespace check | **PASS** | `git diff --check` completed without errors. |
| MySQL service availability | **PASS** | Windows `MySQL80` service was observed in the Running state. |
| Passwordless MySQL authentication probe | **FAIL** | MySQL returned error 1045 for a root connection with no password. This was a non-credential probe, not a configured application-user test. |
| Configured MySQL connectivity | **PASS** | `python database_check.py` connected using the local `.env` to `mentor_mentee_dev` on MySQL 8.0.43; database charset/collation were `utf8mb4`/`utf8mb4_0900_ai_ci`, and existing tables use InnoDB. No credentials were printed. |
| Live MySQL model/table comparison | **PASS** | Read-only inspection found all 18 expected model tables and matching column names. User confirmed `schema.sql` was applied in MySQL Workbench. No `alembic_version` table was present. |
| Least-privilege app account | **FAIL** | The configured connection authenticates as MySQL root. The password remains local and was not displayed. |
| MySQL 8.4 migration/table creation | **NOT TESTED** | The connected server is MySQL Server 8.0.43, not the requested MySQL 8.4 LTS target. |
| MySQL seed insertion | **NOT TESTED** | `seed.sql` was not run; the existing MySQL schema was left unchanged while the user reviews the setup. |
| MySQL constraint/CRUD tests | **NOT TESTED** | The corresponding tests ran against SQLite only; MySQL-specific runtime behavior still needs validation. |

The SQLite results validate model relationships and portable constraints; they are not represented as MySQL connectivity or MySQL integration-test results.

## Known limitations

- The connected server is MySQL 8.0.43, not the selected MySQL 8.4 LTS target. No server upgrade or database changes were attempted.
- The project `.env` is present and the latest connection check passed. The source code now requires explicit `DATABASE_URL` or all `MYSQL_*` settings instead of falling back to hard-coded user/password/database values.
- The `.env` account is root rather than a dedicated application account. Use Workbench to create a database-scoped app user and update `.env` before continuing live integration or deployment.
- The connected schema already has all 18 model table names and expected columns, and the user confirmed applying `schema.sql` in Workbench. It has no Alembic revision marker; constraint parity has not been independently checked. No migrations or seed data were run.
- Seeded database accounts contain one-way hashes generated from random, unavailable demo secrets. To use a seeded/existing database Admin, run the hidden-prompt `set-user-password` CLI locally before database-backed sign-in.
- Database-backed account creation, database account login, and password change are implemented; attendance, task, notification, mentor-student, and the remaining domain APIs still use their existing mock behavior.
- MySQL-side account creation, role profiles, password changes, and audit writes have not yet been validated. Automated API tests used an isolated SQLite database.
- Attendance hardware communication, fingerprint enrollment, biometric template/image storage, and hardware-driven attendance are not implemented.
- Admin creation/password endpoints require a signed database-account session. Existing demo tokens cannot use these privileged endpoints. The rest of the mock APIs have not yet been converted to real per-role authorization or database-backed data.
- Login throttling/lockout and production session hardening have not been implemented; do not treat the current development auth integration as production-ready.

## Pending tasks

1. Make a MySQL 8.4 LTS development server available, or explicitly approve a temporary MySQL 8.0.43 development test.
2. Before any further writes, confirm the connected `mentor_mentee_dev` schema contains only expected development data and determine how to baseline its manually applied tables for Alembic.
3. Replace root credentials with a database-scoped app account in the ignored `.env`; do not send passwords in chat or commit `.env`.
4. Set a known password on the existing database Admin using the hidden-prompt command below, then test login/account creation against a dedicated development schema.
5. After confirming the target is safe to modify, baseline/apply migrations as appropriate, insert `seed.sql` in Workbench, and repeat integration tests against MySQL.

## Next development phase

Stop here for review. After the MySQL account flow is verified, the next phase can integrate the remaining domain APIs with role-based database access, while preserving the completed UI. IoT device communication remains a separate later phase.

## Commands to run

Run these from the `mentor_mentee_UI` project directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Fill the ignored .env locally after creating the dedicated database/user.
python database_check.py
python -m flask --app app db upgrade
# Optionally run seed.sql once in MySQL Workbench against mentor_mentee_dev.
# Set the password of an existing database Admin via a hidden terminal prompt:
python -m flask --app app set-user-password --email "existing.admin@college.edu"
python app.py
```

Open `http://127.0.0.1:5000`. Run the available automated checks with:

```powershell
python -m unittest discover -s tests -v
```

For future schema edits, generate and review a migration before applying it:

```powershell
python -m flask --app app db migrate -m "Describe schema change"
python -m flask --app app db upgrade
```

Use either `flask db upgrade` or `schema.sql` to create the schema, not both on the same database.
