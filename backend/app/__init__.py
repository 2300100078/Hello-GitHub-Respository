import os
from pathlib import Path

from flask import Flask
from flask_cors import CORS
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  registers tables before create_all
from app.extensions import db, jwt
from app.routes.account_routes import account_bp
from app.routes.analysis_routes import analysis_bp
from app.routes.auth_routes import auth_bp
from app.services.otp_service import ensure_outbox
from app.utils.responses import err, ok


def create_app(config_object):
    app = Flask(__name__)
    app.config.from_object(config_object)
    database_uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if database_uri.startswith("sqlite") and ":memory:" in database_uri:
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "connect_args": {"check_same_thread": False},
            "poolclass": StaticPool,
        }
    elif database_uri.startswith("mysql"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    if app.config.get("FLASK_ENV") == "production" and app.config.get("SMS_PROVIDER") in {"capture", "log"}:
        raise RuntimeError("Refusing to start in production with a non-delivery SMS provider.")

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    CORS(app, resources={r"/api/*": {"origins": app.config.get("CORS_ORIGINS", "*")}})
    db.init_app(app)
    jwt.init_app(app)
    ensure_outbox(app)

    app.register_blueprint(auth_bp, url_prefix="/api")
    app.register_blueprint(analysis_bp, url_prefix="/api")
    app.register_blueprint(account_bp, url_prefix="/api")

    @jwt.unauthorized_loader
    def unauthorized(_reason):
        return err("unauthorized", "Authentication is required.", 401)

    @jwt.invalid_token_loader
    def invalid_token(_reason):
        return err("invalid_token", "The access token is invalid.", 401)

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return err("token_expired", "The access token has expired.", 401)

    @app.get("/api/health")
    def health():
        checkpoint = Path(app.config["VOICE_MODEL_CHECKPOINT"])
        nlp_path = Path(app.config["NLP_MODEL_PATH"])
        return ok(
            {
                "database": app.config["SQLALCHEMY_DATABASE_URI"].split(":", 1)[0],
                "voice_checkpoint": checkpoint.is_file(),
                "nlp_model": nlp_path.is_file(),
                "sms_provider": app.config["SMS_PROVIDER"],
                "firebase_configured": bool(app.config.get("FIREBASE_CREDENTIALS_PATH"))
                and os.path.isfile(app.config.get("FIREBASE_CREDENTIALS_PATH", "")),
            }
        )

    @app.errorhandler(413)
    def too_large(_exc):
        return err("file_too_large", "The upload exceeds the 25 MB limit.", 413)

    @app.errorhandler(404)
    def missing(_exc):
        return err("not_found", "That API route does not exist.", 404)

    return app
