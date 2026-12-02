import json

from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models import CallRecord, NlpAnalysis, RiskAssessment, VoiceAnalysis


def _clip(value):
    return max(0.0, min(100.0, float(value)))


def voice_component(label, confidence):
    confidence = _clip(confidence * 100) / 100 if confidence <= 1 else _clip(confidence) / 100
    if label == "synthetic":
        return _clip(65 + 35 * confidence)
    if label == "genuine":
        return _clip(8 + 30 * (1 - confidence))
    if label == "uncertain":
        return 50.0
    raise ValueError(f"Unknown voice label '{label}'.")


def reputation_component(high_risk_count, total_count):
    if total_count <= 0:
        return 36.0, (
            "No earlier risk history exists for this number. "
            "Missing history is not evidence that the caller is genuine. "
            "Whether the number is saved in a contact list was not used as proof of trust."
        )
    ratio = high_risk_count / total_count
    score = _clip(40 + (ratio * 50) + min(high_risk_count, 8) * 4)
    return score, (
        f"This number has {high_risk_count} high-risk assessment(s) out of {total_count} stored assessment(s). "
        "Saved-contact status was not used as proof of trust."
    )


def categorize(score, low_max, medium_max):
    if score < low_max:
        return "low"
    if score < medium_max:
        return "medium"
    return "high"


def assess_signals(voice, nlp, reputation, settings):
    """Combine stored signals. `voice` and `nlp` are dicts or None. Reputation is a dict."""
    notes = []
    parts = []
    voice_weight = float(settings["voice"])
    nlp_weight = float(settings["nlp"])
    reputation_weight = float(settings["reputation"])

    if voice is None:
        notes.append("No voice-model result was available, so the score does not treat the voice as genuine or synthetic.")
    else:
        component = voice_component(voice["label"], voice["confidence"])
        note = f"Voice model label is {voice['label']} with confidence {float(voice['confidence']):.2f}, contributing {component:.1f}."
        if voice["label"] == "uncertain":
            note += " An uncertain voice output is kept neutral and is not treated as confirmed fraud."
        if voice["label"] == "genuine":
            shift = min(float(settings["genuine_shift"]), voice_weight - 0.05)
            voice_weight -= shift
            nlp_weight += shift
            note += " A genuine-sounding voice does not prove the caller is trustworthy, so more weight stays on the conversation score."
        notes.append(note)
        parts.append(("voice", component, voice_weight))

    if nlp is None:
        notes.append("No NLP conversation result was available.")
    else:
        component = _clip(nlp["risk_score"])
        notes.append(
            f"NLP risk score is {component:.1f}. Suspicious intent is {'present' if nlp.get('suspicious_intent') else 'not present'}."
        )
        parts.append(("nlp", component, nlp_weight))

    if reputation is None:
        notes.append("Caller reputation was not available because no caller number was supplied.")
    else:
        component, reputation_note = reputation_component(reputation["high_risk_count"], reputation["total_count"])
        notes.append(reputation_note)
        parts.append(("reputation", component, reputation_weight))

    if not parts:
        raise ValueError("At least one of voice analysis, NLP analysis, or caller number is required.")

    weight_total = sum(weight for _name, _component, weight in parts)
    score = sum(component * weight for _name, component, weight in parts) / weight_total
    floors = []
    if voice and voice["label"] == "synthetic" and float(voice["confidence"]) >= 0.8:
        floor = float(settings["synthetic_floor"])
        if score < floor:
            score = floor
            floors.append("synthetic_voice")
            notes.append(
                f"High-confidence synthetic voice raises the result to at least {floor:.0f}. "
                "That floor does not identify which scam script was used."
            )
    if nlp and float(nlp["risk_score"]) >= float(settings["nlp_floor"]):
        floor = min(100.0, float(nlp["risk_score"]) * 0.9)
        if score < floor:
            score = floor
            floors.append("nlp")
            notes.append(
                "The conversation score kept a floor because a natural voice, a saved number, or missing audio does not clear a high-risk request."
            )
    if voice and voice["label"] == "uncertain":
        notes.append("Uncertain model output was not converted into a fraud finding.")
    score = round(_clip(score), 2)
    category = categorize(score, float(settings["low_max"]), float(settings["medium_max"]))
    notes.append(f"Combined score is {score:.1f}, category {category}. A low category is not a verification that the caller is genuine.")
    return {
        "score": score,
        "category": category,
        "explanation": notes,
        "signals": {
            "parts": [{"name": name, "component": round(component, 2), "weight": round(weight, 4)} for name, component, weight in parts],
            "floors": floors,
            "contact_saved_ignored": True,
        },
    }


def settings_from_app():
    return {
        "voice": current_app.config["RISK_WEIGHT_VOICE"],
        "nlp": current_app.config["RISK_WEIGHT_NLP"],
        "reputation": current_app.config["RISK_WEIGHT_REPUTATION"],
        "genuine_shift": current_app.config["RISK_GENUINE_WEIGHT_SHIFT"],
        "synthetic_floor": current_app.config["RISK_SYNTHETIC_FLOOR"],
        "nlp_floor": current_app.config["RISK_NLP_FLOOR"],
        "low_max": current_app.config["RISK_LOW_MAX"],
        "medium_max": current_app.config["RISK_MEDIUM_MAX"],
    }


def caller_reputation(caller_number, exclude_id=None):
    if not caller_number:
        return None
    query = db.session.query(RiskAssessment.category, func.count(RiskAssessment.id)).join(
        CallRecord, CallRecord.id == RiskAssessment.call_record_id
    ).filter(CallRecord.caller_number == caller_number)
    if exclude_id is not None:
        query = query.filter(RiskAssessment.id != exclude_id)
    rows = query.group_by(RiskAssessment.category).all()
    total = sum(count for _category, count in rows)
    high = sum(count for category, count in rows if category == "high")
    return {"high_risk_count": int(high), "total_count": int(total)}


def assess_stored(user, voice_id=None, nlp_id=None, call_id=None, caller_number=None):
    voice_row = None
    nlp_row = None
    call = None
    voice_payload = None
    nlp_payload = None
    if voice_id:
        voice_row = db.session.get(VoiceAnalysis, int(voice_id))
        if voice_row is None or voice_row.user_id != user.id:
            raise LookupError("The voice analysis was not found.")
        if voice_row.label:
            voice_payload = {"label": voice_row.label, "confidence": voice_row.confidence or 0}
        call_id = call_id or voice_row.call_record_id
    if nlp_id:
        nlp_row = db.session.get(NlpAnalysis, int(nlp_id))
        if nlp_row is None or nlp_row.user_id != user.id:
            raise LookupError("The NLP analysis was not found.")
        nlp_payload = {"risk_score": nlp_row.risk_score, "suspicious_intent": nlp_row.suspicious_intent}
        call_id = call_id or nlp_row.call_record_id
    if call_id:
        call = db.session.get(CallRecord, int(call_id))
        if call is None or call.user_id != user.id:
            raise LookupError("The call record was not found.")
        caller_number = caller_number or call.caller_number
    reputation = caller_reputation(caller_number)
    result = assess_signals(voice_payload, nlp_payload, reputation, settings_from_app())
    if call and call.contact_saved:
        result["explanation"].insert(
            0,
            "This number was marked as a saved contact. That flag did not reduce the score.",
        )
    row = RiskAssessment(
        user_id=user.id,
        call_record_id=call.id if call else None,
        voice_analysis_id=voice_row.id if voice_row else None,
        nlp_analysis_id=nlp_row.id if nlp_row else None,
        score=result["score"],
        category=result["category"],
        explanation=json.dumps(result["explanation"]),
        signals=json.dumps(result["signals"]),
    )
    db.session.add(row)
    db.session.commit()
    return serialize_risk(row)


def serialize_risk(row):
    return {
        "id": row.id,
        "call_record_id": row.call_record_id,
        "voice_analysis_id": row.voice_analysis_id,
        "nlp_analysis_id": row.nlp_analysis_id,
        "score": row.score,
        "category": row.category,
        "explanation": json.loads(row.explanation),
        "signals": json.loads(row.signals),
        "created_at": row.created_at.isoformat() + "Z",
    }
