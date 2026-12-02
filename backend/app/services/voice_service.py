import json

from flask import current_app

from app.ai.audio_io import AudioValidationError, extract_features, load_audio
from app.ai.inference import ModelNotReady, predict_waveform
from app.extensions import db
from app.models import VoiceAnalysis
from app.services.audio_service import absolute_audio_path


def analyze_call(user, record):
    path = absolute_audio_path(record)
    if path is None or not path.is_file():
        raise AudioValidationError("This call has no stored audio.", "missing_audio")
    try:
        audio, sample_rate = load_audio(path)
        features = extract_features(audio, sample_rate)
        prediction = predict_waveform(audio, sample_rate, current_app.config["VOICE_MODEL_CHECKPOINT"])
    except ModelNotReady as exc:
        row = VoiceAnalysis(
            user_id=user.id,
            call_record_id=record.id,
            error_code=exc.code,
            error_message=str(exc),
        )
        db.session.add(row)
        db.session.commit()
        exc.row_id = row.id
        raise
    row = VoiceAnalysis(
        user_id=user.id,
        call_record_id=record.id,
        label=prediction["label"],
        confidence=prediction["confidence"],
        probabilities=json.dumps(prediction["probabilities"]),
        features=json.dumps(features),
        model_version=prediction["model_version"],
        dataset_name=prediction["dataset"],
    )
    db.session.add(row)
    db.session.commit()
    return serialize_voice(row, prediction.get("dataset_note", ""))


def serialize_voice(row, dataset_note=""):
    return {
        "id": row.id,
        "call_record_id": row.call_record_id,
        "label": row.label,
        "confidence": row.confidence,
        "probabilities": json.loads(row.probabilities) if row.probabilities else None,
        "features": json.loads(row.features) if row.features else None,
        "model_version": row.model_version,
        "dataset": row.dataset_name,
        "dataset_note": dataset_note,
        "error_code": row.error_code,
        "error_message": row.error_message,
        "created_at": row.created_at.isoformat() + "Z",
    }
