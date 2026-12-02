import json
import threading

import numpy as np
from flask import current_app

from app.ai.language import identify_language
from app.extensions import db
from app.models import NlpAnalysis, SpeechTranscript

_LOCK = threading.Lock()
_CACHE = {"path": None, "bundle": None}

LABEL_NAMES = {
    "otp_request": "OTP request",
    "upi_pin_request": "UPI PIN request",
    "banking_info_request": "banking information request",
    "password_request": "password request",
    "fake_kyc_request": "fake KYC request",
    "impersonation": "impersonation",
    "urgent_money_transfer": "urgent money transfer",
    "threat": "threat or intimidation",
    "account_suspension": "account suspension pressure",
    "social_engineering": "social engineering",
}


class NlpModelNotReady(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        self.code = "nlp_model_unavailable"


def reset_nlp_cache():
    with _LOCK:
        _CACHE["path"] = None
        _CACHE["bundle"] = None


def load_bundle(path):
    with _LOCK:
        if _CACHE["path"] == str(path) and _CACHE["bundle"] is not None:
            return _CACHE["bundle"]
        try:
            import joblib
        except ImportError as exc:
            raise NlpModelNotReady("joblib is required to load the NLP classifier.") from exc
        try:
            bundle = joblib.load(path)
        except FileNotFoundError as exc:
            raise NlpModelNotReady(
                f"No NLP classifier was found at {path}. Run ml/training/train_intent.py."
            ) from exc
        except Exception as exc:
            raise NlpModelNotReady(f"The NLP classifier could not be loaded: {exc}") from exc
        _CACHE["path"] = str(path)
        _CACHE["bundle"] = bundle
        return bundle


def _top_features(vectorizer, classifier, text, limit=6):
    matrix = vectorizer.transform([text])
    if matrix.nnz == 0:
        return []
    weights = classifier.coef_[0]
    contributed = matrix.multiply(weights)
    pairs = []
    coo = contributed.tocoo()
    for index, value in zip(coo.col, coo.data):
        pairs.append((float(value), vectorizer.get_feature_names_out()[index]))
    pairs.sort(key=lambda item: abs(item[0]), reverse=True)
    return [{"feature": feature, "weight": round(weight, 4)} for weight, feature in pairs[:limit]]


def analyze_text(text):
    cleaned = (text or "").strip()
    if len(cleaned) < 2:
        raise ValueError("Enter at least two characters of conversation text.")
    if len(cleaned) > 8000:
        raise ValueError("The conversation text exceeds 8000 characters.")
    bundle = load_bundle(current_app.config["NLP_MODEL_PATH"])
    vectorizer = bundle["vectorizer"]
    intent_model = bundle["intent_model"]
    label_model = bundle["label_model"]
    labels = bundle["labels"]
    matrix = vectorizer.transform([cleaned])
    suspicious_probability = float(intent_model.predict_proba(matrix)[0, 1])
    raw_labels = label_model.predict_proba(matrix)
    if isinstance(raw_labels, list):
        label_values = [float(np.asarray(item)[0, -1]) for item in raw_labels]
    else:
        raw_labels = np.asarray(raw_labels)
        if raw_labels.ndim == 2 and raw_labels.shape[1] == len(labels):
            label_values = [float(value) for value in raw_labels[0]]
        else:
            label_values = [float(raw_labels.ravel()[index]) for index in range(len(labels))]
    detected = []
    label_scores = {}
    for name, score in zip(labels, label_values):
        label_scores[name] = round(score, 4)
        if score >= 0.5:
            detected.append(name)
    suspicious = suspicious_probability >= 0.5
    risk = min(100.0, suspicious_probability * 100.0 + (5.0 * len(detected) if suspicious else 0.0))
    confidence = max(suspicious_probability, 1.0 - suspicious_probability)
    features = _top_features(vectorizer, intent_model, cleaned)
    language = identify_language(cleaned)
    if suspicious:
        names = ", ".join(LABEL_NAMES.get(item, item) for item in detected) or "a suspicious pattern"
        feature_text = ", ".join(item["feature"] for item in features[:4]) or "the overall character pattern"
        explanation = (
            f"The classifier scored this conversation as suspicious with probability {suspicious_probability:.2f}. "
            f"Detected sensitive patterns: {names}. "
            f"The strongest weighted character patterns were: {feature_text}. "
            "This is a model score, not a determination that a crime occurred."
        )
    else:
        feature_text = ", ".join(item["feature"] for item in features[:4]) or "no strong fraud pattern"
        explanation = (
            f"The classifier scored this conversation as not suspicious with probability {1 - suspicious_probability:.2f}. "
            f"Influential patterns included: {feature_text}. "
            "A low score does not prove the caller is genuine."
        )
    return {
        "suspicious_intent": suspicious,
        "detected_requests": detected,
        "label_scores": label_scores,
        "explanation": explanation,
        "risk_score": round(risk, 2),
        "confidence": round(confidence, 4),
        "language": language["language"],
        "language_detection": language,
        "top_features": features,
        "model_name": bundle.get("model_name", "tfidf-logreg"),
    }


def save_analysis(user, result, source_text, transcript_id=None, call_record_id=None):
    row = NlpAnalysis(
        user_id=user.id,
        transcript_id=transcript_id,
        call_record_id=call_record_id,
        source_text=source_text,
        language=result["language"],
        suspicious_intent=result["suspicious_intent"],
        detected_requests=json.dumps({"requests": result["detected_requests"], "scores": result["label_scores"]}),
        explanation=result["explanation"],
        risk_score=result["risk_score"],
        confidence=result["confidence"],
        model_name=result["model_name"],
    )
    db.session.add(row)
    db.session.commit()
    return serialize_nlp(row, result)


def serialize_nlp(row, extra=None):
    payload = json.loads(row.detected_requests)
    data = {
        "id": row.id,
        "transcript_id": row.transcript_id,
        "call_record_id": row.call_record_id,
        "language": row.language,
        "suspicious_intent": row.suspicious_intent,
        "detected_requests": payload.get("requests", []),
        "label_scores": payload.get("scores", {}),
        "explanation": row.explanation,
        "risk_score": row.risk_score,
        "confidence": row.confidence,
        "model_name": row.model_name,
        "created_at": row.created_at.isoformat() + "Z",
    }
    if extra:
        data["top_features"] = extra.get("top_features", [])
        data["language_detection"] = extra.get("language_detection")
    return data


def resolve_text(user, payload):
    transcript_id = payload.get("transcript_id")
    if transcript_id:
        row = db.session.get(SpeechTranscript, int(transcript_id))
        if row is None or row.user_id != user.id or not row.transcript:
            raise LookupError("The transcript was not found.")
        return row.transcript, row.id, row.call_record_id
    return payload.get("text"), None, payload.get("call_record_id")
