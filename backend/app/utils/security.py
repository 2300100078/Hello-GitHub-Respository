import hashlib
import hmac
import re

from cryptography.fernet import Fernet, InvalidToken
from werkzeug.security import check_password_hash, generate_password_hash


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password_hash, password):
    return check_password_hash(password_hash, password)


def hash_otp(pepper, phone, code):
    material = f"{pepper}:{phone}:{code}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def otp_matches(expected_hash, pepper, phone, code):
    actual = hash_otp(pepper, phone, code)
    return hmac.compare_digest(expected_hash, actual)


def normalize_phone(value, default_country="91"):
    if value is None:
        raise ValueError("A phone number is required.")
    raw = re.sub(r"[^\d+]", "", str(value).strip())
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if raw.startswith("+"):
        digits = raw[1:]
    else:
        digits = raw
        if digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10:
            digits = f"{default_country}{digits}"
    if not digits.isdigit() or not (8 <= len(digits) <= 15):
        raise ValueError("Enter a valid phone number with 8 to 15 digits.")
    return "+" + digits


def mask_phone(phone):
    if not phone or len(phone) < 5:
        return "****"
    return phone[:3] + ("*" * max(1, len(phone) - 5)) + phone[-2:]


def encrypt_phone(phone, fernet_key):
    if not fernet_key:
        return phone
    return Fernet(fernet_key.encode("utf-8")).encrypt(phone.encode("utf-8")).decode("utf-8")


def decrypt_phone(stored, fernet_key):
    if not fernet_key:
        return stored
    try:
        return Fernet(fernet_key.encode("utf-8")).decrypt(stored.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError) as exc:
        raise ValueError("The stored phone number could not be decrypted.") from exc
