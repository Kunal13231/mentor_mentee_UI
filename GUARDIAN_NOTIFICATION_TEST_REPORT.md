# Guardian WhatsApp Notification Test Report

Date: 2026-12-29

## Scope

The implementation was tested with isolated Flask-SQLAlchemy SQLite databases and mocked HTTP responses. It was not tested against live Meta credentials, live Meta delivery, a Meta-approved template, or a public HTTPS webhook callback.

## Test command

```powershell
python -m unittest discover -s tests -v
```

## Results

The complete suite ran 37 tests successfully.

The guardian-focused suite covered 21 notification and integration cases:

- Guardian information create/update
- E.164 and invalid-country/invalid-phone validation
- Missing guardian number
- Missing guardian consent
- Notifications disabled
- Present student ignored
- Absent student eligible
- Approved leave skip
- Leave approved after queueing
- Unfinalized and cancelled sessions
- Duplicate finalization
- Database unique attendance constraint
- Mock worker result
- Mock API success without external HTTP
- Meta HTTP success payload and official endpoint shape
- Meta HTTP failure, timeout, and safe error text
- Invalid recipient no-send guard
- Webhook verification/signature rejection
- Sent/delivered/read status updates and duplicate callback handling
- Failed notification manual retry
- Unauthorized guardian/contact/finalize access
- Existing mock attendance summary/history regression
- Admin list masking and filter/search behavior

The existing suite continued to pass for authentication, role navigation, account creation/password change, registration OTP behavior, database model constraints, and mock attendance contracts.

## Migration verification

Revision `c6d12a9e83f0` was verified through a disposable SQLite upgrade/downgrade/upgrade cycle:

```text
flask db upgrade
flask db downgrade b4e1c08d93a7
flask db upgrade
```

The migration applied successfully at a MySQL 8.0.43 live development database and reported migration head `c6d12a9e83f0`.

## Live database status

- Database recreated: `mentor_mentee_dev`
- Character set/collation: `utf8mb4` / `utf8mb4_0900_ai_ci`
- Storage engine: InnoDB
- Migration head: `c6d12a9e83f0`
- Demo seed: roles, department, semester, users, students, staff, mentor assignment, device, class session, and attendance fixtures inserted
- Runtime username: `mentor_mentee_app`
- Runtime password: stored only in the ignored local `.env`
- Temporary privilege state: `mentor_mentee_app` currently has `ALL PRIVILEGES` on `mentor_mentee_dev.*` because the MySQL administrator password was not provided for the final restriction step
- Required follow-up: connect with a migration administrator and run:

  ```sql
  REVOKE ALL PRIVILEGES ON mentor_mentee_dev.*
    FROM 'mentor_mentee_app'@'127.0.0.1';
  GRANT SELECT, INSERT, UPDATE, DELETE ON mentor_mentee_dev.*
    TO 'mentor_mentee_app'@'127.0.0.1';
  FLUSH PRIVILEGES;
  ```

## Security checks

Passed:

- Admin-only guardian/contact/dashboard APIs
- CSRF protection for guardian updates, retries, and attendance lifecycle mutations
- Department-aware Staff/HOD finalization/cancellation authorization
- Guardian number normalization and E.164 validation
- Consent/enable checks
- Database duplicate constraint
- Number masking in list responses
- Webhook HMAC signature verification
- Safe mock default
- Access token kept out of frontend code and logs
- Raw webhook/API response bodies not persisted
- Mock HTTP success/failure tests

Remaining:

- Live Meta Cloud API delivery
- Meta template approval and parameter layout
- Public HTTPS webhook delivery
- Least-privilege MySQL grant restriction
- Production guardian consent evidence
- Real SMS/WhatsApp operator policy review

## Not tested

- Real Meta message acceptance/delivery
- Meta status callback behavior outside a signed mock payload
- Public DNS/TLS routing
- Multiple-worker process concurrency on MySQL
- ESP32/R307S hardware integration
- Background worker as a production service/Windows Service/container
- Exactly-once external delivery across a crash after Meta accepts a message but before MySQL stores the message ID
