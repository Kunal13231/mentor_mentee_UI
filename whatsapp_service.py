"""Official Meta WhatsApp Cloud API client with an explicit no-send mock mode."""

from dataclasses import dataclass
import logging
import os
import re
from typing import Mapping
from urllib.parse import urlsplit

import requests


logger = logging.getLogger(__name__)
_API_VERSION_PATTERN = re.compile(r"^v\d+\.\d+$")
_TEMPLATE_PATTERN = re.compile(r"^[a-z0-9_]{1,128}$")
_E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


class WhatsAppConfigurationError(ValueError):
    """Raised when production Cloud API configuration is incomplete or invalid."""


@dataclass(frozen=True)
class WhatsAppConfig:
    mode: str
    access_token: str | None = None
    phone_number_id: str | None = None
    business_account_id: str | None = None
    api_version: str | None = None
    template_name: str | None = None
    template_language: str = "en_US"
    app_secret: str | None = None
    webhook_verify_token: str | None = None
    webhook_url: str | None = None


@dataclass(frozen=True)
class SendResult:
    status: str
    message_id: str | None = None
    error: str | None = None
    temporary: bool = False


def load_whatsapp_config(environ: Mapping[str, str] | None = None) -> WhatsAppConfig:
    values = os.environ if environ is None else environ
    mode = values.get("WHATSAPP_MODE", "mock").strip().lower()
    if mode not in {"mock", "cloud"}:
        raise WhatsAppConfigurationError("WHATSAPP_MODE must be either 'mock' or 'cloud'.")
    if mode == "mock":
        return WhatsAppConfig(
            mode="mock",
            template_name=values.get("WHATSAPP_TEMPLATE_NAME", "").strip() or None,
            template_language=values.get("WHATSAPP_TEMPLATE_LANGUAGE", "en_US").strip(),
        )

    required = (
        "WHATSAPP_ACCESS_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_BUSINESS_ACCOUNT_ID",
        "WHATSAPP_API_VERSION",
        "WHATSAPP_TEMPLATE_NAME",
        "WHATSAPP_APP_SECRET",
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN",
        "WHATSAPP_WEBHOOK_URL",
    )
    missing = [name for name in required if not values.get(name, "").strip()]
    if missing:
        raise WhatsAppConfigurationError(
            "Cloud mode requires these environment variables: " + ", ".join(missing)
        )

    version = values["WHATSAPP_API_VERSION"].strip()
    template_name = values["WHATSAPP_TEMPLATE_NAME"].strip()
    phone_number_id = values["WHATSAPP_PHONE_NUMBER_ID"].strip()
    business_account_id = values["WHATSAPP_BUSINESS_ACCOUNT_ID"].strip()
    language = values.get("WHATSAPP_TEMPLATE_LANGUAGE", "en_US").strip()
    webhook_url = values["WHATSAPP_WEBHOOK_URL"].strip()
    if not _API_VERSION_PATTERN.fullmatch(version):
        raise WhatsAppConfigurationError("WHATSAPP_API_VERSION must look like vNN.0.")
    if not phone_number_id.isdigit() or not business_account_id.isdigit():
        raise WhatsAppConfigurationError("WhatsApp phone-number and business-account IDs must be numeric.")
    if not _TEMPLATE_PATTERN.fullmatch(template_name):
        raise WhatsAppConfigurationError("WHATSAPP_TEMPLATE_NAME has an invalid format.")
    if not language or len(language) > 16:
        raise WhatsAppConfigurationError("WHATSAPP_TEMPLATE_LANGUAGE is invalid.")
    try:
        parsed_webhook = urlsplit(webhook_url)
        webhook_host = parsed_webhook.hostname
        parsed_webhook.port
    except ValueError:
        raise WhatsAppConfigurationError("WHATSAPP_WEBHOOK_URL is invalid.") from None
    if (
        parsed_webhook.scheme != "https"
        or not webhook_host
        or parsed_webhook.username
        or parsed_webhook.password
        or parsed_webhook.path.rstrip("/") != "/webhooks/whatsapp"
        or parsed_webhook.query
        or parsed_webhook.fragment
    ):
        raise WhatsAppConfigurationError(
            "WHATSAPP_WEBHOOK_URL must be an HTTPS URL ending in /webhooks/whatsapp."
        )

    return WhatsAppConfig(
        mode="cloud",
        access_token=values["WHATSAPP_ACCESS_TOKEN"].strip(),
        phone_number_id=phone_number_id,
        business_account_id=business_account_id,
        api_version=version,
        template_name=template_name,
        template_language=language,
        app_secret=values["WHATSAPP_APP_SECRET"].strip(),
        webhook_verify_token=values["WHATSAPP_WEBHOOK_VERIFY_TOKEN"].strip(),
        webhook_url=webhook_url,
    )


def is_valid_e164(number: str) -> bool:
    return bool(_E164_PATTERN.fullmatch(number))


def send_absence_template(
    recipient: str,
    student_name: str,
    attendance_date: str,
    subject_name: str,
) -> SendResult:
    if not is_valid_e164(recipient):
        return SendResult(status="failed", error="Guardian number is not a valid E.164 number.")

    config = load_whatsapp_config()
    if config.mode == "mock":
        logger.info("WhatsApp mock notification processed; no external message was sent.")
        return SendResult(status="mocked")

    url = (
        f"https://graph.facebook.com/{config.api_version}/"
        f"{config.phone_number_id}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient[1:],
        "type": "template",
        "template": {
            "name": config.template_name,
            "language": {"code": config.template_language},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": student_name},
                        {"type": "text", "text": attendance_date},
                        {"type": "text", "text": subject_name},
                    ],
                }
            ],
        },
    }

    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {config.access_token}"},
            json=payload,
            timeout=(5, 15),
        )
    except (requests.Timeout, requests.ConnectionError):
        logger.warning("WhatsApp Cloud API request failed before a response was received.")
        return SendResult(
            status="failed",
            error="WhatsApp service was temporarily unreachable.",
            temporary=True,
        )
    except requests.RequestException:
        logger.warning("WhatsApp Cloud API request failed.")
        return SendResult(
            status="failed",
            error="WhatsApp service request failed.",
            temporary=True,
        )

    logger.info("WhatsApp Cloud API responded with HTTP %s.", response.status_code)
    if not 200 <= response.status_code < 300:
        try:
            error_code = response.json().get("error", {}).get("code")
        except (ValueError, AttributeError):
            error_code = None
        safe_code = f" (code {error_code})" if isinstance(error_code, int) else ""
        return SendResult(
            status="failed",
            error=f"WhatsApp API rejected the request (HTTP {response.status_code}){safe_code}.",
            temporary=response.status_code == 429 or response.status_code >= 500,
        )

    try:
        messages = response.json().get("messages", [])
        message_id = messages[0].get("id")
    except (ValueError, AttributeError, IndexError, TypeError):
        message_id = None
    if not isinstance(message_id, str) or not message_id:
        return SendResult(
            status="failed",
            error="WhatsApp API returned an unrecognized success response.",
        )
    return SendResult(status="sent", message_id=message_id)
