from datetime import datetime

from app.extensions import db


def utcnow():
    return datetime.utcnow()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(255), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    preferred_language = db.Column(db.String(8), nullable=False, default="en")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    admin_profile = db.relationship("AdminUser", back_populates="user", uselist=False)
    language_preference = db.relationship("LanguagePreference", back_populates="user", uselist=False)


class AdminUser(db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    user = db.relationship("User", back_populates="admin_profile")


class LanguagePreference(db.Model):
    __tablename__ = "language_preferences"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    language_code = db.Column(db.String(8), nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    user = db.relationship("User", back_populates="language_preference")


class CallRecord(db.Model):
    __tablename__ = "call_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    caller_number = db.Column(db.String(32), nullable=True, index=True)
    contact_saved = db.Column(db.Boolean, nullable=False, default=False)
    source = db.Column(db.String(32), nullable=False)
    audio_relpath = db.Column(db.String(255), nullable=True)
    audio_sha256 = db.Column(db.String(64), nullable=True)
    audio_mime = db.Column(db.String(64), nullable=True)
    duration_seconds = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    user = db.relationship("User", backref=db.backref("call_records", lazy=True))


class VoiceAnalysis(db.Model):
    __tablename__ = "voice_analysis"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    call_record_id = db.Column(db.Integer, db.ForeignKey("call_records.id", ondelete="SET NULL"), nullable=True)
    label = db.Column(db.String(20), nullable=True)
    confidence = db.Column(db.Float, nullable=True)
    probabilities = db.Column(db.Text, nullable=True)
    features = db.Column(db.Text, nullable=True)
    model_version = db.Column(db.String(80), nullable=True)
    dataset_name = db.Column(db.String(160), nullable=True)
    error_code = db.Column(db.String(64), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class SpeechTranscript(db.Model):
    __tablename__ = "speech_transcripts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    call_record_id = db.Column(db.Integer, db.ForeignKey("call_records.id", ondelete="SET NULL"), nullable=True)
    language = db.Column(db.String(16), nullable=True)
    transcript = db.Column(db.Text, nullable=True)
    model_name = db.Column(db.String(80), nullable=True)
    error_code = db.Column(db.String(64), nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class NlpAnalysis(db.Model):
    __tablename__ = "nlp_analysis"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    transcript_id = db.Column(db.Integer, db.ForeignKey("speech_transcripts.id", ondelete="SET NULL"), nullable=True)
    call_record_id = db.Column(db.Integer, db.ForeignKey("call_records.id", ondelete="SET NULL"), nullable=True)
    source_text = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(16), nullable=True)
    suspicious_intent = db.Column(db.Boolean, nullable=False)
    detected_requests = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    risk_score = db.Column(db.Float, nullable=False)
    confidence = db.Column(db.Float, nullable=False)
    model_name = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class RiskAssessment(db.Model):
    __tablename__ = "risk_assessments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    call_record_id = db.Column(db.Integer, db.ForeignKey("call_records.id", ondelete="SET NULL"), nullable=True)
    voice_analysis_id = db.Column(db.Integer, db.ForeignKey("voice_analysis.id", ondelete="SET NULL"), nullable=True)
    nlp_analysis_id = db.Column(db.Integer, db.ForeignKey("nlp_analysis.id", ondelete="SET NULL"), nullable=True)
    score = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(16), nullable=False, index=True)
    explanation = db.Column(db.Text, nullable=False)
    signals = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class OtpVerification(db.Model):
    __tablename__ = "otp_verifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    phone = db.Column(db.String(255), nullable=False, index=True)
    purpose = db.Column(db.String(64), nullable=False)
    code_hash = db.Column(db.String(64), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False)
    consumed = db.Column(db.Boolean, nullable=False, default=False)
    delivery_status = db.Column(db.String(32), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    language = db.Column(db.String(8), nullable=False)
    event_key = db.Column(db.String(64), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    channel = db.Column(db.String(32), nullable=False)
    severity = db.Column(db.String(16), nullable=False)
    delivery_status = db.Column(db.String(64), nullable=False)
    delivery_detail = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
