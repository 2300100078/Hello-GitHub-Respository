import re
import secrets
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models import OtpVerification
from app.services.sms_service import CaptureSms, SmsError, send_sms
from app.utils.security import decrypt_phone, hash_otp, otp_matches

ALLOWED_PURPOSE = "phone_verification"
BLOCKED_PURPOSES = {
    "banking_otp",
    "bank_otp",
    "upi",
    "upi_pin",
    "kyc",
    "card_otp",
    "transaction_otp",
}


def _digits_from_body(body):
    match = re.search(r"\b(\d{6})\b", body)
    return match.group(1) if match else None


def generate_for_user(user, purpose):
    purpose = (purpose or ALLOWED_PURPOSE).strip().lower()
    if purpose in BLOCKED_PURPOSES or purpose != ALLOWED_PURPOSE:
        raise ValueError(
            "This OTP system only verifies the phone number on the user account. It does not request, receive, or check banking OTPs, UPI PINs, or other financial credentials."
        )
    phone = decrypt_phone(user.phone, current_app.config.get("PHONE_FERNET_KEY", ""))
    now = datetime.utcnow()
    window_start = now - timedelta(hours=1)
    recent_count = (
        db.session.query(func.count(OtpVerification.id))
        .filter(OtpVerification.user_id == user.id, OtpVerification.created_at >= window_start)
        .scalar()
    )
    if recent_count >= int(current_app.config["OTP_RATE_LIMIT_PER_HOUR"]):
        raise PermissionError("Too many verification codes were requested. Wait before trying again.")

    active = (
        OtpVerification.query.filter_by(user_id=user.id, consumed=False)
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    cooldown = int(current_app.config["OTP_RESEND_COOLDOWN_SECONDS"])
    if active and (now - active.created_at).total_seconds() < cooldown:
        raise TimeoutError(f"Wait {cooldown} seconds before requesting another code.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    provider = current_app.config["SMS_PROVIDER"]
    body = (
        f"Your voice-fraud-detection account code is {code}. "
        "It expires in a few minutes. This is not a bank or UPI OTP. Do not share it."
    )
    if provider == "capture":
        outbox = current_app.extensions["sms_outbox"]
        delivery = outbox.send(phone, body)
    else:
        delivery = send_sms(phone, body, provider)

    if active and not active.consumed:
        active.consumed = True
    row = OtpVerification(
        user_id=user.id,
        phone=user.phone,
        purpose=ALLOWED_PURPOSE,
        code_hash=hash_otp(current_app.config["OTP_PEPPER"], phone, code),
        expires_at=now + timedelta(seconds=int(current_app.config["OTP_EXPIRY_SECONDS"])),
        attempts=0,
        max_attempts=int(current_app.config["OTP_MAX_ATTEMPTS"]),
        consumed=False,
        delivery_status=delivery.get("status", "sent"),
    )
    db.session.add(row)
    db.session.commit()
    return {
        "id": row.id,
        "purpose": row.purpose,
        "delivery": delivery,
        "expires_at": row.expires_at.isoformat() + "Z",
        "status": "pending",
        "code_included": False,
    }


def verify_for_user(user, code):
    if not isinstance(code, str) or not re.fullmatch(r"\d{6}", code.strip()):
        raise ValueError("Enter the six-digit verification code.")
    code = code.strip()
    row = (
        OtpVerification.query.filter_by(user_id=user.id, consumed=False, purpose=ALLOWED_PURPOSE)
        .order_by(OtpVerification.created_at.desc())
        .first()
    )
    if row is None:
        raise LookupError("No active verification code exists. Request a new one.")
    now = datetime.utcnow()
    if row.attempts >= row.max_attempts:
        raise PermissionError("This code is locked after too many attempts. Request a new one.")
    if now > row.expires_at:
        row.consumed = True
        db.session.commit()
        raise TimeoutError("This verification code has expired.")
    phone = decrypt_phone(user.phone, current_app.config.get("PHONE_FERNET_KEY", ""))
    if not otp_matches(row.code_hash, current_app.config["OTP_PEPPER"], phone, code):
        row.attempts += 1
        locked = row.attempts >= row.max_attempts
        if locked:
            row.consumed = True
        db.session.commit()
        if locked:
            raise PermissionError("This code is locked after too many attempts. Request a new one.")
        remaining = row.max_attempts - row.attempts
        raise ValueError(f"The verification code is incorrect. {remaining} attempt(s) remain.")
    row.consumed = True
    db.session.commit()
    return {"id": row.id, "status": "verified", "purpose": row.purpose}


def ensure_outbox(app):
    if app.config.get("SMS_PROVIDER") == "capture":
        app.extensions["sms_outbox"] = CaptureSms()
