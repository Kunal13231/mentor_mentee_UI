import hashlib
import hmac
import json
import os
import re
import smtplib
import time
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
import secrets
from types import SimpleNamespace

import click
import csv
from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import URL, case, func, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db, migrate

load_dotenv()

ROLES = ("student", "mentor", "staff", "hod", "admin")
LOW_ATTENDANCE_THRESHOLD = 75

BUILT_PAGES = {
    ("student", "dashboard"): "student/dashboard.html",
    ("student", "attendance"): "student/attendance.html",
    ("student", "instructions"): "student/instructions.html",
    ("student", "tasks"): "student/tasks.html",
    ("student", "notifications"): "student/notifications.html",
    ("student", "profile"): "student/profile.html",
    ("mentor", "students"): "mentor/students.html",
    ("mentor", "dashboard"): "mentor/dashboard.html",
    ("staff", "dashboard"): "staff/dashboard.html",
    ("hod", "dashboard"): "hod/dashboard.html",
    ("admin", "dashboard"): "admin/dashboard.html",
    ("admin", "guardian-notifications"): "admin/guardian-notifications.html",
}
for role in ROLES:
    BUILT_PAGES[(role, "security")] = "account-security.html"

ROLE_PAGES = {
    "student": {"dashboard", "attendance", "instructions", "tasks", "notifications", "profile", "security"},
    "mentor": {"dashboard", "students", "attendance", "instructions", "broadcast", "tasks", "notifications", "reports", "security"},
    "staff": {"dashboard", "attendance", "tasks", "notifications", "security"},
    "hod": {"dashboard", "students", "staff", "attendance", "tasks", "analytics", "reports", "security"},
    "admin": {"dashboard", "users", "students", "mentors", "staff", "devices", "settings", "audit", "guardian-notifications", "security"},
}

app = Flask(__name__, template_folder="frontend/templates", static_folder="frontend/static")
database_url = os.getenv("DATABASE_URL")
if not database_url:
    required_database_settings = (
        "MYSQL_HOST",
        "MYSQL_PORT",
        "MYSQL_DATABASE",
        "MYSQL_USER",
        "MYSQL_PASSWORD",
    )
    missing_database_settings = [
        setting for setting in required_database_settings if not os.getenv(setting)
    ]
    if missing_database_settings:
        missing = ", ".join(missing_database_settings)
        raise RuntimeError(
            "Database configuration is incomplete. Set these values in the local "
            f".env file or provide DATABASE_URL: {missing}"
        )

    database_url = URL.create(
        "mysql+mysqlconnector",
        username=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ["MYSQL_PORT"]),
        database=os.environ["MYSQL_DATABASE"],
        query={"charset": "utf8mb4"},
    ).render_as_string(hide_password=False)

app.config.update(
    SECRET_KEY=os.getenv("SESSION_SECRET"),
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "true").lower() in {"1", "true", "yes"},
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
)
db.init_app(app)
migrate.init_app(app, db)

# Register model metadata for Flask-Migrate without changing the existing mock APIs.
import models  # noqa: F401, E402
from guardian_notifications import (
    cancel_attendance_session,
    finalize_attendance_session,
    normalize_guardian_phone,
    process_pending_notifications,
    retry_notification,
    update_webhook_statuses,
    verify_webhook_signature,
)
from whatsapp_service import WhatsAppConfigurationError, load_whatsapp_config


SESSION_MAX_AGE = timedelta(minutes=30)
CSRF_TOKEN_KEY = "_csrf_token"
AUTH_USER_ID_KEY = "auth_user_id"
AUTH_LOGIN_AT_KEY = "auth_login_at"
AUTH_CREDENTIAL_FINGERPRINT_KEY = "auth_credential_fingerprint"
AUTH_ACCESS_TOKEN_NONCE_KEY = "auth_access_token_nonce"
REVOKED_ACCESS_TOKEN_NONCES = set()
EMAIL_OTP_LIFETIME = timedelta(minutes=10)
EMAIL_OTP_RESEND_COOLDOWN = timedelta(seconds=60)
EMAIL_OTP_MAX_ATTEMPTS = 5


def _ensure_csrf_token():
    token = session.get(CSRF_TOKEN_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_TOKEN_KEY] = token
    return token


def _valid_csrf_request():
    submitted = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
    expected = session.get(CSRF_TOKEN_KEY)
    return bool(submitted and expected and hmac.compare_digest(submitted, expected))


def csrf_protected(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not _valid_csrf_request():
            if request.accept_mimetypes.best == "application/json":
                return _fail("Invalid or missing CSRF token.", "CSRF_INVALID", 403)
            return "Invalid or missing CSRF token.", 403
        return view(*args, **kwargs)
    return wrapped


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not getattr(g, "authenticated_user", None):
            return _fail("Authentication required.", "UNAUTHENTICATED", 401)
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = getattr(g, "authenticated_user", None)
            if user is None:
                return _fail("Authentication required.", "UNAUTHENTICATED", 401)
            if user.role.name not in allowed_roles:
                return _fail("You are not authorized for this resource.", "FORBIDDEN", 403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def _credential_fingerprint(user):
    return hashlib.sha256(user.password_hash.encode("utf-8")).hexdigest()


def _session_user():
    user_id = session.get(AUTH_USER_ID_KEY)
    fingerprint = session.get(AUTH_CREDENTIAL_FINGERPRINT_KEY)
    login_at = session.get(AUTH_LOGIN_AT_KEY)
    if not user_id or not fingerprint or not login_at:
        return None
    try:
        elapsed = datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(login_at)
        user_id = int(user_id)
    except (TypeError, ValueError):
        session.clear()
        return None
    if elapsed < timedelta(0) or elapsed > SESSION_MAX_AGE:
        session.clear()
        return None
    user = db.session.get(models.User, int(user_id))
    if user is None or not user.is_active:
        session.clear()
        return None
    if not hmac.compare_digest(fingerprint, _credential_fingerprint(user)):
        session.clear()
        return None
    return user


# ---------------------------------------------------------------- pages
@app.get("/")
def index():
    return redirect("/login")


@app.get("/login")
def login_page():
    user = _session_user()
    if user is not None:
        return redirect(f"/{user.role.name}/dashboard")
    csrf_token = _ensure_csrf_token()
    return render_template("login.html", csrf_token=csrf_token)


@app.get("/register")
def register_page():
    return render_template("register.html", csrf_token=_ensure_csrf_token())


@app.get("/verify-email")
def verify_email_page():
    return render_template("verify-email.html", csrf_token=_ensure_csrf_token())


@app.get("/forgot-password")
def account_help_page():
    return render_template("account-help.html")


@app.get("/<role>/<path:page>")
@login_required
@roles_required("student", "mentor", "staff", "hod", "admin")
def role_page(role, page):
    user = g.authenticated_user
    if user.role.name != role:
        return render_template("placeholder.html", role=user.role.name, title="Forbidden"), 403
    if role not in ROLES:
        return render_template("placeholder.html", role="student", title="Page not found"), 404
    if page not in ROLE_PAGES[role]:
        title = page.split("/")[0].replace("-", " ").title()
        return render_template("placeholder.html", role=role, title=title), 404
    template = BUILT_PAGES.get((role, page), "workspace.html")
    title = page.replace("-", " ").title()
    return render_template(template, role=role, title=title, page=page)


@app.get("/mentor/student/<int:student_id>")
@login_required
@roles_required("mentor")
def mentor_student_detail(student_id):
    student = next((row for row in STUDENTS if row[0] == student_id), None)
    if student is None:
        return render_template("placeholder.html", role="mentor", title="Student not found"), 404
    _, roll_no, full_name, division, attendance = student
    return render_template(
        "mentor/student.html",
        role="mentor",
        title=full_name,
        student={"roll_no": roll_no, "full_name": full_name, "division": division, "attendance": attendance},
    )


# ---------------------------------------------------------- API (stubs)
STUDENTS = [
    (1, "CS21001", "Aarav Deshmukh", "A", 88), (2, "CS21002", "Sneha Kulkarni", "A", 73),
    (3, "CS21003", "Rahul Patil", "A", 71), (4, "CS21004", "Priya Joshi", "A", 94),
    (5, "CS21005", "Amit Shinde", "B", 68), (6, "CS21006", "Neha Pawar", "B", 91),
    (7, "CS21007", "Rohan Jadhav", "B", 82), (8, "CS21008", "Kavya Nair", "B", 96),
    (9, "CS21009", "Siddharth More", "A", 79), (10, "CS21010", "Ishita Gaikwad", "B", 85),
]


def _ok(data=None, message="OK"):
    return jsonify({"success": True, "message": message, "data": {} if data is None else data})


def _fail(message, code, status):
    return jsonify({"success": False, "message": message, "error_code": code}), status


ACCESS_TOKEN_MAX_AGE = 60 * 60
SIGNED_API_PATHS = {
    "/api/admin/users",
    "/api/admin/account-options",
    "/api/auth/change-password",
}


def _access_token_serializer():
    secret = app.config.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("Set SESSION_SECRET in the local .env before using database accounts.")
    return URLSafeTimedSerializer(secret, salt="mentor-mentee-access-v1")


def _enrollment_otp_hash(enrollment_number, code):
    secret = app.config.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("Set SESSION_SECRET in the local .env before registering.")
    message = f"student-enrollment-otp:{enrollment_number}:{code}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _registration_setup_serializer():
    secret = app.config.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("Set SESSION_SECRET in the local .env before registering.")
    return URLSafeTimedSerializer(secret, salt="student-enrollment-password-v1")


def _send_verification_email(user, code):
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM") or smtp_user
    try:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError:
        raise RuntimeError("SMTP_PORT must be a valid port number.") from None
    if not 1 <= smtp_port <= 65535:
        raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
    if not smtp_host or not smtp_user or not smtp_password or not sender:
        raise RuntimeError(
            "Email registration is not configured. Set SMTP_HOST, SMTP_USER, "
            "and SMTP_PASSWORD in the local .env; SMTP_FROM is optional."
        )

    message = EmailMessage()
    message["Subject"] = "Your Mentor Mentee verification code"
    message["From"] = sender
    message["To"] = user.email
    message.set_content(
        f"Hello {user.full_name},\n\n"
        "Your student account verification code is:\n\n"
        f"{code}\n\n"
        "Enter this code on the verification page within 10 minutes.\n\n"
        "If you did not request this account, you can ignore this email."
    )

    stage = "connection"
    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                stage = "authentication"
                server.login(smtp_user, smtp_password)
                stage = "message submission"
                server.send_message(message)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                stage = "TLS negotiation"
                server.starttls()
                stage = "authentication"
                server.login(smtp_user, smtp_password)
                stage = "message submission"
                server.send_message(message)
    except (smtplib.SMTPException, OSError) as error:
        raise RuntimeError(
            f"SMTP {stage} failed ({type(error).__name__}): {error}"
        ) from error


def _password_is_valid(password):
    return isinstance(password, str) and 12 <= len(password) <= 128


def _make_access_token(user):
    credential_fingerprint = hashlib.sha256(user.password_hash.encode("utf-8")).hexdigest()
    return _access_token_serializer().dumps({
        "user_id": user.id,
        "credential_fingerprint": credential_fingerprint,
        "nonce": session.get(AUTH_ACCESS_TOKEN_NONCE_KEY),
    })


def _authenticated_user(token):
    try:
        claims = _access_token_serializer().loads(token, max_age=ACCESS_TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(claims, dict):
        return None
    credential_fingerprint = claims.get("credential_fingerprint")
    nonce = claims.get("nonce")
    if not isinstance(credential_fingerprint, str) or not isinstance(nonce, str):
        return None
    if nonce in REVOKED_ACCESS_TOKEN_NONCES:
        return None
    try:
        user_id = int(claims.get("user_id"))
    except (TypeError, ValueError):
        return None
    user = db.session.get(models.User, user_id)
    if user is None or not user.is_active:
        return None
    current_fingerprint = hashlib.sha256(user.password_hash.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(claims["credential_fingerprint"], current_fingerprint):
        return None
    return user


def _required_text(payload, key, label, maximum):
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f"{label} is required and must be at most {maximum} characters.")
    return value.strip()


def _optional_text(payload, key, label, maximum):
    value = payload.get(key)
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value.strip()) > maximum:
        raise ValueError(f"{label} must be at most {maximum} characters.")
    return value.strip() or None


def _guardian_details(payload):
    guardian_name = _optional_text(payload, "guardian_name", "Guardian name", 160)
    country_code = _optional_text(payload, "guardian_country_code", "Country code", 4)
    supplied_number = _optional_text(
        payload, "guardian_whatsapp_number", "Guardian WhatsApp number", 32
    )
    consent = payload.get("guardian_whatsapp_consent", False)
    enabled = payload.get("guardian_notifications_enabled", False)
    if not isinstance(consent, bool) or not isinstance(enabled, bool):
        raise ValueError("Guardian consent and notification settings must be true or false.")
    if supplied_number:
        if not country_code:
            raise ValueError("Select a country code for the guardian WhatsApp number.")
        number, country_code = normalize_guardian_phone(country_code, supplied_number)
    else:
        number = None
        country_code = None
    if enabled and (not number or not consent):
        raise ValueError(
            "Guardian notifications require a valid number and recorded WhatsApp consent."
        )
    return {
        "guardian_name": guardian_name,
        "guardian_country_code": country_code,
        "guardian_whatsapp_number": number,
        "guardian_whatsapp_consent": consent,
        "guardian_notifications_enabled": enabled,
    }


def _required_id(payload, key, label):
    value = payload.get(key)
    if isinstance(value, bool):
        raise ValueError(f"Select a valid {label.lower()}.")
    if isinstance(value, float):
        raise ValueError(f"Select a valid {label.lower()}.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Select a valid {label.lower()}.") from None
    if isinstance(value, str) and str(parsed) != value.strip():
        raise ValueError(f"Select a valid {label.lower()}.")
    if parsed <= 0:
        raise ValueError(f"Select a valid {label.lower()}.")
    return parsed


@app.before_request
def authenticate_request():
    g.authenticated_user = _session_user()
    if g.authenticated_user is None:
        authorization = request.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme == "Bearer" and token:
            g.authenticated_user = _authenticated_user(token)

    if request.path in {
        "/api/auth/login",
        "/api/auth/csrf",
        "/api/auth/register",
        "/api/auth/resend-verification",
        "/api/auth/verify-email",
        "/api/auth/complete-registration",
    }:
        return None
    if request.path.startswith("/api/auth/enrollments/"):
        return None
    if request.path in {"/register", "/verify-email"}:
        return None
    if request.path == "/webhooks/whatsapp":
        return None
    if request.path.startswith("/api/"):
        if g.authenticated_user is None:
            return _fail("Authentication required.", "UNAUTHENTICATED", 401)

        if request.path.startswith("/api/admin/") and g.authenticated_user.role.name != "admin":
            return _fail("Administrator access is required.", "FORBIDDEN", 403)

        route_roles = {
            "/api/attendance/student/me/summary": {"student"},
            "/api/attendance/student/me/history": {"student"},
            "/api/mentors/me/students": {"mentor"},
        }
        allowed_roles = route_roles.get(request.path)
        if allowed_roles is not None and g.authenticated_user.role.name not in allowed_roles:
            return _fail("You are not authorized for this resource.", "FORBIDDEN", 403)
        return None

    if request.path.startswith("/static/") or request.path in {"/login", "/forgot-password", "/"}:
        return None
    if request.path.startswith("/"):
        if g.authenticated_user is None:
            if request.endpoint not in {None}:
                return redirect("/login")
        return None


@app.post("/api/auth/login")
@csrf_protected
def api_login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("Invalid email or password", "INVALID_CREDENTIALS", 401)
    identifier = str(payload.get("identifier", payload.get("email", ""))).strip()
    password = payload.get("password")
    if not identifier or not isinstance(password, str):
        return _fail("Invalid email or password", "INVALID_CREDENTIALS", 401)

    if "@" in identifier:
        user = db.session.execute(
            db.select(models.User).where(
                func.lower(models.User.email) == identifier.lower()
            )
        ).scalar_one_or_none()
    else:
        user = db.session.execute(
            db.select(models.User)
            .join(models.Student, models.Student.user_id == models.User.id)
            .where(models.Student.enrollment_number == identifier)
        ).scalar_one_or_none()
    if user is not None:
        if not user.is_active or not check_password_hash(user.password_hash, password):
            return _fail("Invalid email or password", "INVALID_CREDENTIALS", 401)
        if not app.config.get("SECRET_KEY"):
            return _fail("Database account sign-in is not configured.", "AUTH_CONFIGURATION_ERROR", 503)
        user.last_login_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.session.commit()
        role = user.role.name
        session.clear()
        session.permanent = True
        session[AUTH_USER_ID_KEY] = user.id
        session[AUTH_CREDENTIAL_FINGERPRINT_KEY] = _credential_fingerprint(user)
        session[AUTH_LOGIN_AT_KEY] = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
        session[AUTH_ACCESS_TOKEN_NONCE_KEY] = secrets.token_urlsafe(32)
        csrf_token = _ensure_csrf_token()
        return _ok(
            {
                "access_token": _make_access_token(user),
                "role": role,
                "redirect": f"/{role}/dashboard",
                "csrf_token": csrf_token,
            },
            "Login successful",
        )
    return _fail("Invalid email or password", "INVALID_CREDENTIALS", 401)


@app.get("/api/auth/csrf")
def api_auth_csrf():
    return _ok({"csrf_token": _ensure_csrf_token()}, "CSRF token ready")


@app.post("/api/auth/register")
@csrf_protected
def api_auth_register():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("A valid registration form is required.", "VALIDATION_ERROR", 400)
    try:
        enrollment_number = _required_text(
            payload, "enrollment_number", "Enrollment number", 32
        ).upper()
        email = _required_text(payload, "email", "Email", 254).lower()
        if re.fullmatch(r"[A-Z0-9/-]{4,32}", enrollment_number) is None:
            raise ValueError("Enter a valid enrollment number.")
        if (
            email.count("@") != 1
            or "." not in email.rsplit("@", 1)[1]
            or any(char.isspace() for char in email)
        ):
            raise ValueError("Enter a valid email address.")
    except ValueError as error:
        return _fail(str(error), "VALIDATION_ERROR", 400)

    if not app.config.get("SECRET_KEY"):
        return _fail(
            "Email registration is not configured. Set SESSION_SECRET first.",
            "AUTH_CONFIGURATION_ERROR",
            503,
        )
    enrollment = db.session.execute(
        db.select(models.StudentEnrollmentRegistry)
        .where(
            models.StudentEnrollmentRegistry.enrollment_number == enrollment_number,
            models.StudentEnrollmentRegistry.is_active.is_(True),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if enrollment is None:
        return _fail("Enrollment number was not found in the student roster.", "ENROLLMENT_NOT_FOUND", 404)
    if enrollment.student_id is not None:
        return _fail("This enrollment number is already registered.", "ENROLLMENT_ALREADY_USED", 409)
    if db.session.execute(
        db.select(models.User.id).where(func.lower(models.User.email) == email)
    ).scalar_one_or_none() is not None:
        return _fail("An account already uses this email address.", "DUPLICATE_EMAIL", 409)

    pending = db.session.get(models.PendingStudentRegistration, enrollment_number)
    email_pending = db.session.execute(
        db.select(models.PendingStudentRegistration).where(
            func.lower(models.PendingStudentRegistration.email) == email
        )
    ).scalar_one_or_none()
    if email_pending is not None and email_pending.enrollment_number != enrollment_number:
        return _fail("This email is already being used for another registration.", "DUPLICATE_EMAIL", 409)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if pending is not None and now - pending.sent_at < EMAIL_OTP_RESEND_COOLDOWN:
        return _fail("Wait a minute before requesting another code.", "OTP_RESEND_COOLDOWN", 429)

    code = f"{secrets.randbelow(1_000_000):06d}"
    if pending is None:
        pending = models.PendingStudentRegistration(
            enrollment_number=enrollment_number,
            email=email,
            code_hash=_enrollment_otp_hash(enrollment_number, code),
            expires_at=now + EMAIL_OTP_LIFETIME,
            attempt_count=0,
            sent_at=now,
        )
        db.session.add(pending)
    else:
        pending.email = email
        pending.code_hash = _enrollment_otp_hash(enrollment_number, code)
        pending.expires_at = now + EMAIL_OTP_LIFETIME
        pending.attempt_count = 0
        pending.sent_at = now
        pending.verified_at = None
    try:
        _send_verification_email(
            SimpleNamespace(email=email, full_name=enrollment.full_name), code
        )
        db.session.commit()
    except (smtplib.SMTPException, OSError, RuntimeError) as error:
        db.session.rollback()
        app.logger.error("Student verification email could not be sent: %s", error)
        return _fail(
            "Could not send the verification email. Check the SMTP configuration and try again.",
            "EMAIL_DELIVERY_FAILED",
            503,
        )
    except IntegrityError:
        db.session.rollback()
        return _fail("This email or enrollment number is already being registered.", "DUPLICATE_REGISTRATION", 409)

    response = _ok(
        {
            "email": email,
            "enrollment_number": enrollment_number,
            "full_name": enrollment.full_name,
        },
        "Verification code sent. Verify your email before setting a password.",
    )
    response.status_code = 201
    return response


@app.get("/api/auth/enrollments/<string:enrollment_number>")
def api_auth_enrollment_lookup(enrollment_number):
    normalized = enrollment_number.strip().upper()
    enrollment = db.session.get(models.StudentEnrollmentRegistry, normalized)
    if enrollment is None or not enrollment.is_active or enrollment.student_id is not None:
        return _fail("Enrollment number was not found in the available student roster.", "ENROLLMENT_NOT_FOUND", 404)
    return _ok(
        {"enrollment_number": enrollment.enrollment_number, "full_name": enrollment.full_name}
    )


@app.post("/api/auth/verify-email")
@csrf_protected
def api_auth_verify_email():
    payload = request.get_json(silent=True)
    email = payload.get("email") if isinstance(payload, dict) else None
    code = payload.get("code") if isinstance(payload, dict) else None
    if (
        not isinstance(email, str)
        or not email.strip()
        or len(email.strip()) > 254
        or not isinstance(code, str)
        or re.fullmatch(r"[0-9]{6}", code) is None
    ):
        return _fail("Enter your email and the six-digit verification code.", "VALIDATION_ERROR", 400)
    if not app.config.get("SECRET_KEY"):
        return _fail(
            "Email verification is not configured. Set SESSION_SECRET first.",
            "AUTH_CONFIGURATION_ERROR",
            503,
        )
    email = email.strip().lower()
    pending = db.session.execute(
        db.select(models.PendingStudentRegistration)
        .where(func.lower(models.PendingStudentRegistration.email) == email)
        .with_for_update()
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if pending is None or pending.expires_at <= now:
        return _fail("The code is invalid or expired. Start registration again.", "INVALID_OTP", 400)
    if pending.verified_at is not None:
        return _fail(
            "Email is already verified. Finish password setup or request a new code.",
            "OTP_ALREADY_VERIFIED",
            409,
        )
    if pending.attempt_count >= EMAIL_OTP_MAX_ATTEMPTS:
        return _fail("Too many incorrect codes. Request a new code.", "OTP_ATTEMPTS_EXCEEDED", 429)

    expected_hash = _enrollment_otp_hash(pending.enrollment_number, code)
    if not hmac.compare_digest(pending.code_hash, expected_hash):
        pending.attempt_count += 1
        db.session.commit()
        if pending.attempt_count >= EMAIL_OTP_MAX_ATTEMPTS:
            return _fail("Too many incorrect codes. Request a new code.", "OTP_ATTEMPTS_EXCEEDED", 429)
        return _fail("The verification code is incorrect.", "INVALID_OTP", 400)

    pending.verified_at = now
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _fail("This email is already registered.", "DUPLICATE_EMAIL", 409)
    setup_token = _registration_setup_serializer().dumps(
        {"enrollment_number": pending.enrollment_number, "email": pending.email}
    )
    return _ok(
        {"email": pending.email, "setup_token": setup_token},
        "Email verified. Set your password to finish registration.",
    )


@app.post("/api/auth/complete-registration")
@csrf_protected
def api_auth_complete_registration():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("A valid password form is required.", "VALIDATION_ERROR", 400)
    setup_token = payload.get("setup_token")
    password = payload.get("password")
    if not isinstance(setup_token, str) or len(setup_token) > 2048:
        return _fail("Verify your email before setting a password.", "INVALID_SETUP_TOKEN", 400)
    if not _password_is_valid(password):
        return _fail("Password must be between 12 and 128 characters.", "VALIDATION_ERROR", 400)
    try:
        claims = _registration_setup_serializer().loads(setup_token, max_age=600)
    except (BadSignature, SignatureExpired):
        return _fail("The password setup link is invalid or expired. Verify your email again.", "INVALID_SETUP_TOKEN", 400)
    enrollment_number = claims.get("enrollment_number")
    email = claims.get("email")
    if not isinstance(enrollment_number, str) or not isinstance(email, str):
        return _fail("The password setup link is invalid.", "INVALID_SETUP_TOKEN", 400)

    pending = db.session.execute(
        db.select(models.PendingStudentRegistration)
        .where(
            models.PendingStudentRegistration.enrollment_number == enrollment_number,
            func.lower(models.PendingStudentRegistration.email) == email.lower(),
        )
        .with_for_update()
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if (
        pending is None
        or pending.verified_at is None
        or now - pending.verified_at > timedelta(minutes=10)
    ):
        return _fail("The password setup link is invalid or expired. Verify your email again.", "INVALID_SETUP_TOKEN", 400)

    enrollment = db.session.execute(
        db.select(models.StudentEnrollmentRegistry)
        .where(
            models.StudentEnrollmentRegistry.enrollment_number == enrollment_number,
            models.StudentEnrollmentRegistry.is_active.is_(True),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if enrollment is None or enrollment.student_id is not None:
        return _fail("This enrollment number is no longer available.", "ENROLLMENT_ALREADY_USED", 409)
    email_exists = db.session.execute(
        db.select(models.User.id).where(func.lower(models.User.email) == email.lower())
    ).scalar_one_or_none()
    if email_exists is not None:
        return _fail("An account already uses this email address.", "DUPLICATE_EMAIL", 409)
    role = db.session.execute(
        db.select(models.Role).where(models.Role.name == "student")
    ).scalar_one_or_none()
    if role is None:
        return _fail("Student role is not configured.", "ROLE_CATALOG_MISSING", 409)

    user = models.User(
        role=role,
        department_id=enrollment.department_id,
        email=email.lower(),
        full_name=enrollment.full_name,
        password_hash=generate_password_hash(password),
        is_active=True,
    )
    student = models.Student(
        user=user,
        department_id=enrollment.department_id,
        semester_id=None,
        roll_number=enrollment_number,
        enrollment_number=enrollment_number,
        division="",
        enrolled_on=date.today(),
    )
    db.session.add(student)
    try:
        db.session.flush()
        enrollment.student_id = student.id
        db.session.delete(pending)
        db.session.add(models.AuditLog(
            action="student.registration_completed",
            entity_type="student",
            entity_id=str(student.id),
            details={"enrollment_number": enrollment_number},
        ))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _fail(
            "This email or enrollment number was registered by another request.",
            "DUPLICATE_REGISTRATION",
            409,
        )
    return _ok(
        {"enrollment_number": enrollment_number, "email": user.email},
        "Registration complete. Sign in with your enrollment number and password.",
    )


@app.post("/api/auth/resend-verification")
@csrf_protected
def api_auth_resend_verification():
    payload = request.get_json(silent=True)
    email = payload.get("email") if isinstance(payload, dict) else None
    if not isinstance(email, str) or not email.strip() or len(email.strip()) > 254:
        return _fail("Enter a valid email address.", "VALIDATION_ERROR", 400)
    if not app.config.get("SECRET_KEY"):
        return _fail(
            "Email verification is not configured. Set SESSION_SECRET first.",
            "AUTH_CONFIGURATION_ERROR",
            503,
        )
    email = email.strip().lower()
    try:
        pending = db.session.execute(
            db.select(models.PendingStudentRegistration)
            .where(func.lower(models.PendingStudentRegistration.email) == email)
            .with_for_update()
        ).scalar_one_or_none()
        if pending is not None:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if now - pending.sent_at < EMAIL_OTP_RESEND_COOLDOWN:
                return _fail(
                    "Wait a minute before requesting another code.",
                    "OTP_RESEND_COOLDOWN",
                    429,
                )
            code = f"{secrets.randbelow(1_000_000):06d}"
            pending.code_hash = _enrollment_otp_hash(pending.enrollment_number, code)
            pending.expires_at = now + EMAIL_OTP_LIFETIME
            pending.attempt_count = 0
            pending.sent_at = now
            pending.verified_at = None
            enrollment = db.session.get(
                models.StudentEnrollmentRegistry, pending.enrollment_number
            )
            _send_verification_email(
                SimpleNamespace(email=email, full_name=enrollment.full_name), code
            )
            db.session.commit()
    except (smtplib.SMTPException, OSError, RuntimeError) as error:
        db.session.rollback()
        app.logger.error("Student verification email could not be resent: %s", error)
        return _fail(
            "Could not send the verification email. Check the SMTP configuration and try again.",
            "EMAIL_DELIVERY_FAILED",
            503,
        )
    return _ok(
        {},
        "If an unverified student account uses that email, a verification code has been sent.",
    )


@app.post("/api/auth/logout")
@csrf_protected
@login_required
def api_logout():
    nonce = session.get(AUTH_ACCESS_TOKEN_NONCE_KEY)
    if isinstance(nonce, str):
        REVOKED_ACCESS_TOKEN_NONCES.add(nonce)
    session.clear()
    return _ok({}, "Signed out successfully")


@app.get("/api/admin/account-options")
@login_required
@roles_required("admin")
def api_admin_account_options():
    departments = db.session.execute(
        db.select(models.Department).where(models.Department.is_active.is_(True)).order_by(models.Department.name)
    ).scalars()
    semesters = db.session.execute(
        db.select(models.Semester)
        .where(models.Semester.is_active.is_(True))
        .order_by(models.Semester.academic_year.desc(), models.Semester.term.desc())
    ).scalars()
    return _ok({
        "roles": list(ROLES),
        "departments": [{"id": item.id, "code": item.code, "name": item.name} for item in departments],
        "semesters": [
            {
                "id": item.id,
                "department_id": item.department_id,
                "academic_year": item.academic_year,
                "term": item.term,
                "is_active": item.is_active,
            }
            for item in semesters
        ],
    })


@app.route("/api/admin/users", methods=["GET", "POST"])
@login_required
@roles_required("admin")
def api_admin_users():
    if request.method == "GET":
        users = db.session.execute(
            db.select(models.User)
            .join(models.Role)
            .outerjoin(models.Department)
            .order_by(models.User.full_name, models.User.id)
        ).scalars()
        items = [
            {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role.name,
                "department": user.department.name if user.department else "—",
                "status": "Active" if user.is_active else "Inactive",
            }
            for user in users
        ]
        return _ok({"items": items, "total": len(items)})

    if not _valid_csrf_request():
        return _fail("Invalid or missing CSRF token.", "CSRF_INVALID", 403)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("A valid account form is required.", "VALIDATION_ERROR", 400)

    try:
        full_name = _required_text(payload, "full_name", "Full name", 160)
        email = _required_text(payload, "email", "Email", 254).lower()
        role_name = _required_text(payload, "role", "Role", 32).lower()
        password = payload.get("password")
        if not _password_is_valid(password):
            raise ValueError("Password must be between 12 and 128 characters.")
        if email.count("@") != 1 or "." not in email.rsplit("@", 1)[1] or any(char.isspace() for char in email):
            raise ValueError("Enter a valid email address.")
        if role_name not in ROLES:
            raise ValueError("Select one of the supported user roles.")
    except ValueError as error:
        return _fail(str(error), "VALIDATION_ERROR", 400)

    role = db.session.execute(
        db.select(models.Role).where(models.Role.name == role_name)
    ).scalar_one_or_none()
    if role is None:
        return _fail("Role records are missing. Initialize the role catalogue first.", "ROLE_CATALOG_MISSING", 409)

    if db.session.execute(
        db.select(models.User.id).where(func.lower(models.User.email) == email)
    ).scalar_one_or_none() is not None:
        return _fail("An account already uses this email address.", "DUPLICATE_EMAIL", 409)

    department = None
    department_id = None
    if role_name in {"student", "mentor", "staff", "hod"} or payload.get("department_id") not in (None, ""):
        try:
            department_id = _required_id(payload, "department_id", "Department")
        except ValueError as error:
            return _fail(str(error), "VALIDATION_ERROR", 400)
        department = db.session.get(models.Department, department_id)
        if department is None or not department.is_active:
            return _fail("Select an active department.", "VALIDATION_ERROR", 400)

    semester = None
    profile = None
    enrollment_record = None
    try:
        if role_name == "student":
            enrollment_number = _optional_text(
                payload, "enrollment_number", "Enrollment number", 32
            )
            enrollment_record = None
            if enrollment_number:
                enrollment_record = db.session.execute(
                    db.select(models.StudentEnrollmentRegistry)
                    .where(
                        models.StudentEnrollmentRegistry.enrollment_number
                        == enrollment_number.upper(),
                        models.StudentEnrollmentRegistry.is_active.is_(True),
                    )
                    .with_for_update()
                ).scalar_one_or_none()
                if enrollment_record is None or enrollment_record.student_id is not None:
                    raise ValueError("Select an unused enrollment number from the roster.")
                if enrollment_record.department_id != department_id:
                    raise ValueError("The enrollment number belongs to a different department.")
                enrollment_number = enrollment_record.enrollment_number
                full_name = enrollment_record.full_name
            roll_number = (
                _optional_text(payload, "roll_number", "Roll number", 32)
                or enrollment_number
            )
            if not roll_number:
                raise ValueError("Roll number or enrollment number is required.")
            division = _optional_text(payload, "division", "Division", 16) or ""
            semester_id_value = payload.get("semester_id")
            if semester_id_value not in (None, ""):
                semester_id = _required_id(payload, "semester_id", "Semester")
                semester = db.session.get(models.Semester, semester_id)
                if semester is None or semester.department_id != department_id:
                    raise ValueError("Select a semester from the chosen department.")
                if not semester.is_active:
                    raise ValueError("Select an active semester.")
            if db.session.execute(
                db.select(models.Student.id).where(models.Student.roll_number == roll_number)
            ).scalar_one_or_none() is not None:
                return _fail("That roll number is already assigned.", "DUPLICATE_ROLL_NUMBER", 409)
            guardian = _guardian_details(payload)
            profile = lambda user: models.Student(
                user=user,
                department=department,
                semester=semester,
                roll_number=roll_number,
                enrollment_number=enrollment_number,
                division=division,
                enrolled_on=date.today(),
                **guardian,
            )
        elif role_name == "mentor":
            employee_number = _required_text(payload, "employee_number", "Employee number", 32)
            max_mentees_value = payload.get("max_mentees", 30)
            if isinstance(max_mentees_value, bool) or isinstance(max_mentees_value, float):
                raise ValueError("Maximum mentees must be between 1 and 300.")
            try:
                max_mentees = int(max_mentees_value)
            except (TypeError, ValueError):
                raise ValueError("Maximum mentees must be between 1 and 300.") from None
            if isinstance(max_mentees_value, str) and str(max_mentees) != max_mentees_value.strip():
                raise ValueError("Maximum mentees must be between 1 and 300.")
            if not 1 <= max_mentees <= 300:
                raise ValueError("Maximum mentees must be between 1 and 300.")
            if db.session.execute(
                db.select(models.Mentor.id).where(models.Mentor.employee_number == employee_number)
            ).scalar_one_or_none() is not None:
                return _fail("That employee number is already assigned.", "DUPLICATE_EMPLOYEE_NUMBER", 409)
            profile = lambda user: models.Mentor(
                user=user, employee_number=employee_number, max_mentees=max_mentees
            )
        elif role_name == "staff":
            employee_number = _required_text(payload, "employee_number", "Employee number", 32)
            job_title = _required_text(payload, "job_title", "Job title", 120)
            if db.session.execute(
                db.select(models.Staff.id).where(models.Staff.employee_number == employee_number)
            ).scalar_one_or_none() is not None:
                return _fail("That employee number is already assigned.", "DUPLICATE_EMPLOYEE_NUMBER", 409)
            profile = lambda user: models.Staff(
                user=user, employee_number=employee_number, job_title=job_title
            )
    except (ValueError, TypeError) as error:
        return _fail(str(error) or "Enter valid role details.", "VALIDATION_ERROR", 400)

    user = models.User(
        role=role,
        department=department,
        email=email,
        full_name=full_name,
        password_hash=generate_password_hash(password),
    )
    db.session.add(user)
    try:
        db.session.flush()
        if profile is not None:
            profile_record = profile(user)
            db.session.add(profile_record)
            db.session.flush()
            if enrollment_record is not None:
                enrollment_record.student_id = profile_record.id
        db.session.add(models.AuditLog(
            actor=g.authenticated_user,
            action="account.created",
            entity_type="user",
            entity_id=str(user.id),
            details={"role": role_name},
        ))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _fail(
            "The account conflicts with an existing unique value. Check the email, roll number, and employee number.",
            "DUPLICATE_ACCOUNT_DATA",
            409,
        )

    response = _ok(
        {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": role_name,
            "department": department.name if department else "—",
            "status": "Active",
        },
        "Account created successfully.",
    )
    response.status_code = 201
    return response


@app.post("/api/admin/users/<int:user_id>/password")
@csrf_protected
@login_required
@roles_required("admin")
def api_admin_change_user_password(user_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not _password_is_valid(payload.get("password")):
        return _fail(
            "Password must be between 12 and 128 characters.",
            "VALIDATION_ERROR",
            400,
        )
    user = db.session.get(models.User, user_id)
    if user is None:
        return _fail("User account was not found.", "NOT_FOUND", 404)
    user.password_hash = generate_password_hash(payload["password"])
    db.session.add(models.AuditLog(
        actor=g.authenticated_user,
        action="account.password_changed_by_admin",
        entity_type="user",
        entity_id=str(user.id),
        details={"role": user.role.name},
    ))
    db.session.commit()
    return _ok(
        {"id": user.id, "role": user.role.name},
        "Password updated. The user must sign in with the new password.",
    )


def _masked_guardian_number(number):
    if not number:
        return None
    return ("*" * max(0, len(number) - 4)) + number[-4:]


@app.get("/api/admin/guardian-contacts")
@login_required
@roles_required("admin")
def api_admin_guardian_contacts():
    query = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "20"))
    except ValueError:
        return _fail("Pagination values must be positive integers.", "VALIDATION_ERROR", 400)
    if page < 1 or not 1 <= per_page <= 100:
        return _fail("Pagination values must be positive integers (per_page maximum: 100).", "VALIDATION_ERROR", 400)

    statement = db.select(models.Student).join(models.User)
    if query:
        search = f"%{query}%"
        statement = statement.where(
            or_(
                models.User.full_name.ilike(search),
                models.Student.roll_number.ilike(search),
            )
        )
    total = db.session.scalar(
        db.select(func.count()).select_from(statement.subquery())
    )
    students = db.session.execute(
        statement.order_by(models.User.full_name, models.Student.id)
        .offset((page - 1) * per_page)
        .limit(per_page)
    ).scalars()
    return _ok({
        "items": [
            {
                "student_id": student.id,
                "student_name": student.user.full_name,
                "roll_number": student.roll_number,
                "guardian_name": student.guardian_name,
                "guardian_number": _masked_guardian_number(student.guardian_whatsapp_number),
                "consent": student.guardian_whatsapp_consent,
                "enabled": student.guardian_notifications_enabled,
            }
            for student in students
        ],
        "page": page,
        "per_page": per_page,
        "total": total or 0,
    })


@app.route("/api/admin/students/<int:student_id>/guardian", methods=["GET", "PUT"])
@login_required
@roles_required("admin")
def api_admin_student_guardian(student_id):
    student = db.session.get(models.Student, student_id)
    if student is None:
        return _fail("Student was not found.", "NOT_FOUND", 404)

    if request.method == "GET":
        return _ok({
            "student_id": student.id,
            "student_name": student.user.full_name,
            "roll_number": student.roll_number,
            "guardian_name": student.guardian_name or "",
            "guardian_country_code": student.guardian_country_code or "",
            "guardian_whatsapp_number": student.guardian_whatsapp_number or "",
            "guardian_whatsapp_consent": student.guardian_whatsapp_consent,
            "guardian_notifications_enabled": student.guardian_notifications_enabled,
        })

    if not _valid_csrf_request():
        return _fail("Invalid or missing CSRF token.", "CSRF_INVALID", 403)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("A valid guardian form is required.", "VALIDATION_ERROR", 400)
    try:
        guardian = _guardian_details(payload)
    except ValueError as error:
        return _fail(str(error), "VALIDATION_ERROR", 400)

    for field, value in guardian.items():
        setattr(student, field, value)
    db.session.add(models.AuditLog(
        actor=g.authenticated_user,
        action="student.guardian_updated",
        entity_type="student",
        entity_id=str(student.id),
        details={
            "consent": student.guardian_whatsapp_consent,
            "notifications_enabled": student.guardian_notifications_enabled,
        },
    ))
    db.session.commit()
    return _ok({
        "student_id": student.id,
        "guardian_name": student.guardian_name,
        "guardian_country_code": student.guardian_country_code,
        "guardian_whatsapp_number": student.guardian_whatsapp_number,
        "guardian_whatsapp_consent": student.guardian_whatsapp_consent,
        "guardian_notifications_enabled": student.guardian_notifications_enabled,
    }, "Guardian details updated.")


@app.get("/api/admin/guardian-notifications")
@login_required
@roles_required("admin")
def api_admin_guardian_notifications():
    query = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip().lower()
    allowed_statuses = {
        "pending", "processing", "sent", "delivered", "read", "failed", "skipped", "mocked"
    }
    if status_filter and status_filter not in allowed_statuses:
        return _fail("Select a valid notification status.", "VALIDATION_ERROR", 400)
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "20"))
    except ValueError:
        return _fail("Pagination values must be positive integers.", "VALIDATION_ERROR", 400)
    if page < 1 or not 1 <= per_page <= 100:
        return _fail("Pagination values must be positive integers (per_page maximum: 100).", "VALIDATION_ERROR", 400)

    start_date = request.args.get("date_from", "").strip()
    end_date = request.args.get("date_to", "").strip()
    try:
        parsed_start = date.fromisoformat(start_date) if start_date else None
        parsed_end = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        return _fail("Dates must use YYYY-MM-DD format.", "VALIDATION_ERROR", 400)
    if parsed_start and parsed_end and parsed_start > parsed_end:
        return _fail("The start date must not be after the end date.", "VALIDATION_ERROR", 400)

    statuses = db.session.execute(
        db.select(models.WhatsAppNotificationLog.status, func.count(models.WhatsAppNotificationLog.id))
        .group_by(models.WhatsAppNotificationLog.status)
    ).all()
    status_counts = dict(statuses)
    totals = {
        "total": sum(status_counts.values()),
        "sent": status_counts.get("sent", 0),
        "delivered": status_counts.get("delivered", 0) + status_counts.get("read", 0),
        "failed": status_counts.get("failed", 0),
        "pending": status_counts.get("pending", 0) + status_counts.get("processing", 0),
    }
    mode = os.getenv("WHATSAPP_MODE", "mock").strip().lower()
    configuration_valid = mode == "mock"
    configuration_error = None
    if mode == "cloud":
        try:
            load_whatsapp_config()
        except WhatsAppConfigurationError as error:
            configuration_error = str(error)
        else:
            configuration_valid = True

    statement = (
        db.select(models.WhatsAppNotificationLog)
        .join(models.Student, models.Student.id == models.WhatsAppNotificationLog.student_id)
        .join(models.User, models.User.id == models.Student.user_id)
        .join(
            models.AttendanceRecord,
            models.AttendanceRecord.id == models.WhatsAppNotificationLog.attendance_id,
        )
        .join(
            models.ClassSession,
            models.ClassSession.id == models.AttendanceRecord.class_session_id,
        )
    )
    if query:
        search = f"%{query}%"
        statement = statement.where(
            or_(models.User.full_name.ilike(search), models.Student.roll_number.ilike(search))
        )
    if status_filter:
        statement = statement.where(models.WhatsAppNotificationLog.status == status_filter)
    if parsed_start:
        statement = statement.where(models.ClassSession.session_date >= parsed_start)
    if parsed_end:
        statement = statement.where(models.ClassSession.session_date <= parsed_end)
    total_query = db.select(func.count()).select_from(statement.subquery())
    total = db.session.scalar(total_query) or 0
    logs = db.session.execute(
        statement.order_by(
            models.ClassSession.session_date.desc(),
            models.WhatsAppNotificationLog.id.desc(),
        )
        .offset((page - 1) * per_page)
        .limit(per_page)
    ).scalars()
    return _ok({
        "stats": totals,
        "mode": mode,
        "configuration_valid": configuration_valid,
        "configuration_error": configuration_error,
        "webhook_url": os.getenv("WHATSAPP_WEBHOOK_URL", "").strip() or None,
        "items": [
            {
                "id": log.id,
                "student_name": log.student.user.full_name,
                "roll_number": log.student.roll_number,
                "guardian_number": _masked_guardian_number(log.guardian_number),
                "attendance_date": log.attendance.class_session.session_date.isoformat(),
                "status": log.status,
                "timestamp": (
                    log.sent_at or log.delivered_at or log.created_at
                ).isoformat(),
                "error_message": log.error_message,
                "can_retry": log.status == "failed",
            }
            for log in logs
        ],
        "page": page,
        "per_page": per_page,
        "total": total,
    })


@app.post("/api/admin/guardian-notifications/<int:notification_id>/retry")
@csrf_protected
@login_required
@roles_required("admin")
def api_admin_retry_guardian_notification(notification_id):
    try:
        log = retry_notification(notification_id)
    except LookupError as error:
        return _fail(str(error), "NOT_FOUND", 404)
    except ValueError as error:
        return _fail(str(error), "INVALID_RETRY", 409)
    db.session.commit()
    return _ok({"id": log.id, "status": log.status}, "Notification queued for retry.")


def _attendance_manager_can_access(user, class_session):
    if user.role.name == "admin":
        return True
    return (
        user.role.name in {"staff", "hod"}
        and user.department_id == class_session.subject.department_id
    )


@app.post("/api/attendance/sessions/<int:session_id>/finalize")
@csrf_protected
@login_required
@roles_required("admin", "hod", "staff")
def api_finalize_attendance_session(session_id):
    class_session = db.session.get(models.ClassSession, session_id)
    if class_session is None:
        return _fail("Attendance session was not found.", "NOT_FOUND", 404)
    if not _attendance_manager_can_access(g.authenticated_user, class_session):
        return _fail("You are not authorized for this department.", "FORBIDDEN", 403)
    try:
        status, created = finalize_attendance_session(
            session_id, g.authenticated_user.id
        )
        db.session.commit()
    except LookupError as error:
        db.session.rollback()
        return _fail(str(error), "NOT_FOUND", 404)
    except ValueError as error:
        db.session.rollback()
        return _fail(str(error), "INVALID_SESSION_STATE", 409)
    return _ok(
        {"session_id": session_id, "status": status, "notifications_created": created},
        "Attendance finalized; eligible notifications are queued for background processing.",
    )


@app.post("/api/attendance/sessions/<int:session_id>/cancel")
@csrf_protected
@login_required
@roles_required("admin", "hod", "staff")
def api_cancel_attendance_session(session_id):
    class_session = db.session.get(models.ClassSession, session_id)
    if class_session is None:
        return _fail("Attendance session was not found.", "NOT_FOUND", 404)
    if not _attendance_manager_can_access(g.authenticated_user, class_session):
        return _fail("You are not authorized for this department.", "FORBIDDEN", 403)
    try:
        changed = cancel_attendance_session(session_id, g.authenticated_user.id)
        db.session.commit()
    except LookupError as error:
        db.session.rollback()
        return _fail(str(error), "NOT_FOUND", 404)
    return _ok(
        {"session_id": session_id, "status": "cancelled", "changed": changed},
        "Attendance session cancelled. Queued notifications will not be sent.",
    )


@app.route("/webhooks/whatsapp", methods=["GET", "POST"])
def whatsapp_webhook():
    try:
        config = load_whatsapp_config()
    except WhatsAppConfigurationError as error:
        app.logger.warning("WhatsApp webhook configuration is invalid: %s", error)
        return _fail("WhatsApp webhook is not configured.", "WEBHOOK_NOT_CONFIGURED", 503)
    if config.mode != "cloud" or not config.app_secret or not config.webhook_verify_token:
        return _fail("WhatsApp webhook is not configured.", "WEBHOOK_NOT_CONFIGURED", 503)

    if request.method == "GET":
        mode = request.args.get("hub.mode", "")
        supplied_token = request.args.get("hub.verify_token", "")
        challenge = request.args.get("hub.challenge", "")
        if (
            mode != "subscribe"
            or not hmac.compare_digest(supplied_token, config.webhook_verify_token)
            or not challenge
            or len(challenge) > 512
        ):
            return _fail("Webhook verification failed.", "WEBHOOK_VERIFICATION_FAILED", 403)
        return app.response_class(challenge, status=200, mimetype="text/plain")

    raw_body = request.get_data(cache=True)
    if not verify_webhook_signature(
        raw_body, request.headers.get("X-Hub-Signature-256"), config.app_secret
    ):
        return _fail("Webhook signature is invalid.", "INVALID_WEBHOOK_SIGNATURE", 401)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _fail("Webhook payload must be valid JSON.", "INVALID_WEBHOOK_PAYLOAD", 400)
    if not isinstance(payload, dict):
        return _fail("Webhook payload must be a JSON object.", "INVALID_WEBHOOK_PAYLOAD", 400)
    processed = update_webhook_statuses(payload)
    db.session.commit()
    return _ok({"processed": processed})


@app.cli.command("process-whatsapp-notifications")
@click.option("--loop", is_flag=True, help="Keep polling for pending notifications.")
@click.option("--poll-seconds", type=click.IntRange(min=1, max=300), default=5)
@click.option("--batch-size", type=click.IntRange(min=1, max=100), default=25)
def process_whatsapp_notifications_command(loop, poll_seconds, batch_size):
    """Send queued guardian alerts; mock mode never contacts Meta."""
    while True:
        processed = process_pending_notifications(batch_size=batch_size)
        click.echo(f"Processed {processed} guardian notification(s).")
        if not loop:
            break
        if processed == 0:
            time.sleep(poll_seconds)


def _create_initial_admin(email, full_name, password):
    email = email.strip().lower()
    full_name = full_name.strip()
    if (
        not full_name
        or len(full_name) > 160
        or len(email) > 254
        or email.count("@") != 1
        or "." not in email.rsplit("@", 1)[1]
        or any(character.isspace() for character in email)
    ):
        raise ValueError("Enter a valid Admin name and email address.")
    if not _password_is_valid(password):
        raise ValueError("Password must be between 12 and 128 characters.")
    if db.session.execute(db.select(models.User.id).limit(1)).first() is not None:
        raise ValueError("Initial Admin setup is allowed only before any user exists.")
    if db.session.execute(
        db.select(models.User.id).where(func.lower(models.User.email) == email)
    ).scalar_one_or_none() is not None:
        raise ValueError("An account already uses this email address.")
    descriptions = {
        "student": "Enrolled student",
        "mentor": "Assigned student mentor",
        "staff": "Academic or administrative staff",
        "hod": "Department head",
        "admin": "System administrator",
    }
    roles = {
        role.name: role
        for role in db.session.execute(db.select(models.Role)).scalars()
    }
    for name, description in descriptions.items():
        if name not in roles:
            roles[name] = models.Role(name=name, description=description)
            db.session.add(roles[name])

    department = db.session.execute(
        db.select(models.Department).where(models.Department.code == "CO")
    ).scalar_one_or_none()
    if department is None:
        department = models.Department(code="CO", name="Computer Engineering")
        db.session.add(department)
    elif department.name != "Computer Engineering":
        raise ValueError(
            "Department code CO already exists with a different name."
        )

    user = models.User(
        role=roles["admin"],
        email=email,
        full_name=full_name,
        password_hash=generate_password_hash(password),
    )
    db.session.add(user)
    db.session.commit()
    return user


@app.cli.command("create-initial-admin")
@click.option("--email", prompt=True, help="Email used for Admin sign-in.")
@click.option("--full-name", prompt=True, help="Administrator's full name.")
@click.option(
    "--password",
    prompt=True,
    hide_input=True,
    confirmation_prompt=True,
    help="Initial password (12-128 characters).",
)
def create_initial_admin_command(email, full_name, password):
    """Bootstrap app roles, the CO department, and the first Admin account."""
    try:
        user = _create_initial_admin(email, full_name, password)
    except ValueError as error:
        db.session.rollback()
        raise click.ClickException(str(error)) from error
    except IntegrityError as error:
        db.session.rollback()
        raise click.ClickException(
            "Initial Admin setup conflicted with existing database records."
        ) from error
    click.echo(f"Initial Admin account created for {user.email}.")


def _import_student_roster(roster_file):
    try:
        with open(roster_file, encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            required_columns = {"enrollment_number", "full_name", "department_code"}
            if not required_columns.issubset(reader.fieldnames or set()):
                raise click.ClickException(
                    "Roster CSV needs enrollment_number, full_name, and department_code columns."
                )
            rows = []
            seen = set()
            for line_number, row in enumerate(reader, start=2):
                enrollment_number = (row.get("enrollment_number") or "").strip().upper()
                full_name = (row.get("full_name") or "").strip()
                department_code = (row.get("department_code") or "").strip().upper()
                if (
                    re.fullmatch(r"[A-Z0-9/-]{4,32}", enrollment_number) is None
                    or not full_name
                    or len(full_name) > 160
                    or not department_code
                ):
                    raise click.ClickException(f"Invalid roster data on line {line_number}.")
                if enrollment_number in seen:
                    raise click.ClickException(
                        f"Duplicate enrollment number on line {line_number}."
                    )
                seen.add(enrollment_number)
                rows.append((enrollment_number, full_name, department_code))
    except OSError as error:
        raise click.ClickException(f"Could not read roster CSV ({type(error).__name__}).") from error

    try:
        for enrollment_number, full_name, department_code in rows:
            department = db.session.execute(
                db.select(models.Department).where(
                    func.upper(models.Department.code) == department_code,
                    models.Department.is_active.is_(True),
                )
            ).scalar_one_or_none()
            if department is None:
                raise click.ClickException(
                    f"Active department code {department_code!r} was not found."
                )
            existing = db.session.get(
                models.StudentEnrollmentRegistry, enrollment_number
            )
            if existing is not None:
                if (
                    existing.full_name != full_name
                    or existing.department_id != department.id
                ):
                    raise click.ClickException(
                        f"Roster entry {enrollment_number} conflicts with an existing record."
                    )
                continue
            db.session.add(models.StudentEnrollmentRegistry(
                enrollment_number=enrollment_number,
                full_name=full_name,
                department_id=department.id,
            ))
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise click.ClickException(
            "Roster conflicts with an existing enrollment or student."
        ) from error
    except click.ClickException:
        db.session.rollback()
        raise
    click.echo(f"Imported or verified {len(rows)} roster entries.")


@app.cli.command("import-student-roster")
@click.option(
    "--file",
    "roster_file",
    type=click.Path(exists=True, dir_okay=False, path_type=str),
    default="student_enrollment_roster.csv",
    show_default=True,
)
def import_student_roster_command(roster_file):
    """Import enrollment-number/name pairs for student self-registration."""
    _import_student_roster(roster_file)


@app.post("/api/auth/change-password")
@csrf_protected
@login_required
def api_change_password():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _fail("A valid password form is required.", "VALIDATION_ERROR", 400)
    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    user = g.authenticated_user
    if not isinstance(current_password, str) or not check_password_hash(
        user.password_hash, current_password
    ):
        return _fail("Current password is incorrect.", "INVALID_CURRENT_PASSWORD", 400)
    if not _password_is_valid(new_password):
        return _fail("Password must be between 12 and 128 characters.", "VALIDATION_ERROR", 400)
    if check_password_hash(user.password_hash, new_password):
        return _fail("Choose a password different from your current password.", "VALIDATION_ERROR", 400)
    user.password_hash = generate_password_hash(new_password)
    db.session.add(models.AuditLog(
        actor=user,
        action="account.password_changed",
        entity_type="user",
        entity_id=str(user.id),
        details={"source": "self_service"},
    ))
    db.session.commit()
    session.clear()
    return _ok({"reauthenticate": True}, "Password updated. Sign in again with your new password.")


@app.cli.command("set-user-password")
@click.option("--email", required=True, help="Email of an existing database account.")
def set_user_password(email):
    """Set an account password from a hidden terminal prompt."""
    user = db.session.execute(
        db.select(models.User).where(func.lower(models.User.email) == email.strip().lower())
    ).scalar_one_or_none()
    if user is None:
        raise click.ClickException("No database account exists with that email.")
    password = click.prompt(
        "New password (12-128 characters)",
        hide_input=True,
        confirmation_prompt=True,
    )
    if not _password_is_valid(password):
        raise click.ClickException("Password must be between 12 and 128 characters.")
    user.password_hash = generate_password_hash(password)
    db.session.add(models.AuditLog(
        action="account.password_reset",
        entity_type="user",
        entity_id=str(user.id),
        details={"source": "cli"},
    ))
    db.session.commit()
    click.echo("Account password updated. The password was not displayed or stored in plaintext.")


@app.get("/api/attendance/student/me/summary")
@login_required
@roles_required("student")
def api_attendance_summary():
    student = g.authenticated_user.student_profile
    if student is not None and student.enrollment_number:
        rows = db.session.execute(
            db.select(
                models.Subject.name,
                func.count(models.AttendanceRecord.id).label("total"),
                func.sum(
                    case((models.AttendanceRecord.status == "present", 1), else_=0)
                ).label("present"),
                func.sum(
                    case((models.AttendanceRecord.status == "absent", 1), else_=0)
                ).label("absent"),
            )
            .join(models.ClassSession, models.ClassSession.subject_id == models.Subject.id)
            .join(
                models.AttendanceRecord,
                models.AttendanceRecord.class_session_id == models.ClassSession.id,
            )
            .where(models.AttendanceRecord.student_id == student.id)
            .group_by(models.Subject.id, models.Subject.name)
            .order_by(models.Subject.name)
        ).all()
        total = sum(row.total for row in rows)
        present = sum(row.present or 0 for row in rows)
        absent = sum(row.absent or 0 for row in rows)
        return _ok({
            "overall": round((present / total) * 100) if total else 0,
            "present": present,
            "absent": absent,
            "threshold": LOW_ATTENDANCE_THRESHOLD,
            "subjects": [
                {
                    "subject": row.name,
                    "percentage": round((row.present / row.total) * 100) if row.total else 0,
                }
                for row in rows
            ],
        })
    subjects = [("DBMS", 88), ("AI", 79), ("CN", 91), ("SE", 76)]
    return _ok({
        "overall": 82, "present": 82, "absent": 18, "threshold": LOW_ATTENDANCE_THRESHOLD,
        "subjects": [{"subject": name, "percentage": pct} for name, pct in subjects],
    })


@app.get("/api/attendance/student/me/history")
@login_required
@roles_required("student")
def api_attendance_history():
    student = g.authenticated_user.student_profile
    if student is not None and student.enrollment_number:
        records = db.session.execute(
            db.select(models.AttendanceRecord, models.ClassSession, models.Subject)
            .join(
                models.ClassSession,
                models.ClassSession.id == models.AttendanceRecord.class_session_id,
            )
            .join(models.Subject, models.Subject.id == models.ClassSession.subject_id)
            .where(models.AttendanceRecord.student_id == student.id)
            .order_by(
                models.ClassSession.session_date.desc(),
                models.ClassSession.starts_at.desc(),
            )
        ).all()
        items = [
            {
                "date": class_session.session_date.isoformat(),
                "subject": subject.name,
                "session": class_session.title or "Class session",
                "status": attendance.status,
            }
            for attendance, class_session, subject in records
        ]
        return _ok({"items": items, "total": len(items)})
    today = date.today()
    items = []
    subjects = ("DBMS", "AI", "CN", "SE")
    for offset in range(1, 25):
        day = today - timedelta(days=offset)
        if day.weekday() < 5:
            items.append({
                "date": day.isoformat(),
                "subject": subjects[offset % len(subjects)],
                "session": "Lecture",
                "status": "absent" if offset in (4, 13, 19) else "present",
            })
    return _ok({"items": items, "total": len(items)})


@app.get("/api/notifications")
@login_required
def api_notifications():
    items = [
        {"title": "Assignment submission", "message": "Submit the DBMS assignment by 5:00 PM.", "is_read": False, "created_at": f"{date.today().isoformat()}T09:30:00"},
        {"title": "Attendance update", "message": "Your SE attendance is close to the threshold.", "is_read": True, "created_at": f"{(date.today() - timedelta(days=2)).isoformat()}T14:10:00"},
        {"title": "Mentor meeting reminder", "message": "Your monthly mentor meeting is scheduled for this week.", "is_read": False, "created_at": f"{(date.today() - timedelta(days=3)).isoformat()}T11:00:00"},
        {"title": "Department announcement", "message": "The project review schedule is available from the department office.", "is_read": True, "created_at": f"{(date.today() - timedelta(days=5)).isoformat()}T13:45:00"},
    ]
    return _ok({"items": items, "total": len(items)})


@app.get("/api/tasks")
@login_required
def api_tasks():
    due_soon = (date.today() + timedelta(days=2)).isoformat()
    due_later = (date.today() + timedelta(days=10)).isoformat()
    items = [
        {"id": "task-dbms-01", "title": "Mini project abstract", "course": "DBMS · Project", "due_at": f"{due_soon}T17:00:00"},
        {"id": "task-ai-02", "title": "AI lab observation record", "course": "Artificial Intelligence", "due_at": f"{due_soon}T15:30:00"},
        {"id": "task-cn-03", "title": "Computer Networks case study", "course": "Computer Networks", "due_at": f"{due_later}T23:59:00"},
        {"id": "task-se-04", "title": "Software Engineering review notes", "course": "Software Engineering", "due_at": f"{due_later}T17:00:00"},
    ]
    return _ok({"items": items, "total": len(items)})


@app.get("/api/mentors/me/students")
@login_required
@roles_required("mentor")
def api_mentor_students():
    args = request.args
    rows = [
        {"id": i, "roll_no": roll, "full_name": name, "division": div, "attendance": pct,
         "is_low": pct < LOW_ATTENDANCE_THRESHOLD}
        for i, roll, name, div, pct in STUDENTS
    ]
    by_attendance = sorted(rows, key=lambda r: r["attendance"])
    view = args.get("view", "")
    if view == "top5":
        rows = by_attendance[::-1][:5]
    elif view == "attention":
        rows = by_attendance[:5]
    elif view == "below_threshold":
        rows = [r for r in rows if r["is_low"]]

    query = args.get("q", "").lower()
    if query:
        rows = [r for r in rows if query in r["full_name"].lower() or query in r["roll_no"].lower()]
    if args.get("sort") in ("roll_no", "full_name", "attendance"):
        rows = sorted(rows, key=lambda r: r[args["sort"]], reverse=args.get("order") == "desc")

    try:
        per_page = int(args.get("per_page", 10))
        page = int(args.get("page", 1))
    except (TypeError, ValueError):
        return _fail("Pagination values must be positive integers.", "VALIDATION_ERROR", 400)
    if per_page < 1 or per_page > 100 or page < 1:
        return _fail("Pagination values must be positive integers (per_page maximum: 100).", "VALIDATION_ERROR", 400)
    start = (page - 1) * per_page
    return _ok({"items": rows[start:start + per_page], "total": len(rows)})


   
# ======================================
# Start Server 
# ======================================
if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes"})