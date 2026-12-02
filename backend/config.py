import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _abs_from_backend(value, default):
    raw = os.getenv(value, default)
    path = Path(raw)
    if not path.is_absolute():
        path = (BACKEND_DIR / path).resolve()
    return str(path)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-change-me")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES", "120")))
    JWT_TOKEN_LOCATION = ["headers"]
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///voice_fraud.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    AUTO_CREATE_TABLES = os.getenv("AUTO_CREATE_TABLES", "1") == "1"
    UPLOAD_FOLDER = str(BACKEND_DIR / "uploads")
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    DEFAULT_PHONE_COUNTRY_CODE = os.getenv("DEFAULT_PHONE_COUNTRY_CODE", "91")
    PHONE_FERNET_KEY = os.getenv("PHONE_FERNET_KEY", "")
    ADMIN_SETUP_TOKEN = os.getenv("ADMIN_SETUP_TOKEN", "")
    OTP_PEPPER = os.getenv("OTP_PEPPER", "dev-otp-pepper-change-me")
    OTP_EXPIRY_SECONDS = int(os.getenv("OTP_EXPIRY_SECONDS", "300"))
    OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
    OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN", "60"))
    OTP_RATE_LIMIT_PER_HOUR = int(os.getenv("OTP_RATE_LIMIT_PER_HOUR", "5"))
    SMS_PROVIDER = os.getenv("SMS_PROVIDER", "none").strip().lower()
    FLASK_ENV = os.getenv("FLASK_ENV", "development")
    FIREBASE_CREDENTIALS_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    VOICE_MODEL_CHECKPOINT = _abs_from_backend("VOICE_MODEL_CHECKPOINT", "../ml/checkpoints/rawnet2_simam.pt")
    NLP_MODEL_PATH = _abs_from_backend("NLP_MODEL_PATH", "../ml/checkpoints/intent_clf.joblib")
    WHISPER_MODEL = os.getenv("WHISPER_MODEL", "openai/whisper-tiny")
    WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
    RISK_WEIGHT_VOICE = float(os.getenv("RISK_WEIGHT_VOICE", "0.40"))
    RISK_WEIGHT_NLP = float(os.getenv("RISK_WEIGHT_NLP", "0.45"))
    RISK_WEIGHT_REPUTATION = float(os.getenv("RISK_WEIGHT_REPUTATION", "0.15"))
    RISK_GENUINE_WEIGHT_SHIFT = float(os.getenv("RISK_GENUINE_WEIGHT_SHIFT", "0.25"))
    RISK_SYNTHETIC_FLOOR = float(os.getenv("RISK_SYNTHETIC_FLOOR", "70"))
    RISK_NLP_FLOOR = float(os.getenv("RISK_NLP_FLOOR", "70"))
    RISK_LOW_MAX = float(os.getenv("RISK_LOW_MAX", "40"))
    RISK_MEDIUM_MAX = float(os.getenv("RISK_MEDIUM_MAX", "70"))
    CORS_ORIGINS = [item.strip() for item in os.getenv("CORS_ORIGINS", "*").split(",") if item.strip()]
    TARGET_SAMPLE_RATE = 16000
    MIN_AUDIO_SECONDS = 0.4
    MAX_AUDIO_SECONDS = 30.0
    JSON_SORT_KEYS = False


class TestConfig(Config):
    TESTING = True
    FLASK_ENV = "testing"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SMS_PROVIDER = "capture"
    OTP_PEPPER = "test-pepper"
    OTP_EXPIRY_SECONDS = 300
    OTP_MAX_ATTEMPTS = 3
    OTP_RESEND_COOLDOWN_SECONDS = 60
    OTP_RATE_LIMIT_PER_HOUR = 5
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=30)
    ADMIN_SETUP_TOKEN = "test-admin-setup"
    PHONE_FERNET_KEY = ""
    AUTO_CREATE_TABLES = False
    WHISPER_MODEL = "openai/whisper-tiny"
