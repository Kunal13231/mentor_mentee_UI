import hashlib
import hmac
import json
import os
import unittest
from datetime import date, time
from unittest.mock import Mock, patch

import requests
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import app
from extensions import db
from models import (
    AttendanceRecord,
    ClassSession,
    Department,
    Role,
    Semester,
    Student,
    StudentLeave,
    Subject,
    User,
    WhatsAppNotificationLog,
)
from whatsapp_service import send_absence_template


class GuardianNotificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(
            TESTING=True,
            SECRET_KEY="guardian-notification-test-secret",
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_ENGINE_OPTIONS={},
            SESSION_COOKIE_SECURE=False,
        )
        with app.app_context():
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def setUp(self):
        os.environ["WHATSAPP_MODE"] = "mock"
        os.environ.pop("WHATSAPP_TEMPLATE_NAME", None)
        with app.app_context():
            db.drop_all()
            db.create_all()
            self.create_records()
        self.client = app.test_client()
        self.admin_headers = self.login("admin")

    def tearDown(self):
        with app.app_context():
            db.session.rollback()
            db.session.remove()

    def create_records(self):
        roles = {
            name: Role(name=name, description=f"{name.title()} account")
            for name in ("student", "mentor", "staff", "hod", "admin")
        }
        department = Department(code="CS", name="Computer Science")
        other_department = Department(code="IT", name="Information Technology")
        db.session.add_all([*roles.values(), department, other_department])
        db.session.flush()

        semester = Semester(
            department=department,
            academic_year="2026-2027",
            term=5,
            starts_on=date(2026, 8, 1),
            ends_on=date(2027, 1, 31),
            is_active=True,
        )
        users = {
            name: User(
                role=roles[name],
                department=department if name != "admin" else None,
                email=f"guardian-{name}@example.edu",
                full_name=f"Guardian Test {name.title()}",
                password_hash=generate_password_hash(f"{name.title()}Password!123"),
            )
            for name in ("student", "staff", "hod", "admin")
        }
        db.session.add_all([semester, *users.values()])
        db.session.flush()
        student = Student(
            user=users["student"],
            department=department,
            semester=semester,
            roll_number="CS26001",
            division="A",
            guardian_name="Guardian One",
            guardian_country_code="+91",
            guardian_whatsapp_number="+919876543210",
            guardian_whatsapp_consent=True,
            guardian_notifications_enabled=True,
        )
        db.session.add(student)
        present_student_user = User(
            role=roles["student"],
            department=department,
            email="guardian-present@example.edu",
            full_name="Guardian Test Present",
            password_hash=generate_password_hash("PresentPassword!123"),
        )
        db.session.add(present_student_user)
        db.session.flush()
        present_student = Student(
            user=present_student_user,
            department=department,
            semester=semester,
            roll_number="CS26002",
            division="A",
        )
        subject = Subject(
            department=department,
            semester=semester,
            code="CS501",
            name="Database Systems",
        )
        db.session.add_all([student, present_student, subject])
        db.session.flush()
        class_session = ClassSession(
            subject=subject,
            semester_id=semester.id,
            recorded_by_user_id=users["staff"].id,
            session_date=date(2026, 12, 28),
            starts_at=time(9, 0),
            ends_at=time(10, 0),
            section="A",
        )
        db.session.add(class_session)
        db.session.flush()
        absent_record = AttendanceRecord(
            class_session=class_session,
            student=student,
            marked_by_user_id=users["staff"].id,
            status="absent",
            source="manual",
        )
        present_record = AttendanceRecord(
            class_session=class_session,
            student=present_student,
            marked_by_user_id=users["staff"].id,
            status="present",
            source="manual",
        )
        db.session.add_all([absent_record, present_record])
        db.session.commit()
        self.ids = {
            "admin": users["admin"].id,
            "staff": users["staff"].id,
            "hod": users["hod"].id,
            "student": student.id,
            "present_student": present_student.id,
            "attendance": absent_record.id,
            "present_attendance": present_record.id,
            "session": class_session.id,
            "department": department.id,
            "other_department": other_department.id,
            "semester": semester.id,
        }

    def login(self, role):
        csrf_token = self.client.get("/api/auth/csrf").json["data"]["csrf_token"]
        response = self.client.post(
            "/api/auth/login",
            json={
                "email": f"guardian-{role}@example.edu",
                "password": f"{role.title()}Password!123",
            },
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(response.status_code, 200)
        return {
            "Authorization": f"Bearer {response.json['data']['access_token']}",
            "X-CSRF-Token": response.json["data"]["csrf_token"],
        }

    def guardian_payload(self, **changes):
        payload = {
            "guardian_name": "Updated Guardian",
            "guardian_country_code": "+91",
            "guardian_whatsapp_number": "+91 (98765) 43210",
            "guardian_whatsapp_consent": True,
            "guardian_notifications_enabled": True,
        }
        payload.update(changes)
        return payload

    def finalize(self, headers=None):
        return self.client.post(
            f"/api/attendance/sessions/{self.ids['session']}/finalize",
            headers=headers or self.admin_headers,
        )

    def test_guardian_contact_can_be_created_and_updated(self):
        headers = self.admin_headers
        with app.app_context():
            student = db.session.get(Student, self.ids["student"])
            student.guardian_name = None
            student.guardian_country_code = None
            student.guardian_whatsapp_number = None
            student.guardian_whatsapp_consent = False
            student.guardian_notifications_enabled = False
            db.session.commit()
        response = self.client.put(
            f"/api/admin/students/{self.ids['student']}/guardian",
            json=self.guardian_payload(),
            headers=headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["data"]["guardian_whatsapp_number"], "+919876543210")
        with app.app_context():
            student = db.session.get(Student, self.ids["student"])
            self.assertEqual(student.guardian_name, "Updated Guardian")
            self.assertTrue(student.guardian_whatsapp_consent)

        updated = self.client.put(
            f"/api/admin/students/{self.ids['student']}/guardian",
            json=self.guardian_payload(
                guardian_name="Second Guardian",
                guardian_whatsapp_number="+919123456789",
            ),
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json["data"]["guardian_whatsapp_number"], "+919123456789")

    def test_invalid_guardian_phone_is_rejected(self):
        response = self.client.put(
            f"/api/admin/students/{self.ids['student']}/guardian",
            json=self.guardian_payload(guardian_whatsapp_number="not-a-number"),
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["error_code"], "VALIDATION_ERROR")

    def test_missing_guardian_number_cannot_enable_notifications(self):
        response = self.client.put(
            f"/api/admin/students/{self.ids['student']}/guardian",
            json=self.guardian_payload(
                guardian_country_code="",
                guardian_whatsapp_number="",
                guardian_whatsapp_consent=True,
            ),
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("valid number", response.json["message"])

    def test_missing_consent_cannot_enable_notifications(self):
        response = self.client.put(
            f"/api/admin/students/{self.ids['student']}/guardian",
            json=self.guardian_payload(guardian_whatsapp_consent=False),
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("consent", response.json["message"])

    def test_only_finalized_absences_are_queued_and_present_students_are_ignored(self):
        with patch("guardian_notifications.send_absence_template") as send:
            self.assertEqual(send.call_count, 0)
            response = self.finalize()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["data"]["notifications_created"], 1)
            self.assertEqual(send.call_count, 0)
        with app.app_context():
            logs = db.session.execute(db.select(WhatsAppNotificationLog)).scalars().all()
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0].attendance_id, self.ids["attendance"])
            self.assertEqual(logs[0].status, "pending")

    def test_approved_leave_skips_notification(self):
        with app.app_context():
            db.session.add(StudentLeave(
                student_id=self.ids["student"],
                starts_on=date(2026, 12, 27),
                ends_on=date(2026, 12, 29),
                status="approved",
                approved_by_user_id=self.ids["admin"],
            ))
            db.session.commit()
        response = self.finalize()
        self.assertEqual(response.status_code, 200)
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "skipped")
            self.assertIn("Approved leave", log.error_message)

    def test_worker_rechecks_leave_approved_after_finalization(self):
        self.finalize()
        with app.app_context():
            db.session.add(StudentLeave(
                student_id=self.ids["student"],
                starts_on=date(2026, 12, 28),
                ends_on=date(2026, 12, 28),
                status="approved",
                approved_by_user_id=self.ids["admin"],
            ))
            db.session.commit()
        from guardian_notifications import process_pending_notifications

        with patch("guardian_notifications.send_absence_template") as send:
            with app.app_context():
                self.assertEqual(process_pending_notifications(), 1)
            send.assert_not_called()
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "skipped")

    def test_missing_consent_is_logged_as_skipped(self):
        with app.app_context():
            student = db.session.get(Student, self.ids["student"])
            student.guardian_whatsapp_consent = False
            student.guardian_notifications_enabled = False
            db.session.commit()
        response = self.finalize()
        self.assertEqual(response.status_code, 200)
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "skipped")

    def test_duplicate_finalization_and_database_constraint_prevent_duplicates(self):
        first = self.finalize()
        second = self.finalize()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json["data"]["notifications_created"], 0)
        with app.app_context():
            original = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            db.session.add(WhatsAppNotificationLog(
                student_id=original.student_id,
                attendance_id=original.attendance_id,
                status="pending",
            ))
            with self.assertRaises(IntegrityError):
                db.session.commit()
            db.session.rollback()

    def test_cancelled_session_is_not_finalized_or_sent(self):
        cancelled = self.client.post(
            f"/api/attendance/sessions/{self.ids['session']}/cancel",
            headers=self.admin_headers,
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(self.finalize().status_code, 409)
        with app.app_context():
            self.assertEqual(db.session.get(ClassSession, self.ids["session"]).status, "cancelled")
            self.assertEqual(db.session.execute(db.select(WhatsAppNotificationLog)).scalars().all(), [])

    def test_worker_refuses_pending_notification_for_unfinalized_session(self):
        with app.app_context():
            db.session.add(WhatsAppNotificationLog(
                student_id=self.ids["student"],
                attendance_id=self.ids["attendance"],
                guardian_number="+919876543210",
                status="pending",
            ))
            db.session.commit()
        with patch("guardian_notifications.send_absence_template") as send:
            from guardian_notifications import process_pending_notifications

            with app.app_context():
                self.assertEqual(process_pending_notifications(), 1)
            self.assertEqual(send.call_count, 0)
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "skipped")

    def test_mock_worker_records_not_sent(self):
        self.finalize()
        from guardian_notifications import process_pending_notifications

        with app.app_context():
            self.assertEqual(process_pending_notifications(), 1)
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "mocked")
            self.assertIsNone(log.whatsapp_message_id)
            self.assertIsNone(log.sent_at)

    def test_cloud_api_success_uses_official_request_and_records_message_id(self):
        config = {
            "WHATSAPP_MODE": "cloud",
            "WHATSAPP_ACCESS_TOKEN": "unit-test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456",
            "WHATSAPP_BUSINESS_ACCOUNT_ID": "987654",
            "WHATSAPP_API_VERSION": "v24.0",
            "WHATSAPP_TEMPLATE_NAME": "guardian_absence_notice",
            "WHATSAPP_TEMPLATE_LANGUAGE": "en_US",
            "WHATSAPP_APP_SECRET": "unit-test-app-secret",
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "unit-test-verify-token",
            "WHATSAPP_WEBHOOK_URL": "https://example.test/webhooks/whatsapp",
        }
        response = Mock(status_code=200)
        response.json.return_value = {"messages": [{"id": "wamid.unit-test"}]}
        with patch.dict(os.environ, config, clear=False), patch(
            "whatsapp_service.requests.post", return_value=response
        ) as post:
            result = send_absence_template(
                "+919876543210", "Student Name", "2026-12-28", "Database Systems"
            )
        self.assertEqual(result.status, "sent")
        self.assertEqual(result.message_id, "wamid.unit-test")
        self.assertEqual(post.call_args.args[0], "https://graph.facebook.com/v24.0/123456/messages")
        self.assertEqual(post.call_args.kwargs["json"]["to"], "919876543210")
        self.assertEqual(
            post.call_args.kwargs["json"]["template"]["name"],
            "guardian_absence_notice",
        )
        self.assertEqual(post.call_args.kwargs["timeout"], (5, 15))

    def test_cloud_api_failure_is_safe_and_temporary_errors_are_retryable(self):
        config = {
            "WHATSAPP_MODE": "cloud",
            "WHATSAPP_ACCESS_TOKEN": "unit-test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456",
            "WHATSAPP_BUSINESS_ACCOUNT_ID": "987654",
            "WHATSAPP_API_VERSION": "v24.0",
            "WHATSAPP_TEMPLATE_NAME": "guardian_absence_notice",
            "WHATSAPP_APP_SECRET": "unit-test-app-secret",
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "unit-test-verify-token",
            "WHATSAPP_WEBHOOK_URL": "https://example.test/webhooks/whatsapp",
        }
        failure = Mock(status_code=500)
        failure.json.return_value = {"error": {"code": 2, "message": "private data"}}
        with patch.dict(os.environ, config, clear=False), patch(
            "whatsapp_service.requests.post", return_value=failure
        ):
            result = send_absence_template("+919876543210", "Name", "2026-12-28", "Subject")
        self.assertEqual(result.status, "failed")
        self.assertTrue(result.temporary)
        self.assertNotIn("private data", result.error)
        self.assertNotIn("unit-test-token", result.error)

        with patch.dict(os.environ, config, clear=False), patch(
            "whatsapp_service.requests.post", side_effect=requests.Timeout
        ):
            timeout_result = send_absence_template(
                "+919876543210", "Name", "2026-12-28", "Subject"
            )
        self.assertTrue(timeout_result.temporary)

    def test_invalid_recipient_does_not_call_cloud_api(self):
        with patch("whatsapp_service.requests.post") as post:
            result = send_absence_template("12345", "Name", "2026-12-28", "Subject")
        self.assertEqual(result.status, "failed")
        post.assert_not_called()

    def test_webhook_verification_status_update_and_duplicate_delivery(self):
        self.finalize()
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            log.status = "sent"
            log.whatsapp_message_id = "wamid.webhook-test"
            db.session.commit()
        config = {
            "WHATSAPP_MODE": "cloud",
            "WHATSAPP_ACCESS_TOKEN": "unit-test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456",
            "WHATSAPP_BUSINESS_ACCOUNT_ID": "987654",
            "WHATSAPP_API_VERSION": "v24.0",
            "WHATSAPP_TEMPLATE_NAME": "guardian_absence_notice",
            "WHATSAPP_APP_SECRET": "unit-test-app-secret",
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "unit-test-verify-token",
            "WHATSAPP_WEBHOOK_URL": "https://example.test/webhooks/whatsapp",
        }
        with patch.dict(os.environ, config, clear=False):
            verification = self.client.get(
                "/webhooks/whatsapp",
                query_string={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "unit-test-verify-token",
                    "hub.challenge": "challenge-value",
                },
            )
            self.assertEqual(verification.status_code, 200)
            self.assertEqual(verification.data, b"challenge-value")

            payload = {
                "entry": [{
                    "changes": [{
                        "value": {"statuses": [{
                            "id": "wamid.webhook-test",
                            "status": "delivered",
                            "timestamp": "1798416000",
                        }]}
                    }]
                }]
            }
            body = json.dumps(payload).encode("utf-8")
            signature = hmac.new(
                b"unit-test-app-secret", body, hashlib.sha256
            ).hexdigest()
            headers = {"X-Hub-Signature-256": f"sha256={signature}"}
            first = self.client.post("/webhooks/whatsapp", data=body, headers=headers)
            duplicate = self.client.post("/webhooks/whatsapp", data=body, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate.status_code, 200)
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            self.assertEqual(log.status, "delivered")
            self.assertIsNotNone(log.delivered_at)

    def test_invalid_webhook_signature_is_rejected(self):
        config = {
            "WHATSAPP_MODE": "cloud",
            "WHATSAPP_ACCESS_TOKEN": "unit-test-token",
            "WHATSAPP_PHONE_NUMBER_ID": "123456",
            "WHATSAPP_BUSINESS_ACCOUNT_ID": "987654",
            "WHATSAPP_API_VERSION": "v24.0",
            "WHATSAPP_TEMPLATE_NAME": "guardian_absence_notice",
            "WHATSAPP_APP_SECRET": "unit-test-app-secret",
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": "unit-test-verify-token",
            "WHATSAPP_WEBHOOK_URL": "https://example.test/webhooks/whatsapp",
        }
        with patch.dict(os.environ, config, clear=False):
            response = self.client.post(
                "/webhooks/whatsapp",
                data=b'{"entry":[]}',
                headers={"X-Hub-Signature-256": "sha256=invalid"},
            )
        self.assertEqual(response.status_code, 401)

    def test_failed_notification_can_be_retried_by_admin(self):
        self.finalize()
        with app.app_context():
            log = db.session.execute(db.select(WhatsAppNotificationLog)).scalar_one()
            log.status = "failed"
            log.attempt_count = 3
            db.session.commit()
            log_id = log.id
        response = self.client.post(
            f"/api/admin/guardian-notifications/{log_id}/retry",
            json={},
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 200)
        with app.app_context():
            log = db.session.get(WhatsAppNotificationLog, log_id)
            self.assertEqual(log.status, "pending")
            self.assertEqual(log.attempt_count, 0)

    def test_unauthorized_role_cannot_view_contacts_or_finalize(self):
        student_headers = self.login("student")
        contacts = self.client.get(
            "/api/admin/guardian-contacts", headers=student_headers
        )
        finalized = self.finalize(headers=student_headers)
        self.assertEqual(contacts.status_code, 403)
        self.assertEqual(finalized.status_code, 403)

    def test_existing_mock_attendance_apis_remain_available(self):
        student_headers = self.login("student")
        summary = self.client.get(
            "/api/attendance/student/me/summary", headers=student_headers
        )
        history = self.client.get(
            "/api/attendance/student/me/history", headers=student_headers
        )
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json["data"]["overall"], 82)
        self.assertEqual(history.status_code, 200)
        self.assertGreater(history.json["data"]["total"], 0)

    def test_admin_notification_dashboard_masks_numbers_and_supports_filters(self):
        self.finalize()
        response = self.client.get(
            "/api/admin/guardian-notifications?q=CS26001&status=pending&page=1&per_page=5",
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 200)
        item = response.json["data"]["items"][0]
        self.assertNotIn("+919876543210", item["guardian_number"])
        self.assertEqual(response.json["data"]["stats"]["total"], 1)
        self.assertEqual(response.json["data"]["total"], 1)
        page = self.client.get("/admin/guardian-notifications")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Notification history", page.data)


if __name__ == "__main__":
    unittest.main()
