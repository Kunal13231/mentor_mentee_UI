"""Database-backed guardian notification eligibility, outbox, and webhook logic."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import re
from typing import Any

from sqlalchemy import or_, select, update

from extensions import db
from models import (
    AttendanceRecord,
    ClassSession,
    Student,
    StudentLeave,
    WhatsAppNotificationLog,
)
from whatsapp_service import (
    WhatsAppConfigurationError,
    is_valid_e164,
    send_absence_template,
)


MAX_AUTOMATIC_ATTEMPTS = 3
PROCESSING_LEASE = timedelta(minutes=5)
_PHONE_PUNCTUATION = re.compile(r"[\s().-]")


def normalize_guardian_phone(country_code: str, phone_number: str) -> tuple[str, str]:
    country = country_code.strip()
    if country.startswith("+"):
        country = country[1:]
    if not country.isdigit() or not 1 <= len(country) <= 3 or country.startswith("0"):
        raise ValueError("Enter a valid country calling code.")

    phone = _PHONE_PUNCTUATION.sub("", phone_number.strip())
    if phone.startswith("+"):
        digits = phone[1:]
        if not digits.startswith(country):
            raise ValueError("The number does not match the selected country code.")
        national_number = digits[len(country):]
    else:
        national_number = _PHONE_PUNCTUATION.sub("", phone)
    if not national_number.isdigit():
        raise ValueError("Enter a valid WhatsApp phone number.")
    national_number = national_number.lstrip("0")
    international_number = f"+{country}{national_number}"
    if not is_valid_e164(international_number):
        raise ValueError("Enter a valid WhatsApp number in E.164 format.")
    return international_number, f"+{country}"


def verify_webhook_signature(raw_body: bytes, signature: str | None, app_secret: str) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    supplied = signature.removeprefix("sha256=")
    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(supplied, expected)


def _skipped_log(attendance: AttendanceRecord, reason: str) -> WhatsAppNotificationLog:
    return WhatsAppNotificationLog(
        student_id=attendance.student_id,
        attendance_id=attendance.id,
        guardian_number=attendance.student.guardian_whatsapp_number,
        template_name=os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip() or None,
        status="skipped",
        error_message=reason,
    )


def finalize_attendance_session(session_id: int, actor_user_id: int) -> tuple[str, int]:
    session = db.session.execute(
        select(ClassSession)
        .where(ClassSession.id == session_id)
        .with_for_update()
    ).scalar_one_or_none()
    if session is None:
        raise LookupError("Attendance session was not found.")
    if session.status == "cancelled":
        raise ValueError("A cancelled attendance session cannot be finalized.")
    if session.status == "finalized":
        return session.status, 0

    absent_records = db.session.execute(
        select(AttendanceRecord)
        .where(
            AttendanceRecord.class_session_id == session.id,
            AttendanceRecord.status == "absent",
        )
        .order_by(AttendanceRecord.id)
    ).scalars()
    created = 0
    for attendance in absent_records:
        existing = db.session.execute(
            select(WhatsAppNotificationLog.id).where(
                WhatsAppNotificationLog.attendance_id == attendance.id
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue

        student = attendance.student
        approved_leave = db.session.execute(
            select(StudentLeave.id).where(
                StudentLeave.student_id == student.id,
                StudentLeave.status == "approved",
                StudentLeave.starts_on <= session.session_date,
                StudentLeave.ends_on >= session.session_date,
            )
        ).scalar_one_or_none()
        if approved_leave is not None:
            log = _skipped_log(attendance, "Approved leave covers this attendance date.")
        elif not student.guardian_whatsapp_number:
            log = _skipped_log(attendance, "Guardian WhatsApp number is not configured.")
        elif not student.guardian_whatsapp_consent:
            log = _skipped_log(attendance, "Guardian WhatsApp consent is missing.")
        elif not student.guardian_notifications_enabled:
            log = _skipped_log(attendance, "Guardian notifications are disabled.")
        elif not is_valid_e164(student.guardian_whatsapp_number):
            log = _skipped_log(attendance, "Guardian WhatsApp number is invalid.")
        else:
            log = WhatsAppNotificationLog(
                student_id=student.id,
                attendance_id=attendance.id,
                guardian_number=student.guardian_whatsapp_number,
                template_name=os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip() or None,
                status="pending",
            )
        db.session.add(log)
        created += 1

    session.status = "finalized"
    session.finalized_by_user_id = actor_user_id
    session.finalized_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.flush()
    return session.status, created


def cancel_attendance_session(session_id: int, actor_user_id: int) -> bool:
    session = db.session.execute(
        select(ClassSession)
        .where(ClassSession.id == session_id)
        .with_for_update()
    ).scalar_one_or_none()
    if session is None:
        raise LookupError("Attendance session was not found.")
    if session.status == "cancelled":
        return False

    session.status = "cancelled"
    session.cancelled_by_user_id = actor_user_id
    session.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.execute(
        update(WhatsAppNotificationLog)
        .where(
            WhatsAppNotificationLog.attendance_id.in_(
                select(AttendanceRecord.id).where(
                    AttendanceRecord.class_session_id == session.id
                )
            ),
            WhatsAppNotificationLog.status == "pending",
        )
        .values(
            status="skipped",
            error_message="Attendance session was cancelled before dispatch.",
            next_attempt_at=None,
        )
    )
    return True


def retry_notification(notification_id: int) -> WhatsAppNotificationLog:
    log = db.session.execute(
        select(WhatsAppNotificationLog)
        .where(WhatsAppNotificationLog.id == notification_id)
        .with_for_update()
    ).scalar_one_or_none()
    if log is None:
        raise LookupError("Notification was not found.")
    if log.status != "failed":
        raise ValueError("Only failed notifications can be retried.")

    attendance = db.session.get(AttendanceRecord, log.attendance_id)
    student = db.session.get(Student, log.student_id)
    if attendance is None or attendance.status != "absent":
        raise ValueError("The attendance record is no longer absent.")
    if attendance.class_session.status != "finalized":
        raise ValueError("The attendance session is not finalized.")
    if not student.guardian_whatsapp_consent or not student.guardian_notifications_enabled:
        raise ValueError("Guardian consent and notifications must be enabled before retry.")
    if not student.guardian_whatsapp_number or not is_valid_e164(student.guardian_whatsapp_number):
        raise ValueError("A valid guardian WhatsApp number is required before retry.")
    approved_leave = db.session.execute(
        select(StudentLeave.id).where(
            StudentLeave.student_id == student.id,
            StudentLeave.status == "approved",
            StudentLeave.starts_on <= attendance.class_session.session_date,
            StudentLeave.ends_on >= attendance.class_session.session_date,
        )
    ).scalar_one_or_none()
    if approved_leave is not None:
        raise ValueError("An approved leave covers this attendance date.")

    log.guardian_number = student.guardian_whatsapp_number
    log.template_name = os.getenv("WHATSAPP_TEMPLATE_NAME", "").strip() or None
    log.status = "pending"
    log.error_message = None
    log.attempt_count = 0
    log.next_attempt_at = None
    log.processing_started_at = None
    return log


def _mark_skipped(log: WhatsAppNotificationLog, reason: str) -> None:
    log.status = "skipped"
    log.error_message = reason
    log.next_attempt_at = None
    log.processing_started_at = None


def _process_claimed_notification(notification_id: int) -> None:
    log = db.session.execute(
        select(WhatsAppNotificationLog)
        .where(WhatsAppNotificationLog.id == notification_id)
        .with_for_update()
    ).scalar_one_or_none()
    if log is None or log.status != "processing":
        db.session.rollback()
        return

    attendance = db.session.execute(
        select(AttendanceRecord)
        .where(AttendanceRecord.id == log.attendance_id)
        .with_for_update()
    ).scalar_one()
    session = db.session.execute(
        select(ClassSession)
        .where(ClassSession.id == attendance.class_session_id)
        .with_for_update()
    ).scalar_one()
    student = db.session.get(Student, log.student_id)
    if session.status != "finalized" or attendance.status != "absent":
        _mark_skipped(log, "Attendance is no longer finalized as absent.")
        db.session.commit()
        return
    if not student.guardian_whatsapp_consent:
        _mark_skipped(log, "Guardian WhatsApp consent is missing.")
        db.session.commit()
        return
    if not student.guardian_notifications_enabled:
        _mark_skipped(log, "Guardian notifications are disabled.")
        db.session.commit()
        return
    number = student.guardian_whatsapp_number
    if not number or not is_valid_e164(number):
        _mark_skipped(log, "A valid guardian WhatsApp number is required.")
        db.session.commit()
        return
    approved_leave = db.session.execute(
        select(StudentLeave.id).where(
            StudentLeave.student_id == student.id,
            StudentLeave.status == "approved",
            StudentLeave.starts_on <= session.session_date,
            StudentLeave.ends_on >= session.session_date,
        )
    ).scalar_one_or_none()
    if approved_leave is not None:
        _mark_skipped(log, "Approved leave covers this attendance date.")
        db.session.commit()
        return

    log.guardian_number = number
    try:
        result = send_absence_template(
            recipient=number,
            student_name=student.user.full_name,
            attendance_date=session.session_date.isoformat(),
            subject_name=session.subject.name,
        )
    except WhatsAppConfigurationError as error:
        result = None
        send_error = str(error)
    else:
        send_error = None

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    log.processing_started_at = None
    if result is not None and result.status == "sent":
        log.status = "sent"
        log.whatsapp_message_id = result.message_id
        log.sent_at = now
        log.error_message = None
    elif result is not None and result.status == "mocked":
        log.status = "mocked"
        log.error_message = "Mock mode; no WhatsApp message was sent."
        log.next_attempt_at = None
    else:
        error_message = send_error or (result.error if result is not None else None)
        log.error_message = error_message or "WhatsApp message could not be sent."
        if result is not None and result.temporary and log.attempt_count < MAX_AUTOMATIC_ATTEMPTS:
            delay_seconds = 30 if log.attempt_count == 1 else 120
            log.status = "pending"
            log.next_attempt_at = now + timedelta(seconds=delay_seconds)
        else:
            log.status = "failed"
            log.next_attempt_at = None
    db.session.commit()


def process_pending_notifications(batch_size: int = 25) -> int:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.execute(
        update(WhatsAppNotificationLog)
        .where(
            WhatsAppNotificationLog.status == "processing",
            WhatsAppNotificationLog.processing_started_at < now - PROCESSING_LEASE,
        )
        .values(
            status="pending",
            processing_started_at=None,
            next_attempt_at=now,
        )
    )
    notification_ids = db.session.execute(
        select(WhatsAppNotificationLog.id)
        .where(
            WhatsAppNotificationLog.status == "pending",
            or_(
                WhatsAppNotificationLog.next_attempt_at.is_(None),
                WhatsAppNotificationLog.next_attempt_at <= now,
            ),
        )
        .order_by(WhatsAppNotificationLog.created_at, WhatsAppNotificationLog.id)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    ).scalars().all()
    for notification_id in notification_ids:
        log = db.session.get(WhatsAppNotificationLog, notification_id)
        if log is None or log.status != "pending":
            continue
        log.status = "processing"
        log.processing_started_at = now
        log.attempt_count += 1
        db.session.commit()
        _process_claimed_notification(notification_id)
    return len(notification_ids)


def update_webhook_statuses(payload: dict[str, Any]) -> int:
    processed = 0
    progress = {"sent": 1, "delivered": 2, "read": 3}
    entries = payload.get("entry", [])
    if not isinstance(entries, list):
        return 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        changes = entry.get("changes", [])
        if not isinstance(changes, list):
            continue
        for change in changes:
            if not isinstance(change, dict):
                continue
            value = change.get("value", {})
            statuses = value.get("statuses", []) if isinstance(value, dict) else []
            if not isinstance(statuses, list):
                continue
            for item in statuses:
                if not isinstance(item, dict):
                    continue
                message_id = item.get("id")
                status = item.get("status")
                if (
                    not isinstance(message_id, str)
                    or not isinstance(status, str)
                    or status not in {"sent", "delivered", "read", "failed"}
                ):
                    continue
                log = db.session.execute(
                    select(WhatsAppNotificationLog)
                    .where(WhatsAppNotificationLog.whatsapp_message_id == message_id)
                    .with_for_update()
                ).scalar_one_or_none()
                if log is None:
                    continue
                try:
                    event_time = datetime.fromtimestamp(
                        int(item.get("timestamp")), tz=timezone.utc
                    ).replace(tzinfo=None)
                except (TypeError, ValueError, OverflowError, OSError):
                    event_time = datetime.now(timezone.utc).replace(tzinfo=None)

                if status == "failed":
                    if log.status not in {"delivered", "read"}:
                        error_data = item.get("errors", [])
                        error_code = None
                        if isinstance(error_data, list) and error_data and isinstance(error_data[0], dict):
                            error_code = error_data[0].get("code")
                        suffix = (
                            f" (code {error_code})"
                            if isinstance(error_code, int) and not isinstance(error_code, bool)
                            else ""
                        )
                        log.status = "failed"
                        log.error_message = f"WhatsApp delivery failed{suffix}."
                        log.next_attempt_at = None
                elif log.status not in {"failed", "mocked", "skipped"} and progress.get(
                    log.status, 0
                ) < progress[status]:
                    log.status = status
                    log.error_message = None
                    if status == "sent" and log.sent_at is None:
                        log.sent_at = event_time
                    if status in {"delivered", "read"}:
                        if log.sent_at is None:
                            log.sent_at = event_time
                        if log.delivered_at is None:
                            log.delivered_at = event_time
                processed += 1
    return processed
