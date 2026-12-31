# Guardian WhatsApp Notifications: Setup

## What this adds

The module stores guardian details on the existing `students` profile, finalizes persisted `class_sessions`, and queues only explicit `absent` `attendance_records`. It does not replace the existing sample attendance summary/history APIs or implement any IoT device behavior.

An eligible absent record must have a finalized, non-cancelled session, no overlapping approved `student_leaves` record, a valid guardian E.164 number, recorded WhatsApp consent, and notifications enabled. A unique database constraint allows at most one notification log per attendance record. Present/excused records are ignored. Ineligible absent records are retained as `skipped` outcomes.

## Safe installation

1. Use the existing dedicated development MySQL database. Back it up and confirm the selected database before applying any schema change.
2. Install the declared dependencies from the application directory:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Keep `WHATSAPP_MODE=mock` (the default) and apply the additive migration:

   ```powershell
   python -m flask --app app db upgrade
   ```

   This adds nullable guardian fields, a default-open session lifecycle, approved leave storage, and the notification outbox. Existing student records remain disabled with no consent. Do not execute this against production until it has been reviewed, backed up, and approved.

4. Sign in as a database-backed Admin and open `/admin/guardian-notifications`. Edit student contact details there, or supply the guardian fields when creating a Student account under Admin → Users. Record consent separately from the enabled toggle. Numbers are masked in lists and are stored as E.164.

5. Connect the existing attendance writer to the database-backed finalization endpoint after its attendance transaction completes:

   ```text
   POST /api/attendance/sessions/{class_session_id}/finalize
   ```

   The caller must be a database Admin, or Staff/HOD in the session's department, and provide its usual authenticated session/bearer token plus CSRF token. The route commits finalization and outbox rows in one transaction. Cancel a session with `POST /api/attendance/sessions/{class_session_id}/cancel`; cancelled sessions are never dispatched.

   The current attendance UI and summary/history APIs are sample-data previews, and the repository has no live attendance-write/finalize workflow. This endpoint is the integration point for a database-backed manual attendance writer; it deliberately does not alter preview calculations or invent attendance records for students without an explicit attendance row.

6. Start one or more background workers as a separate process:

   ```powershell
   python -m flask --app app process-whatsapp-notifications --loop
   ```

   The database row lock/lease prevents concurrent workers from claiming the same pending record on the configured MySQL target. Pending work survives app/worker restarts. In mock mode the worker records `mocked` and never opens a connection to Meta. For a one-time drain, omit `--loop`.

7. Failed records can be reviewed and manually queued for retry from the Admin page after fixing the underlying configuration/contact issue. Manual retry resets the attempt counter; the worker performs at most three automatic attempts per retry cycle for transient failures.

## Approved leave integration

No leave request/approval feature existed in the inspected application. The migration adds `student_leaves` so an approved date range can be checked at both finalization and send time. The existing leave approval process (if maintained outside this repository) must write the student's approved date range and `status='approved'` there before finalization or dispatch. Pending, rejected, and cancelled leave records do not suppress the message.

## Production activation

Do not enable Cloud mode until the Meta app, linked WhatsApp business phone number, access token, business account, API version, public HTTPS webhook, and approved Utility template are ready. Follow [WHATSAPP_API_CONFIGURATION.md](./WHATSAPP_API_CONFIGURATION.md), enter the values only in the ignored local/deployment environment, and set `WHATSAPP_MODE=cloud` only after verifying the template is approved and the callback is registered.

Before Cloud mode:

- Set `SESSION_COOKIE_SECURE=true` and serve the application behind HTTPS.
- Use a least-privilege runtime database account and a separate reviewed migration account.
- Keep `.env` out of source control and never put Meta secrets in browser code, request URLs, screenshots, or logs.
- Verify the Admin page and webhook with mock/test data before processing real absence records.
- Obtain and retain documented guardian opt-in as required by local policy and Meta's messaging rules.

See [GUARDIAN_NOTIFICATION_TEST_REPORT.md](./GUARDIAN_NOTIFICATION_TEST_REPORT.md) for the isolated verification scope and what has not been tested against Meta or the configured MySQL database.
