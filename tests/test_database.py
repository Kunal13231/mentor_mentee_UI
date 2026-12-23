import unittest
from datetime import date, datetime, time, timedelta, timezone
import os

from flask import Flask
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import mysql
from werkzeug.security import check_password_hash, generate_password_hash

os.environ.setdefault("DATABASE_URL", "sqlite://")

from app import (
    AUTH_CREDENTIAL_FINGERPRINT_KEY,
    AUTH_LOGIN_AT_KEY,
    AUTH_USER_ID_KEY,
    REVOKED_ACCESS_TOKEN_NONCES,
    ROLE_PAGES,
    app,
)
from extensions import db
from models import (
    AttendanceRecord,
    AuditLog,
    ClassSession,
    Department,
    FingerprintMapping,
    Instruction,
    IoTDevice,
    Mentor,
    MentorAssignment,
    Notification,
    Role,
    Semester,
    Staff,
    Student,
    Subject,
    Task,
    TaskSubmission,
    User,
)


class DatabaseModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database_app = Flask("database-test")
        cls.database_app.config.update(
            TESTING=True, SQLALCHEMY_DATABASE_URI="sqlite://", SQLALCHEMY_ENGINE_OPTIONS={}
        )
        db.init_app(cls.database_app)
        cls.app_context = cls.database_app.app_context()
        cls.app_context.push()

        engine = db.engine

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.drop_all()
        cls.app_context.pop()

    def setUp(self):
        db.drop_all()
        db.create_all()
        self.records = self.create_records()

    def tearDown(self):
        db.session.rollback()
        db.session.remove()

    def create_records(self):
        roles = {
            name: Role(name=name, description=f"{name.title()} account")
            for name in ("student", "mentor", "staff", "hod", "admin")
        }
        department = Department(code="CS", name="Computer Science")
        db.session.add_all([*roles.values(), department])
        db.session.flush()

        semester = Semester(
            department=department,
            academic_year="2026-2027",
            term=5,
            starts_on=date(2026, 8, 1),
            ends_on=date(2026, 12, 31),
            is_active=True,
        )
        db.session.add(semester)
        db.session.flush()

        users = {
            name: User(
                role=roles[name],
                department=department,
                email=f"{name}@example.edu",
                full_name=f"Demo {name.title()}",
                password_hash="pbkdf2:sha256$test-hash",
            )
            for name in roles
        }
        db.session.add_all(users.values())
        db.session.flush()

        student = Student(
            user=users["student"],
            department=department,
            semester=semester,
            roll_number="CS26001",
            division="A",
        )
        other_student = Student(
            user=User(
                role=roles["student"],
                department=department,
                email="student2@example.edu",
                full_name="Demo Student Two",
                password_hash="pbkdf2:sha256$test-hash",
            ),
            department=department,
            semester=semester,
            roll_number="CS26002",
            division="A",
        )
        mentor = Mentor(user=users["mentor"], employee_number="EMP-M-01")
        staff = Staff(
            user=users["staff"],
            employee_number="EMP-S-01",
            job_title="Subject instructor",
        )
        subject = Subject(
            department=department,
            semester=semester,
            code="CS501",
            name="Database Systems",
        )
        device = IoTDevice(
            department=department,
            device_code="CS-LAB-01",
            name="Computer Lab Attendance Device",
            hardware_model="ESP32-WROOM-32 + R307S",
        )
        db.session.add_all(
            [student, other_student, mentor, staff, subject, device]
        )
        db.session.flush()

        assignment = MentorAssignment(
            mentor=mentor,
            student=student,
            semester_id=semester.id,
            starts_on=date(2026, 8, 1),
        )
        class_session = ClassSession(
            subject=subject,
            semester_id=semester.id,
            recorded_by_user_id=users["staff"].id,
            session_date=date(2026, 12, 17),
            starts_at=time(9, 0),
            ends_at=time(10, 0),
            section="A",
        )
        task = Task(
            creator=users["mentor"],
            department=department,
            semester=semester,
            subject=subject,
            title="DBMS mini project abstract",
        )
        instruction = Instruction(
            publisher=users["mentor"],
            department=department,
            audience_role=roles["student"],
            title="Project review guidance",
            body="Bring a draft abstract for review.",
            status="published",
        )
        notification = Notification(
            recipient=users["student"],
            sender=users["mentor"],
            title="Mentor meeting",
            message="Please meet this week.",
        )
        fingerprint_mapping = FingerprintMapping(
            device=device,
            student=student,
            fingerprint_id=7,
        )
        audit_log = AuditLog(
            actor=users["admin"],
            action="demo.record.created",
            entity_type="task",
            entity_id="1",
            details={"source": "unit-test"},
        )
        db.session.add_all(
            [
                assignment,
                class_session,
                task,
                instruction,
                notification,
                fingerprint_mapping,
                audit_log,
            ]
        )
        db.session.flush()

        attendance = AttendanceRecord(
            class_session=class_session,
            student=student,
            device=device,
            marked_by_user_id=users["staff"].id,
            status="present",
            source="device",
        )
        submission = TaskSubmission(
            task=task,
            student=student,
            content="Project abstract draft",
            status="submitted",
            submitted_at=datetime(2026, 12, 17, 12, 0),
        )
        db.session.add_all([attendance, submission])
        db.session.commit()

        return {
            "roles": roles,
            "department": department,
            "semester": semester,
            "users": users,
            "student": student,
            "other_student": other_student,
            "mentor": mentor,
            "subject": subject,
            "device": device,
            "assignment": assignment,
            "class_session": class_session,
            "task": task,
            "notification": notification,
            "fingerprint_mapping": fingerprint_mapping,
        }

    def assert_integrity_error(self, record):
        db.session.add(record)
        with self.assertRaises(IntegrityError):
            db.session.commit()
        db.session.rollback()

    def test_relationships_crud_and_iot_mapping(self):
        records = self.records
        student = db.session.get(Student, records["student"].id)
        self.assertEqual(student.user.role.name, "student")
        self.assertEqual(student.department.name, "Computer Science")
        self.assertEqual(student.mentor_assignments[0].mentor.user.full_name, "Demo Mentor")
        self.assertEqual(student.attendance_records[0].device.device_code, "CS-LAB-01")
        self.assertEqual(student.task_submissions[0].task.subject.code, "CS501")
        self.assertEqual(
            records["fingerprint_mapping"].student.user.email, "student@example.edu"
        )
        self.assertNotIn("template", FingerprintMapping.__table__.columns)

        records["notification"].read_at = datetime(2026, 12, 18, 9, 30)
        db.session.commit()
        self.assertIsNotNone(
            db.session.get(Notification, records["notification"].id).read_at
        )

    def test_duplicate_records_are_rejected(self):
        records = self.records
        student = records["student"]
        user = records["users"]["student"]

        self.assert_integrity_error(
            User(
                role=records["roles"]["student"],
                email=user.email,
                full_name="Duplicate email",
                password_hash="hash",
            )
        )
        self.assert_integrity_error(
            Student(
                user=records["users"]["hod"],
                department=records["department"],
                semester=records["semester"],
                roll_number=student.roll_number,
                division="A",
            )
        )
        self.assert_integrity_error(
            MentorAssignment(
                mentor=records["mentor"],
                student=student,
                semester_id=records["semester"].id,
                starts_on=date(2026, 8, 1),
            )
        )
        self.assert_integrity_error(
            AttendanceRecord(
                class_session=records["class_session"],
                student=student,
                status="present",
            )
        )
        self.assert_integrity_error(
            TaskSubmission(
                task=records["task"],
                student=student,
                status="draft",
            )
        )
        self.assert_integrity_error(
            FingerprintMapping(
                device=records["device"],
                student=student,
                fingerprint_id=8,
            )
        )

    def test_foreign_key_and_value_constraints(self):
        self.assert_integrity_error(
            User(
                role_id=9999,
                email="orphan@example.edu",
                full_name="Orphan User",
                password_hash="hash",
            )
        )

    def test_models_emit_mysql_innodb_utf8mb4_ddl(self):
        statement = str(CreateTable(Student.__table__).compile(dialect=mysql.dialect()))
        self.assertIn("ENGINE=InnoDB", statement)
        self.assertIn("CHARSET=utf8mb4", statement)


class ExistingFrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(
            TESTING=True,
            SECRET_KEY="integration-test-secret",
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_ENGINE_OPTIONS={},
            SESSION_COOKIE_SECURE=True,
        )
        with app.app_context():
            db.create_all()
            roles = {
                name: Role(name=name, description=f"{name.title()} account")
                for name in ("student", "mentor", "staff", "hod", "admin")
            }
            department = Department(code="IT", name="Information Technology")
            db.session.add_all([*roles.values(), department])
            db.session.flush()
            semester = Semester(
                department=department,
                academic_year="2026-2027",
                term=5,
                starts_on=date(2026, 8, 1),
                ends_on=date(2026, 12, 31),
                is_active=True,
            )
            admin = User(
                role=roles["admin"],
                department=department,
                email="admin.integration@example.edu",
                full_name="Integration Admin",
                password_hash=generate_password_hash("AdminInitial!Password123"),
            )
            role_users = [
                User(
                    role=roles[name],
                    department=department,
                    email=f"{name}.integration@example.edu",
                    full_name=f"Integration {name.title()}",
                    password_hash=generate_password_hash(f"{name.title()}Initial!Password123"),
                )
                for name in ("student", "mentor", "staff", "hod")
            ]
            inactive = User(
                role=roles["student"],
                department=department,
                email="inactive.integration@example.edu",
                full_name="Inactive Integration Student",
                password_hash=generate_password_hash("InactiveInitial!Password123"),
                is_active=False,
            )
            db.session.add_all([semester, admin, *role_users, inactive])
            db.session.commit()
            cls.department_id = department.id
            cls.semester_id = semester.id

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def setUp(self):
        self.client = app.test_client()
        REVOKED_ACCESS_TOKEN_NONCES.clear()
        with self.client.session_transaction() as browser_session:
            browser_session["_csrf_token"] = "test-csrf-token"

    def login(self, email, password):
        csrf = self.client.get("/api/auth/csrf")
        token = csrf.json["data"]["csrf_token"]
        return self.client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": token},
        )

    def test_database_account_creation_authorization_and_password_change(self):
        login = self.login(
            "admin.integration@example.edu",
            "AdminInitial!Password123",
        )
        self.assertEqual(login.status_code, 200)
        admin_token = login.json["data"]["access_token"]
        admin_csrf = login.json["data"]["csrf_token"]
        admin_headers = {
            "Authorization": f"Bearer {admin_token}",
            "X-CSRF-Token": admin_csrf,
        }

        options = self.client.get("/api/admin/account-options", headers=admin_headers)
        self.assertEqual(options.status_code, 200)
        self.assertEqual(
            set(options.json["data"]["roles"]),
            {"student", "mentor", "staff", "hod", "admin"},
        )

        department_id = self.department_id
        semester_id = self.semester_id
        accounts = [
            {
                "full_name": "Integration Student",
                "email": "created.student.integration@example.edu",
                "role": "student",
                "password": "StudentInitial!Password123",
                "department_id": department_id,
                "semester_id": semester_id,
                "roll_number": "IT-TEST-01",
                "division": "A",
            },
            {
                "full_name": "Integration Mentor",
                "email": "created.mentor.integration@example.edu",
                "role": "mentor",
                "password": "MentorInitial!Password123",
                "department_id": department_id,
                "employee_number": "M-TEST-01",
                "max_mentees": 15,
            },
            {
                "full_name": "Integration Staff",
                "email": "created.staff.integration@example.edu",
                "role": "staff",
                "password": "StaffInitial!Password123",
                "department_id": department_id,
                "employee_number": "S-TEST-01",
                "job_title": "Lab instructor",
            },
            {
                "full_name": "Integration HOD",
                "email": "created.hod.integration@example.edu",
                "role": "hod",
                "password": "HodInitial!Password123",
                "department_id": department_id,
            },
            {
                "full_name": "Additional Integration Admin",
                "email": "admin2.integration@example.edu",
                "role": "admin",
                "password": "AdminExtra!Password123",
            },
        ]
        created = {}
        for account in accounts:
            with self.subTest(role=account["role"], email=account["email"]):
                response = self.client.post(
                    "/api/admin/users", json=account, headers=admin_headers
                )
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.json["data"]["role"], account["role"])
                created[account["role"]] = response.json["data"]["id"]

        duplicate = self.client.post(
            "/api/admin/users", json=accounts[0], headers=admin_headers
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json["error_code"], "DUPLICATE_EMAIL")

        with app.app_context():
            created_student_user = db.session.get(User, created["student"])
            student = created_student_user.student_profile
            self.assertEqual(student.roll_number, "IT-TEST-01")
            self.assertEqual(created_student_user.department.code, "IT")
            mentor_user = db.session.get(User, created["mentor"])
            self.assertEqual(mentor_user.mentor_profile.employee_number, "M-TEST-01")
            staff_user = db.session.get(User, created["staff"])
            self.assertEqual(staff_user.staff_profile.job_title, "Lab instructor")
            self.assertTrue(
                check_password_hash(
                    created_student_user.password_hash,
                    "StudentInitial!Password123",
                )
            )
            self.assertNotEqual(
                created_student_user.password_hash, "StudentInitial!Password123"
            )

        student_login = self.login(
            "created.student.integration@example.edu",
            "StudentInitial!Password123",
        )
        self.assertEqual(student_login.status_code, 200)
        student_token = student_login.json["data"]["access_token"]
        forbidden = self.client.get(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(forbidden.json["error_code"], "FORBIDDEN")

        admin_relogin = self.login(
            "admin.integration@example.edu",
            "AdminInitial!Password123",
        )
        self.assertEqual(admin_relogin.status_code, 200)
        admin_relogin_headers = {
            "Authorization": f"Bearer {admin_relogin.json['data']['access_token']}",
            "X-CSRF-Token": admin_relogin.json["data"]["csrf_token"],
        }
        changed = self.client.post(
            "/api/auth/change-password",
            json={
                "current_password": "AdminInitial!Password123",
                "new_password": "AdminUpdated!Password456",
            },
            headers=admin_relogin_headers,
        )
        self.assertEqual(changed.status_code, 200)
        invalidated_token = self.client.get("/api/admin/users", headers=admin_headers)
        self.assertEqual(invalidated_token.status_code, 401)
        with app.app_context():
            password_event = db.session.execute(
                db.select(AuditLog).where(AuditLog.action == "account.password_changed")
            ).scalar_one()
            self.assertEqual(password_event.details, {"source": "self_service"})
            self.assertNotIn("password", str(password_event.details).lower())
        new_login = self.login(
            "admin.integration@example.edu",
            "AdminUpdated!Password456",
        )
        self.assertEqual(new_login.status_code, 200)

        reset_password = "AdminCliReset!Password789"
        cli_result = app.test_cli_runner().invoke(
            args=[
                "set-user-password",
                "--email",
                "admin.integration@example.edu",
            ],
            input=f"{reset_password}\n{reset_password}\n",
        )
        self.assertEqual(cli_result.exit_code, 0, cli_result.output)
        self.assertNotIn(reset_password, cli_result.output)
        cli_login = self.login(
            "admin.integration@example.edu",
            reset_password,
        )
        self.assertEqual(cli_login.status_code, 200)

    def test_login_errors_inactive_and_logout(self):
        invalid_password = self.login(
            "admin.integration@example.edu",
            "WrongPassword123!",
        )
        self.assertEqual(invalid_password.status_code, 401)
        self.assertEqual(invalid_password.json["error_code"], "INVALID_CREDENTIALS")

        nonexistent = self.login(
            "missing.integration@example.edu",
            "MissingPassword123",
        )
        self.assertEqual(nonexistent.status_code, 401)

        inactive = self.login(
            "inactive.integration@example.edu",
            "InactiveInitial!Password123",
        )
        self.assertEqual(inactive.status_code, 401)

        login = self.login(
            "student.integration@example.edu",
            "StudentInitial!Password123",
        )
        self.assertEqual(login.status_code, 200)
        csrf = login.json["data"]["csrf_token"]
        logout = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(
            self.client.get("/student/dashboard").status_code,
            302,
        )

    def test_authentication_security_contracts(self):
        with self.client.session_transaction() as browser_session:
            browser_session.clear()
        csrf_response = self.client.get("/api/auth/csrf")
        cookie_headers = "\n".join(csrf_response.headers.getlist("Set-Cookie"))
        self.assertIn("HttpOnly", cookie_headers)
        self.assertIn("SameSite=Lax", cookie_headers)
        self.assertIn("Secure", cookie_headers)

        missing_login_csrf = self.client.post(
            "/api/auth/login",
            json={
                "email": "student.integration@example.edu",
                "password": "StudentInitial!Password123",
            },
            headers={"Accept": "application/json"},
        )
        self.assertEqual(missing_login_csrf.status_code, 403)
        self.assertEqual(missing_login_csrf.json["error_code"], "CSRF_INVALID")

        invalid_bearer = self.client.get(
            "/api/tasks",
            headers={"Authorization": "Bearer not-a-valid-token"},
        )
        self.assertEqual(invalid_bearer.status_code, 401)
        self.assertEqual(invalid_bearer.json["error_code"], "UNAUTHENTICATED")

        login = self.login(
            "student.integration@example.edu",
            "StudentInitial!Password123",
        )
        self.assertEqual(login.status_code, 200)
        csrf = login.json["data"]["csrf_token"]
        access_token = login.json["data"]["access_token"]
        self.assertNotEqual(csrf, "test-csrf-token")

        missing_logout_csrf = self.client.post(
            "/api/auth/logout",
            headers={"Accept": "application/json"},
        )
        self.assertEqual(missing_logout_csrf.status_code, 403)
        self.assertEqual(missing_logout_csrf.json["error_code"], "CSRF_INVALID")
        self.assertEqual(self.client.get("/student/dashboard").status_code, 200)

        logout = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(logout.status_code, 200)
        revoked_bearer = self.client.get(
            "/api/tasks",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        self.assertEqual(revoked_bearer.status_code, 401)
        self.assertEqual(revoked_bearer.json["error_code"], "UNAUTHENTICATED")

        relogin = self.login(
            "student.integration@example.edu",
            "StudentInitial!Password123",
        )
        self.assertEqual(relogin.status_code, 200)
        relogin_tasks = self.client.get(
            "/api/tasks",
            headers={"Authorization": f"Bearer {relogin.json['data']['access_token']}"},
        )
        self.assertEqual(relogin_tasks.status_code, 200)

        with self.client.session_transaction() as browser_session:
            browser_session[AUTH_USER_ID_KEY] = "not-an-integer"
            browser_session[AUTH_CREDENTIAL_FINGERPRINT_KEY] = "tampered"
            browser_session[AUTH_LOGIN_AT_KEY] = datetime.now(
                timezone.utc
            ).replace(tzinfo=None).isoformat()
        self.assertEqual(self.client.get("/student/dashboard").status_code, 302)

    def test_session_expiration(self):
        login = self.login(
            "student.integration@example.edu",
            "StudentInitial!Password123",
        )
        self.assertEqual(login.status_code, 200)
        with self.client.session_transaction() as browser_session:
            browser_session["auth_login_at"] = (
                datetime.now(timezone.utc).replace(tzinfo=None)
                - timedelta(minutes=31)
            ).isoformat()
        self.assertEqual(
            self.client.get("/student/dashboard").status_code,
            302,
        )

    def test_cross_role_api_permissions(self):
        student_login = self.login(
            "student.integration@example.edu",
            "StudentInitial!Password123",
        )
        student_headers = {
            "Authorization": f"Bearer {student_login.json['data']['access_token']}"
        }
        self.assertEqual(
            self.client.get("/api/admin/users", headers=student_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/mentors/me/students", headers=student_headers).status_code,
            403,
        )

        mentor_login = self.login(
            "mentor.integration@example.edu",
            "MentorInitial!Password123",
        )
        mentor_headers = {
            "Authorization": f"Bearer {mentor_login.json['data']['access_token']}"
        }
        self.assertEqual(
            self.client.get("/api/mentors/me/students", headers=mentor_headers).status_code,
            200,
        )

        for role in ("staff", "hod"):
            role_login = self.login(
                f"{role}.integration@example.edu",
                f"{role.title()}Initial!Password123",
            )
            role_headers = {
                "Authorization": f"Bearer {role_login.json['data']['access_token']}"
            }
            self.assertEqual(role_login.status_code, 200)
            self.assertEqual(
                self.client.get("/api/admin/users", headers=role_headers).status_code,
                403,
            )
            self.assertEqual(
                self.client.get("/api/mentors/me/students", headers=role_headers).status_code,
                403,
            )

    def test_all_role_navigation_pages_still_render(self):
        unauthenticated = self.client.get("/admin/dashboard")
        self.assertEqual(unauthenticated.status_code, 302)
        self.assertIn("/login", unauthenticated.location)

        passwords = {
            "student": "StudentInitial!Password123",
            "mentor": "MentorInitial!Password123",
            "staff": "StaffInitial!Password123",
            "hod": "HodInitial!Password123",
            "admin": "AdminInitial!Password123",
        }
        for role, pages in ROLE_PAGES.items():
            login = self.login(
                f"{role}.integration@example.edu",
                passwords[role],
            )
            self.assertEqual(login.status_code, 200)
            for page in pages:
                with self.subTest(role=role, page=page):
                    response = self.client.get(f"/{role}/{page}")
                    self.assertEqual(response.status_code, 200)

            student_access = self.client.get("/student/dashboard")
            if role == "student":
                self.assertEqual(student_access.status_code, 200)
            else:
                self.assertEqual(student_access.status_code, 403)

            self.client.post(
                "/api/auth/logout",
                headers={"X-CSRF-Token": login.json["data"]["csrf_token"]},
            )

    def test_mock_api_contracts_remain_unchanged(self):
        response = self.client.get("/api/tasks")
        self.assertEqual(response.status_code, 401)

        login = self.login(
            "hod.integration@example.edu",
            "HodInitial!Password123",
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json["data"]["role"], "hod")

        token = login.json["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(
            self.client.get("/api/mentors/me/students", headers=headers).status_code,
            403,
        )

        notifications = self.client.get("/api/notifications", headers=headers)
        self.assertEqual(notifications.status_code, 200)
        self.assertIn("items", notifications.json["data"])

        tasks = self.client.get("/api/tasks", headers=headers)
        self.assertEqual(tasks.status_code, 200)
        self.assertIn("items", tasks.json["data"])


if __name__ == "__main__":
    unittest.main()
