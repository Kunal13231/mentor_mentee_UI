import hashlib
import hmac
import os
import re
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps
import secrets

import click
from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import URL, func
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
}
for role in ROLES:
    BUILT_PAGES[(role, "security")] = "account-security.html"

ROLE_PAGES = {
    "student": {"dashboard", "attendance", "instructions", "tasks", "notifications", "profile", "security"},
    "mentor": {"dashboard", "students", "attendance", "instructions", "broadcast", "tasks", "notifications", "reports", "security"},
    "staff": {"dashboard", "attendance", "tasks", "notifications", "security"},
    "hod": {"dashboard", "students", "staff", "attendance", "tasks", "analytics", "reports", "security"},
    "admin": {"dashboard", "users", "students", "mentors", "staff", "devices", "settings", "audit", "security"},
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


def _email_otp_hash(user_id, code):
    secret = app.config.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("Set SESSION_SECRET in the local .env before registering.")
    message = f"student-email-otp:{user_id}:{code}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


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
    }:
        return None
    if request.path in {"/register", "/verify-email"}:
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
    email = str(payload.get("email", "")).strip().lower()
    password = payload.get("password")
    if not email or not isinstance(password, str):
        return _fail("Invalid email or password", "INVALID_CREDENTIALS", 401)

    user = db.session.execute(
        db.select(models.User).where(func.lower(models.User.email) == email)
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
        full_name = _required_text(payload, "full_name", "Full name", 160)
        email = _required_text(payload, "email", "Email", 254).lower()
        password = payload.get("password")
        if not _password_is_valid(password):
            raise ValueError("Password must be between 12 and 128 characters.")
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
    if db.session.execute(
        db.select(models.User.id).where(func.lower(models.User.email) == email)
    ).scalar_one_or_none() is not None:
        return _fail("An account already uses this email address.", "DUPLICATE_EMAIL", 409)

    role = db.session.execute(
        db.select(models.Role).where(models.Role.name == "student")
    ).scalar_one_or_none()
    if role is None:
        return _fail(
            "Role records are missing. Initialize the role catalogue first.",
            "ROLE_CATALOG_MISSING",
            409,
        )

    user = models.User(
        role=role,
        email=email,
        full_name=full_name,
        password_hash=generate_password_hash(password),
        is_active=False,
    )
    db.session.add(user)
    try:
        db.session.flush()
        code = f"{secrets.randbelow(1_000_000):06d}"
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        db.session.add(models.EmailVerificationCode(
            user_id=user.id,
            code_hash=_email_otp_hash(user.id, code),
            expires_at=now + EMAIL_OTP_LIFETIME,
            sent_at=now,
        ))
        _send_verification_email(user, code)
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
        return _fail("An account already uses this email address.", "DUPLICATE_EMAIL", 409)

    response = _ok(
        {"email": user.email},
        "Registration received. Enter the six-digit code sent to your email.",
    )
    response.status_code = 201
    return response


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
    user = db.session.execute(
        db.select(models.User)
        .join(models.Role)
        .where(func.lower(models.User.email) == email, models.Role.name == "student")
    ).scalar_one_or_none()
    verification = (
        db.session.get(models.EmailVerificationCode, user.id)
        if user is not None and not user.is_active
        else None
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if verification is None or verification.expires_at <= now:
        return _fail("The code is invalid or expired. Request a new code.", "INVALID_OTP", 400)
    if verification.attempt_count >= EMAIL_OTP_MAX_ATTEMPTS:
        return _fail("Too many incorrect codes. Request a new code.", "OTP_ATTEMPTS_EXCEEDED", 429)

    expected_hash = _email_otp_hash(user.id, code)
    if not hmac.compare_digest(verification.code_hash, expected_hash):
        verification.attempt_count += 1
        db.session.commit()
        if verification.attempt_count >= EMAIL_OTP_MAX_ATTEMPTS:
            return _fail("Too many incorrect codes. Request a new code.", "OTP_ATTEMPTS_EXCEEDED", 429)
        return _fail("The verification code is incorrect.", "INVALID_OTP", 400)

    user.is_active = True
    db.session.delete(verification)
    db.session.commit()
    return _ok({"email": user.email}, "Email verified. You can now sign in.")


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
    user = db.session.execute(
        db.select(models.User)
        .join(models.Role)
        .where(func.lower(models.User.email) == email, models.Role.name == "student")
    ).scalar_one_or_none()
    try:
        if user is not None and not user.is_active:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            verification = db.session.get(models.EmailVerificationCode, user.id)
            if (
                verification is not None
                and now - verification.sent_at < EMAIL_OTP_RESEND_COOLDOWN
            ):
                return _fail(
                    "Wait a minute before requesting another code.",
                    "OTP_RESEND_COOLDOWN",
                    429,
                )
            code = f"{secrets.randbelow(1_000_000):06d}"
            if verification is None:
                verification = models.EmailVerificationCode(
                    user_id=user.id,
                    code_hash=_email_otp_hash(user.id, code),
                    expires_at=now + EMAIL_OTP_LIFETIME,
                    attempt_count=0,
                    sent_at=now,
                )
                db.session.add(verification)
            else:
                verification.code_hash = _email_otp_hash(user.id, code)
                verification.expires_at = now + EMAIL_OTP_LIFETIME
                verification.attempt_count = 0
                verification.sent_at = now
            _send_verification_email(user, code)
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
    try:
        if role_name == "student":
            roll_number = _required_text(payload, "roll_number", "Roll number", 32)
            division = _required_text(payload, "division", "Division", 16)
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
            profile = lambda user: models.Student(
                user=user,
                department=department,
                semester=semester,
                roll_number=roll_number,
                division=division,
                enrolled_on=date.today(),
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
            db.session.add(profile(user))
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
    subjects = [("DBMS", 88), ("AI", 79), ("CN", 91), ("SE", 76)]
    return _ok({
        "overall": 82, "present": 82, "absent": 18, "threshold": LOW_ATTENDANCE_THRESHOLD,
        "subjects": [{"subject": name, "percentage": pct} for name, pct in subjects],
    })


@app.get("/api/attendance/student/me/history")
@login_required
@roles_required("student")
def api_attendance_history():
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