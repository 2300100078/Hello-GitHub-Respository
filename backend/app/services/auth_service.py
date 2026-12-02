from flask import current_app
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import AdminUser, LanguagePreference, User
from app.utils.security import encrypt_phone, hash_password, mask_phone, normalize_phone, verify_password
from app.utils.validators import validate_registration


def public_user(user):
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone_masked": mask_phone(_plain_phone(user)),
        "role": user.role,
        "preferred_language": user.preferred_language,
        "created_at": user.created_at.isoformat() + "Z",
    }


def _plain_phone(user):
    from app.utils.security import decrypt_phone

    return decrypt_phone(user.phone, current_app.config.get("PHONE_FERNET_KEY", ""))


def register_user(payload, setup_token=None):
    errors = validate_registration(payload)
    phone = None
    try:
        phone = normalize_phone(payload.get("phone"), current_app.config["DEFAULT_PHONE_COUNTRY_CODE"])
    except ValueError as exc:
        errors["phone"] = str(exc)
    if errors:
        raise ValueError(errors)
    role = "user"
    expected = current_app.config.get("ADMIN_SETUP_TOKEN") or ""
    if setup_token:
        if not expected or setup_token != expected:
            raise PermissionError("The admin setup token is not valid.")
        role = "admin"
    user = User(
        full_name=payload["full_name"].strip(),
        email=payload["email"].strip().lower(),
        phone=encrypt_phone(phone, current_app.config.get("PHONE_FERNET_KEY", "")),
        password_hash=hash_password(payload["password"]),
        role=role,
        preferred_language=payload.get("preferred_language", "en").strip().lower(),
    )
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError as exc:
        db.session.rollback()
        raise FileExistsError("An account with that email or phone already exists.") from exc
    db.session.add(LanguagePreference(user_id=user.id, language_code=user.preferred_language))
    if role == "admin":
        db.session.add(AdminUser(user_id=user.id))
    db.session.commit()
    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role, "language": user.preferred_language})
    return {"access_token": token, "user": public_user(user)}


def login_user(email, password):
    if not email or not password:
        raise ValueError("Email and password are required.")
    user = User.query.filter_by(email=str(email).strip().lower()).first()
    if user is None or not verify_password(user.password_hash, password):
        raise PermissionError("The email or password is incorrect.")
    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role, "language": user.preferred_language})
    return {"access_token": token, "user": public_user(user)}


def set_language(user, language):
    user.preferred_language = language
    preference = user.language_preference
    if preference is None:
        preference = LanguagePreference(user_id=user.id, language_code=language)
        db.session.add(preference)
    else:
        preference.language_code = language
    db.session.commit()
    return public_user(user)
