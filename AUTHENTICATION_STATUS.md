# Authentication and RBAC Status

Updated: 2026-12-20

## Implemented authentication features

- Database-backed login using SQLAlchemy `User` records and MySQL-compatible configuration.
- Werkzeug password hashing and verification; plaintext passwords are never stored.
- Session-fixation protection by clearing and rebuilding the Flask session after login.
- 30-minute authenticated session lifetime and server-side account/password invalidation.
- Remember-me-compatible permanent cookie support; secure cookie flags are environment-configurable.
- HttpOnly and SameSite=Lax session cookies.
- Logout endpoint that clears the server-side session.
- Login-page redirection for already authenticated users.
- Custom CSRF protection for login, logout, password change, and Admin account creation.
- Generic login, invalid-password, inactive-account, missing-account, and expired-session handling.
- Signed bearer tokens remain supported for API compatibility, but every database/session authorization check validates the current account and password hash.
- Existing demo credential fallback was removed.

## Role permission matrix

| Capability | Student | Mentor | Staff | HOD | Admin |
|---|---:|---:|---:|---:|---:|
| Own role dashboard and pages | Yes | Yes | Yes | Yes | Yes |
| Cross-role dashboard/page access | No | No | No | No | No |
| Student attendance APIs | Yes | No | No | No | No |
| Mentor student API | No | Yes | No | No | No |
| Notifications/tasks | Authenticated role | Authenticated role | Authenticated role | Authenticated role | Authenticated role |
| Admin account list/options/creation | No | No | No | No | Yes |
| Self-service password change | Yes | Yes | Yes | Yes | Yes |

## Files created or modified

Modified:
- `app.py`
- `.env.example`
- `frontend/templates/login.html`
- `frontend/templates/base.html`
- `frontend/static/js/core/api.js`
- `frontend/static/js/components/navigation.js`
- `frontend/static/js/pages/student-dashboard.js`
- `tests/test_database.py`

Created:
- `AUTHENTICATION_STATUS.md`

No database schema or migration changes were made.

## Security measures

- SQLAlchemy ORM parameterization prevents direct SQL injection through account lookups.
- Passwords use Werkzeug one-way password hashes.
- Session secret and database credentials are read from environment variables.
- Secret keys are never placed in frontend responses or logs.
- Session cookies are HttpOnly and SameSite=Lax.
- `SESSION_COOKIE_SECURE` can be enabled for HTTPS deployments.
- CSRF tokens are required for authentication mutations and Admin account mutations.
- Role authorization is enforced with reusable `login_required` and `roles_required` decorators and request-level checks.
- Password changes and account deactivation invalidate existing signed access credentials.
- Session login time is checked independently of cookie lifetime.
- No password values are included in audit details or login responses.

## Testing results

| Test | Result | Actual result |
|---|---|---|
| Python syntax compilation | PASS | `app.py`, models, extensions, and tests compiled successfully. |
| Authentication security contracts | PASS | Missing CSRF, invalid bearer tokens, logout CSRF, session-fixation token rotation, and malformed session values were tested. |
| Database model suite | PASS | 4 database/model tests passed. |
| Successful login | PASS | All five role fixtures returned 200 and role-specific redirects. |
| Invalid password | PASS | Login returned 401 `INVALID_CREDENTIALS`. |
| Non-existent user | PASS | Login returned 401 `INVALID_CREDENTIALS`. |
| Inactive user | PASS | Login returned 401 `INVALID_CREDENTIALS`. |
| Successful logout | PASS | Logout returned 200 and the dashboard redirected to login. |
| Session expiration | PASS | A 31-minute session was rejected and redirected to login. |
| Unauthenticated dashboard access | PASS | `/admin/dashboard` returned a login redirect. |
| Admin role permissions | PASS | Admin dashboard and Admin APIs passed role checks. |
| HOD role permissions | PASS | HOD dashboard passed and cross-role mentor API was denied. |
| Staff role permissions | PASS | Staff dashboard passed; cross-role dashboard access was denied. |
| Mentor role permissions | PASS | Mentor dashboard and mentor student API passed. |
| Student role permissions | PASS | Student dashboard and student context passed. |
| Unauthorized cross-role access | PASS | Student dashboard access was denied to non-students and mentor API was denied to students. |
| Protected Admin API | PASS | Student bearer access returned 403. |
| Password change/invalidation | PASS | Password change succeeded and old signed credentials were invalidated. |
| CSRF mutations | PASS | Login/logout/password-change/Admin POST paths use CSRF validation. |

Full suite command result: **PASS** - 11 tests ran successfully against isolated SQLite.

Live MySQL connectivity: **PASS** - MySQL 8.0.43, `mentor_mentee_dev`, utf8mb4/utf8mb4_0900_ai_ci, and InnoDB were confirmed. The live account is configured as MySQL `root`; replace it with a dedicated least-privilege application account before deployment.

Live MySQL authentication: **PARTIAL** - the supplied Admin password passed against `admin@college.edu` and returned HTTP 200. The supplied Student password was rejected by `student@college.edu` with HTTP 401, so no live Student credential is currently verified. No password was printed or changed. The live Student hash must be reset securely after separate approval if the supplied password is intended for that account.

Live MySQL protected-route verification: **PASS for Admin** - `/admin/dashboard` returned 200 and `/api/admin/users` returned 200 for the live database session. Logout returned 200 and cleared the browser/dashboard session.

Live pre-fix logout/bearer audit: **FOUND** - after logout, the Admin dashboard returned 302 while a pre-logout signed bearer token could still access `/api/admin/users` with HTTP 200.

## Known issues

- Remaining attendance, task, notification, and mentor-student data APIs are mock data; their authorization is now protected but their data is not yet database-backed.
- Browser-only remember-me storage remains compatible, while the server-side session is the authoritative authentication state.
- Login throttling and account lockout are not implemented.
- HTTPS deployments must set `SESSION_COOKIE_SECURE=true`; local HTTP development uses `SESSION_COOKIE_SECURE=false` in the ignored local `.env`.
- Existing signed bearer tokens are compatibility tokens and should not be considered a substitute for server-side sessions in browser flows.

## Security and authentication audit

### Audit findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | app.py | 249, 276-291, 398-402 | **Resolved:** Logout now records the active bearer nonce in a server-side revocation set and signed bearer authentication rejects revoked nonce values. | 9/10 |
| 2 | 🟡 MEDIUM | app.py | 82-85 | **Resolved:** `SESSION_COOKIE_SECURE` now defaults to true; `.env.example` contains an explicit false value for local HTTP only and HTTPS deployments should leave it true. | 8/10 |
| 3 | 🟡 MEDIUM | tests/test_database.py | 581-615, 620-716 | **Resolved:** Tests now assert cookie HttpOnly/SameSite/Secure attributes, bearer rejection after logout, successful bearer re-login with a fresh nonce, and Staff/HOD cross-role denials. | 9/10 |

### Verified controls

- SQLAlchemy parameterized account lookup is used for login.
- Werkzeug password hashes are verified with `check_password_hash`; plaintext passwords are not stored.
- Login clears and rebuilds the Flask session, preventing session fixation.
- Server-side session identity, login timestamp, active status, and password-hash fingerprint are revalidated on each request.
- Sessions expire after 30 minutes.
- Logout requires CSRF and clears the Flask session.
- Login, logout, password change, and Admin account mutation paths use CSRF protection.
- Dashboards and role-specific APIs use `login_required` and `roles_required`.
- All five role names exist in the database: Admin, HOD, Staff, Mentor, and Student.
- Live MySQL connectivity, utf8mb4, and InnoDB were confirmed.
- Live Admin login passed; live Student login did not pass with the supplied password.

### Prepared least-privilege MySQL configuration

No database user or grant was created or modified. Before production or deployment use, replace the root account only after explicit approval.

Runtime application account (execute manually only after approval):

```sql
CREATE USER 'mentor_mentee_app'@'127.0.0.1'
  IDENTIFIED BY '<generated-local-password>';

GRANT SELECT, INSERT, UPDATE, DELETE
  ON mentor_mentee_dev.*
  TO 'mentor_mentee_app'@'127.0.0.1';

FLUSH PRIVILEGES;
```

Store only the generated password in the local `.env`:

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=mentor_mentee_dev
MYSQL_USER=mentor_mentee_app
MYSQL_PASSWORD=<generated-local-password>
SESSION_COOKIE_SECURE=true
```

Database migrations and DDL require a separate migration/admin account and must not use the runtime application account. The runtime account should not receive `ALL`, `CREATE`, `ALTER`, `DROP`, `GRANT OPTION`, or global administrative privileges.

## Pending work

- Validate authentication and role accounts against live MySQL.
- Replace root MySQL credentials with a dedicated least-privilege account.
- Convert remaining mock domain APIs to database-backed, role-specific queries.
- Add login throttling or account lockout if required by operational policy.
- Add a database-backed session revocation table for stronger server-side revocation if needed.
- Audit all future routes and APIs with the role matrix.

## Commands

Run from `mentor_mentee_UI`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Fill database settings and generate a local SESSION_SECRET
python database_check.py
python -m unittest discover -s tests -v
python app.py
```

Open `http://127.0.0.1:5000/login`.
