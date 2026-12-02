from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.ai.audio_io import AudioValidationError
from app.ai.inference import ModelNotReady
from app.routes.auth_routes import current_user
from app.services.audio_service import owned_call, store_upload
from app.services.nlp_service import NlpModelNotReady, analyze_text, resolve_text, save_analysis
from app.services.notification_service import deliver
from app.services.risk_service import assess_stored, serialize_risk
from app.services.stt_service import SpeechModelNotReady, serialize_transcript, transcribe_call
from app.services.voice_service import analyze_call
from app.extensions import db
from app.models import SpeechTranscript
from app.utils.responses import err, ok

analysis_bp = Blueprint("analysis", __name__)


def _user_or_401():
    user = current_user()
    if user is None:
        return None, err("unauthorized", "The user for this token no longer exists.", 401)
    return user, None


@analysis_bp.post("/audio/upload")
@jwt_required()
def upload_audio():
    user, failure = _user_or_401()
    if failure:
        return failure
    caller = request.form.get("caller_number") or None
    contact_saved = str(request.form.get("contact_saved", "")).lower() in {"1", "true", "yes", "on"}
    try:
        record, features = store_upload(user, request.files.get("file"), caller, contact_saved)
    except AudioValidationError as exc:
        status = 415 if exc.code in {"unsupported_format", "unsupported_pcm", "decoder_missing"} else 400
        return err(exc.code, str(exc), status)
    except ValueError as exc:
        return err("invalid_caller", str(exc), 400)
    return ok(
        {
            "call_record_id": record.id,
            "duration_seconds": record.duration_seconds,
            "sha256": record.audio_sha256,
            "features": features,
            "contact_saved": record.contact_saved,
            "caller_number": record.caller_number,
        },
        "Audio stored.",
        201,
    )


@analysis_bp.post("/voice/analyze")
@jwt_required()
def voice():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    record = owned_call(user, payload.get("call_record_id") or payload.get("audio_id"))
    if record is None:
        return err("not_found", "The uploaded audio was not found.", 404)
    try:
        data = analyze_call(user, record)
    except AudioValidationError as exc:
        return err(exc.code, str(exc), 400)
    except ModelNotReady as exc:
        return err(exc.code, str(exc), 503, {"voice_analysis_id": getattr(exc, "row_id", None)})
    return ok(data, "Voice model inference completed.")


@analysis_bp.post("/speech/transcribe")
@jwt_required()
def transcribe():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    record = owned_call(user, payload.get("call_record_id") or payload.get("audio_id"))
    if record is None:
        return err("not_found", "The uploaded audio was not found.", 404)
    try:
        data = transcribe_call(user, record)
    except SpeechModelNotReady as exc:
        return err(exc.code, str(exc), 503, {"transcript_id": getattr(exc, "row_id", None)})
    return ok(data, "Transcription completed.")


@analysis_bp.get("/speech/transcripts/<int:transcript_id>")
@jwt_required()
def transcript(transcript_id):
    user, failure = _user_or_401()
    if failure:
        return failure
    row = db.session.get(SpeechTranscript, transcript_id)
    if row is None or row.user_id != user.id:
        return err("not_found", "The transcript was not found.", 404)
    return ok(serialize_transcript(row))


@analysis_bp.post("/nlp/analyze")
@jwt_required()
def nlp():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    try:
        text, transcript_id, call_record_id = resolve_text(user, payload)
        result = analyze_text(text)
        data = save_analysis(user, result, text.strip(), transcript_id, call_record_id)
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    except LookupError as exc:
        return err("not_found", str(exc), 404)
    except NlpModelNotReady as exc:
        return err(exc.code, str(exc), 503)
    return ok(data, "NLP analysis completed.")


@analysis_bp.post("/risk/assess")
@jwt_required()
def risk():
    user, failure = _user_or_401()
    if failure:
        return failure
    payload = request.get_json(silent=True) or {}
    try:
        data = assess_stored(
            user,
            voice_id=payload.get("voice_analysis_id"),
            nlp_id=payload.get("nlp_analysis_id"),
            call_id=payload.get("call_record_id"),
            caller_number=payload.get("caller_number"),
        )
    except LookupError as exc:
        return err("not_found", str(exc), 404)
    except ValueError as exc:
        return err("validation_error", str(exc), 400)
    except Exception as exc:
        if exc.__class__.__name__ == "AudioValidationError":
            return err("invalid_caller", str(exc), 400)
        raise
    if data["category"] == "high":
        notifications = deliver(user, "high_risk_call", ["in_app", "push"], severity="high", fcm_token=payload.get("fcm_token"))
        data["notifications"] = notifications
    return ok(data, "Risk assessment completed.")
