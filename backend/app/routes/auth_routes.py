from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.extensions import db
from app.models import User
from app.services.auth_service import login_user, public_user, register_user, set_language
from app.utils.responses import err, ok
from app.utils.validators import validate_language

auth_bp = Blueprint("auth", __name__)


def current_user():
    identity = get_jwt_identity()
    if identity is None:
        return None
    return db.session.get(User, int(identity))


@auth_bp.post("/auth/register")
def register():
    payload = request.get_json(silent=True) or {}
    try:
        data = register_user(payload, request.headers.get("X-Admin-Setup-Token"))
    except ValueError as exc:
        details = exc.args[0] if exc.args and isinstance(exc.args[0], dict) else None
        message = "Registration input is invalid." if details else str(exc)
        return err("validation_error", message, 400, details)
    except PermissionError as exc:
        return err("forbidden", str(exc), 403)
    except FileExistsError as exc:
        return err("conflict", str(exc), 409)
    return ok(data, "Account created.", 201)


@auth_bp.post("/auth/login")
def login():
    payload = request.get_json(silent=True) or {}
    try:
        data = login_user(payload.get("email"), payload.get("password"))
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    except PermissionError as exc:
        return err("invalid_credentials", str(exc), 401)
    return ok(data, "Logged in.")


@auth_bp.get("/user/profile")
@jwt_required()
def profile():
    user = current_user()
    if user is None:
        return err("unauthorized", "The user for this token no longer exists.", 401)
    return ok(public_user(user))


@auth_bp.put("/user/language")
@jwt_required()
def language():
    user = current_user()
    if user is None:
        return err("unauthorized", "The user for this token no longer exists.", 401)
    payload = request.get_json(silent=True) or {}
    code = (payload.get("language") or payload.get("preferred_language") or "").strip().lower()
    message = validate_language(code)
    if message:
        return err("validation_error", message, 400)
    return ok(set_language(user, code), "Language updated.")
