import re

SUPPORTED_LANGUAGES = {
    "en": "English",
    "te": "Telugu",
    "hi": "Hindi",
    "ta": "Tamil",
    "kn": "Kannada",
    "ml": "Malayalam",
    "mr": "Marathi",
    "bn": "Bengali",
    "gu": "Gujarati",
    "pa": "Punjabi",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CALLER_RE = re.compile(r"^\+?[0-9]{8,15}$")


def validate_password(password):
    if not isinstance(password, str) or not (8 <= len(password) <= 72):
        return "Password must be 8 to 72 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must include a letter and a number."
    return None


def validate_registration(payload):
    errors = {}
    name = (payload.get("full_name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    password = payload.get("password") or ""
    language = (payload.get("preferred_language") or "en").strip().lower()
    if not (2 <= len(name) <= 120):
        errors["full_name"] = "Name must be 2 to 120 characters."
    if not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    password_error = validate_password(password)
    if password_error:
        errors["password"] = password_error
    if language not in SUPPORTED_LANGUAGES:
        errors["preferred_language"] = "Choose one of the supported languages."
    if "phone" not in payload or str(payload.get("phone", "")).strip() == "":
        errors["phone"] = "A phone number is required."
    return errors


def validate_language(code):
    if not isinstance(code, str) or code.strip().lower() not in SUPPORTED_LANGUAGES:
        return "Choose one of the supported languages."
    return None


def validate_caller(number):
    if number is None or str(number).strip() == "":
        return None
    cleaned = re.sub(r"[\s\-()]", "", str(number))
    if not CALLER_RE.match(cleaned):
        return "Caller number must contain 8 to 15 digits."
    return None
