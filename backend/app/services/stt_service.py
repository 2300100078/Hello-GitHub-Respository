import threading

import numpy as np
from flask import current_app

from app.ai.audio_io import load_audio, resample
from app.ai.language import identify_language
from app.extensions import db
from app.models import SpeechTranscript
from app.services.audio_service import absolute_audio_path

_LOCK = threading.Lock()
_WHISPER = {"key": None, "processor": None, "model": None, "error": None}


class SpeechModelNotReady(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        self.code = "stt_model_unavailable"


def reset_whisper_cache():
    with _LOCK:
        _WHISPER.update({"key": None, "processor": None, "model": None, "error": None})


def _load_whisper(model_name, device):
    key = f"{model_name}:{device}"
    with _LOCK:
        if _WHISPER["key"] == key and _WHISPER["model"] is not None:
            return _WHISPER["processor"], _WHISPER["model"]
        if _WHISPER["key"] == key and _WHISPER["error"]:
            raise SpeechModelNotReady(_WHISPER["error"])
        try:
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
        except ImportError as exc:
            message = (
                "Speech-to-text needs the transformers package and the Whisper weights. "
                "Install backend/requirements-stt.txt and allow the first run to download "
                f"{model_name}."
            )
            _WHISPER.update({"key": key, "error": message})
            raise SpeechModelNotReady(message) from exc
        try:
            processor = WhisperProcessor.from_pretrained(model_name)
            model = WhisperForConditionalGeneration.from_pretrained(model_name)
            model.to(device)
            model.eval()
        except Exception as exc:
            message = f"The Whisper model '{model_name}' could not be loaded: {exc}"
            _WHISPER.update({"key": key, "processor": None, "model": None, "error": message})
            raise SpeechModelNotReady(message) from exc
        _WHISPER.update({"key": key, "processor": processor, "model": model, "error": None})
        return processor, model


def transcribe_array(audio, sample_rate):
    model_name = current_app.config["WHISPER_MODEL"]
    device = current_app.config["WHISPER_DEVICE"]
    processor, model = _load_whisper(model_name, device)
    import torch

    resampled = resample(np.asarray(audio, dtype=np.float32), sample_rate, 16000)
    if len(resampled) > 16000 * 30:
        resampled = resampled[: 16000 * 30]
    inputs = processor(resampled, sampling_rate=16000, return_tensors="pt")
    features = inputs.input_features.to(device)
    with torch.no_grad():
        predicted = model.generate(features)
    text = processor.batch_decode(predicted, skip_special_tokens=True)[0].strip()
    language = identify_language(text)
    return {
        "text": text,
        "language": language["language"],
        "language_detection": language,
        "model_name": model_name,
    }


def transcribe_call(user, record):
    path = absolute_audio_path(record)
    if path is None or not path.is_file():
        raise SpeechModelNotReady("This call has no stored audio.")
    try:
        audio, sample_rate = load_audio(path)
        result = transcribe_array(audio, sample_rate)
    except SpeechModelNotReady as exc:
        row = SpeechTranscript(
            user_id=user.id,
            call_record_id=record.id,
            error_code=exc.code,
            error_message=str(exc),
        )
        db.session.add(row)
        db.session.commit()
        exc.row_id = row.id
        raise
    row = SpeechTranscript(
        user_id=user.id,
        call_record_id=record.id,
        language=result["language"],
        transcript=result["text"],
        model_name=result["model_name"],
    )
    db.session.add(row)
    db.session.commit()
    return serialize_transcript(row, result["language_detection"])


def serialize_transcript(row, detection=None):
    return {
        "id": row.id,
        "call_record_id": row.call_record_id,
        "language": row.language,
        "text": row.transcript,
        "model_name": row.model_name,
        "language_detection": detection,
        "error_code": row.error_code,
        "error_message": row.error_message,
        "created_at": row.created_at.isoformat() + "Z",
    }
