import uuid
from pathlib import Path

from flask import current_app

from app.ai.audio_io import AudioValidationError, extract_features, file_sha256, load_audio
from app.extensions import db
from app.models import CallRecord
from app.utils.security import normalize_phone
from app.utils.validators import validate_caller


def store_upload(user, storage, caller_number=None, contact_saved=False, source="upload"):
    if storage is None or not storage.filename:
        raise AudioValidationError("Choose an audio file.", "missing_file")
    suffix = Path(storage.filename).suffix.lower()
    if suffix not in {".wav", ".flac", ".ogg", ".mp3"}:
        raise AudioValidationError("Upload a WAV, FLAC, or OGG file.", "unsupported_format")
    caller_error = validate_caller(caller_number)
    if caller_error:
        raise AudioValidationError(caller_error, "invalid_caller")
    normalized_caller = None
    if caller_number:
        normalized_caller = normalize_phone(caller_number, current_app.config["DEFAULT_PHONE_COUNTRY_CODE"])
    folder = Path(current_app.config["UPLOAD_FOLDER"]) / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{suffix}"
    path = folder / filename
    storage.save(path)
    try:
        audio, sample_rate = load_audio(path)
        features = extract_features(audio, sample_rate)
    except AudioValidationError:
        path.unlink(missing_ok=True)
        raise
    duration = features["duration_seconds"]
    if duration < current_app.config["MIN_AUDIO_SECONDS"]:
        path.unlink(missing_ok=True)
        raise AudioValidationError("The recording is too short to analyze.", "too_short")
    if duration > current_app.config["MAX_AUDIO_SECONDS"]:
        path.unlink(missing_ok=True)
        raise AudioValidationError("The recording is longer than 30 seconds.", "too_long")
    record = CallRecord(
        user_id=user.id,
        caller_number=normalized_caller,
        contact_saved=bool(contact_saved),
        source=source,
        audio_relpath=str(path.relative_to(Path(current_app.config["UPLOAD_FOLDER"]))).replace("\\", "/"),
        audio_sha256=file_sha256(path),
        audio_mime=storage.mimetype or "application/octet-stream",
        duration_seconds=duration,
    )
    db.session.add(record)
    db.session.commit()
    return record, features


def absolute_audio_path(record):
    if not record.audio_relpath:
        return None
    return Path(current_app.config["UPLOAD_FOLDER"]) / record.audio_relpath


def owned_call(user, call_id):
    record = db.session.get(CallRecord, call_id)
    if record is None or record.user_id != user.id:
        return None
    return record
