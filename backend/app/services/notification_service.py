import json

from app.extensions import db
from app.models import Notification, User
from app.services.fcm_service import send_push
from app.services.messages import render_message
from app.services.sms_service import SmsError, send_sms
from app.utils.security import decrypt_phone
from flask import current_app


def deliver(user, event, channels, severity="info", fcm_token=None):
    rendered = render_message(event, user.preferred_language)
    if rendered is None:
        raise ValueError("Unknown notification event.")
    if not channels:
        channels = ["in_app"]
    rows = []
    for channel in channels:
        if channel == "in_app":
            status, detail = "stored", "Stored in notification history."
        elif channel == "push":
            result = send_push(
                fcm_token,
                rendered["title"],
                rendered["body"],
                {"event": event, "severity": severity},
            )
            status, detail = result["status"], result.get("detail", "")
        elif channel == "sms":
            try:
                phone = decrypt_phone(user.phone, current_app.config.get("PHONE_FERNET_KEY", ""))
                result = send_sms(phone, rendered["body"], current_app.config["SMS_PROVIDER"])
                status, detail = result.get("status", "sent"), json.dumps(result)
            except SmsError as exc:
                status, detail = exc.code, str(exc)
        else:
            raise ValueError(f"Unsupported channel '{channel}'.")
        row = Notification(
            user_id=user.id,
            language=rendered["language"],
            event_key=event,
            title=rendered["title"],
            body=rendered["body"],
            channel=channel,
            severity=severity,
            delivery_status=status,
            delivery_detail=detail,
        )
        db.session.add(row)
        rows.append(row)
    db.session.commit()
    return [serialize_notification(row) for row in rows]


def serialize_notification(row):
    return {
        "id": row.id,
        "language": row.language,
        "event": row.event_key,
        "title": row.title,
        "body": row.body,
        "channel": row.channel,
        "severity": row.severity,
        "delivery_status": row.delivery_status,
        "delivery_detail": row.delivery_detail,
        "created_at": row.created_at.isoformat() + "Z",
    }


def list_for_user(user, limit=50):
    rows = (
        Notification.query.filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [serialize_notification(row) for row in rows]


def resolve_target(actor, user_id):
    if user_id and int(user_id) != actor.id:
        if actor.role != "admin":
            raise PermissionError("Only an admin can notify another user.")
        target = db.session.get(User, int(user_id))
        if target is None:
            raise LookupError("The target user was not found.")
        return target
    return actor
