from flask import Blueprint, request
from flask_jwt_extended import jwt_required
from sqlalchemy import func

from app.extensions import db
from app.models import CallRecord, NlpAnalysis, Notification, RiskAssessment, SpeechTranscript, User, VoiceAnalysis
from app.routes.auth_routes import current_user
from app.services.notification_service import deliver, list_for_user, resolve_target
from app.services.otp_service import generate_for_user, verify_for_user
from app.services.risk_service import assess_stored, serialize_risk
from app.services.sms_service import SmsError
from app.utils.responses import err, ok
from app.utils.security import normalize_phone
from app.utils.validators import validate_caller

account_bp = Blueprint("account", __name__)


def _user_or_401():
    user = current_user()
    if user is None:
        return None, err("unauthorized", "The user for this token no longer exists.", 401)
    return user, None


@account_bp.post("/otp/generate")
@jwt_required()
def otp_generate():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    try:
        data = generate_for_user(user, payload.get("purpose", "phone_verification"))
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    except PermissionError as exc:
        return err("rate_limited", str(exc), 429)
    except TimeoutError as exc:
        return err("resend_cooldown", str(exc), 429)
    except SmsError as exc:
        status = 503 if exc.code in {"sms_not_configured", "sms_misconfigured"} else 502
        return err(exc.code, str(exc), status)
    return ok(data, "Verification code issued.")


@account_bp.post("/otp/verify")
@jwt_required()
def otp_verify():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    try:
        data = verify_for_user(user, payload.get("code", ""))
    except ValueError as exc:
        return err("invalid_otp", str(exc), 400)
    except LookupError as exc:
        return err("otp_missing", str(exc), 404)
    except PermissionError as exc:
        return err("otp_locked", str(exc), 423)
    except TimeoutError as exc:
        return err("otp_expired", str(exc), 410)
    return ok(data, "Phone number verified.")


@account_bp.post("/notifications/send")
@jwt_required()
def send_notification():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    channels = payload.get("channels") or ["in_app"]
    if isinstance(channels, str):
        channels = [channels]
    try:
        target = resolve_target(user, payload.get("user_id"))
        rows = deliver(
            target,
            payload.get("event", "high_risk_call"),
            channels,
            severity=payload.get("severity", "warning"),
            fcm_token=payload.get("fcm_token"),
        )
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    except PermissionError as exc:
        return err("forbidden", str(exc), 403)
    except LookupError as exc:
        return err("not_found", str(exc), 404)
    return ok({"notifications": rows}, "Notification processed.")


@account_bp.get("/notifications")
@jwt_required()
def notifications():
    user, failure = _user_or_401()
    if failure:
        return failure
    return ok({"notifications": list_for_user(user)})


@account_bp.get("/calls/history")
@jwt_required()
def history():
    user, failure = _user_or_401()
    if failure:
        return failure
    records = (
        CallRecord.query.filter_by(user_id=user.id)
        .order_by(CallRecord.created_at.desc())
        .limit(100)
        .all()
    )
    items = []
    for record in records:
        risk = (
            RiskAssessment.query.filter_by(call_record_id=record.id)
            .order_by(RiskAssessment.created_at.desc())
            .first()
        )
        voice = (
            VoiceAnalysis.query.filter_by(call_record_id=record.id)
            .order_by(VoiceAnalysis.created_at.desc())
            .first()
        )
        transcript = (
            SpeechTranscript.query.filter_by(call_record_id=record.id)
            .order_by(SpeechTranscript.created_at.desc())
            .first()
        )
        items.append(
            {
                "id": record.id,
                "caller_number": record.caller_number,
                "contact_saved": record.contact_saved,
                "source": record.source,
                "duration_seconds": record.duration_seconds,
                "created_at": record.created_at.isoformat() + "Z",
                "voice_label": voice.label if voice else None,
                "transcript_excerpt": (transcript.transcript or "")[:180] if transcript else None,
                "risk": serialize_risk(risk) if risk else None,
            }
        )
    return ok({"calls": items})


@account_bp.post("/calls/incoming")
@jwt_required()
def incoming():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    caller = payload.get("caller_number")
    caller_error = validate_caller(caller)
    if caller_error or not caller:
        return err("validation_error", caller_error or "A caller number is required.", 400)
    try:
        normalized = normalize_phone(caller)
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    contact_saved = bool(payload.get("contact_saved", False))
    record = CallRecord(
        user_id=user.id,
        caller_number=normalized,
        contact_saved=contact_saved,
        source="incoming_screen",
    )
    db.session.add(record)
    db.session.commit()
    assessment = assess_stored(user, call_id=record.id, caller_number=normalized)
    if assessment["category"] == "high":
        assessment["notifications"] = deliver(user, "high_risk_call", ["in_app", "push"], severity="high", fcm_token=payload.get("fcm_token"))
    assessment["live_audio_analysis"] = False
    assessment["limitation"] = (
        "Android call screening can see the incoming number where the platform allows it. "
        "It does not receive cellular call audio, so this response is a reputation check only."
    )
    return ok(assessment, "Caller reputation checked.")


@account_bp.get("/dashboard/stats")
@jwt_required()
def stats():
    user, failure = _user_or_401()
    if failure:
        return failure
    def count(model, **filters):
        return model.query.filter_by(user_id=user.id, **filters).count()

    voice_rows = (
        db.session.query(VoiceAnalysis.label, func.count(VoiceAnalysis.id))
        .filter(VoiceAnalysis.user_id == user.id)
        .group_by(VoiceAnalysis.label)
        .all()
    )
    labels = {"genuine": 0, "synthetic": 0, "uncertain": 0, "failed": 0}
    for label, amount in voice_rows:
        key = label or "failed"
        labels[key] = labels.get(key, 0) + int(amount)
    risk_rows = (
        db.session.query(RiskAssessment.category, func.count(RiskAssessment.id))
        .filter(RiskAssessment.user_id == user.id)
        .group_by(RiskAssessment.category)
        .all()
    )
    categories = {"low": 0, "medium": 0, "high": 0}
    for category, amount in risk_rows:
        categories[category] = int(amount)
    recent = (
        RiskAssessment.query.filter_by(user_id=user.id)
        .order_by(RiskAssessment.created_at.desc())
        .limit(6)
        .all()
    )
    data = {
        "calls": count(CallRecord),
        "voice_analyses": count(VoiceAnalysis),
        "transcripts": count(SpeechTranscript),
        "nlp_analyses": count(NlpAnalysis),
        "notifications": count(Notification),
        "risk_categories": categories,
        "voice_labels": labels,
        "recent_assessments": [serialize_risk(row) for row in recent],
    }
    if user.role == "admin":
        data["admin"] = {
            "users": User.query.count(),
            "admins": User.query.filter_by(role="admin").count(),
            "calls": CallRecord.query.count(),
            "high_risk": RiskAssessment.query.filter_by(category="high").count(),
            "voice_analyses": VoiceAnalysis.query.count(),
            "otp_verified": 0,
        }
        from app.models import OtpVerification

        data["admin"]["otp_issued"] = OtpVerification.query.count()
        data["admin"]["otp_verified"] = OtpVerification.query.filter_by(consumed=True, attempts=0).count()
    return ok(data)


@account_bp.get("/admin/users")
@jwt_required()
def admin_users():
    user, failure = _user_or_401()
    if failure:
        return failure
    if user.role != "admin":
        return err("forbidden", "An admin account is required.", 403)
    rows = User.query.order_by(User.created_at.desc()).limit(200).all()
    from app.services.auth_service import public_user

    return ok({"users": [public_user(row) for row in rows]})
