import logging
import os

import requests

logger = logging.getLogger("voice_fraud.sms")


class SmsError(RuntimeError):
    def __init__(self, message, code="sms_failed"):
        super().__init__(message)
        self.code = code


class CaptureSms:
    """Test double. Stores the outbound SMS, including the OTP, outside the HTTP response."""

    def __init__(self):
        self.messages = []

    def send(self, phone, body):
        self.messages.append({"to": phone, "body": body})
        return {"provider": "capture", "status": "captured"}


def send_sms(phone, body, provider):
    provider = (provider or "none").lower()
    if provider == "capture":
        raise SmsError("The capture provider must be invoked from the test outbox.", "sms_misconfigured")
    if provider == "none":
        raise SmsError(
            "No SMS gateway is configured. Set SMS_PROVIDER to twilio or msg91 and provide the API credentials.",
            "sms_not_configured",
        )
    if provider == "log":
        if os.getenv("FLASK_ENV") == "production":
            raise SmsError("The log SMS provider is refused in production.", "sms_misconfigured")
        logger.warning("Local SMS log for %s: %s", phone, body)
        return {"provider": "log", "status": "logged_locally"}
    if provider == "twilio":
        return _twilio(phone, body)
    if provider == "msg91":
        return _msg91(phone, body)
    raise SmsError(f"Unknown SMS provider '{provider}'.", "sms_misconfigured")


def _twilio(phone, body):
    account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
    from_number = os.getenv("TWILIO_FROM_NUMBER", "")
    if not account_sid or not auth_token or not from_number:
        raise SmsError("Twilio credentials are incomplete. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM_NUMBER.", "sms_not_configured")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
    try:
        response = requests.post(
            url,
            data={"To": phone, "From": from_number, "Body": body},
            auth=(account_sid, auth_token),
            timeout=20,
        )
    except requests.RequestException as exc:
        raise SmsError(f"Twilio request failed: {exc}", "sms_failed") from exc
    if response.status_code >= 300:
        raise SmsError(f"Twilio rejected the message ({response.status_code}).", "sms_failed")
    payload = response.json()
    return {"provider": "twilio", "status": payload.get("status", "queued"), "sid": payload.get("sid")}


def _msg91(phone, body):
    auth_key = os.getenv("MSG91_AUTH_KEY", "")
    sender = os.getenv("MSG91_SENDER_ID", "")
    if not auth_key or not sender:
        raise SmsError("MSG91 credentials are incomplete. Set MSG91_AUTH_KEY and MSG91_SENDER_ID.", "sms_not_configured")
    digits = phone.lstrip("+")
    try:
        response = requests.post(
            "https://control.msg91.com/api/v5/flow/",
            headers={"authkey": auth_key, "content-type": "application/json"},
            json={
                "template_id": os.getenv("MSG91_TEMPLATE_ID", ""),
                "sender": sender,
                "short_url": "0",
                "recipients": [{"mobiles": digits, "var": body}],
            },
            timeout=20,
        )
    except requests.RequestException as exc:
        raise SmsError(f"MSG91 request failed: {exc}", "sms_failed") from exc
    if response.status_code >= 300:
        raise SmsError(f"MSG91 rejected the message ({response.status_code}).", "sms_failed")
    return {"provider": "msg91", "status": "submitted"}
