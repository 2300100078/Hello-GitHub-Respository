import os


def send_push(token, title, body, data=None):
    credential_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    if not credential_path or not os.path.isfile(credential_path):
        return {
            "delivered": False,
            "status": "firebase_not_configured",
            "detail": "Set FIREBASE_CREDENTIALS_PATH to a Firebase service-account JSON file. The in-app notification is still stored.",
        }
    if not token:
        return {
            "delivered": False,
            "status": "missing_device_token",
            "detail": "The user has not registered a device token.",
        }
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
    except ImportError:
        return {
            "delivered": False,
            "status": "firebase_admin_missing",
            "detail": "Install firebase-admin to deliver push notifications.",
        }
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(credential_path))
    message = messaging.Message(
        notification=messaging.Notification(title=title, body=body),
        data={key: str(value) for key, value in (data or {}).items()},
        token=token,
    )
    message_id = messaging.send(message)
    return {"delivered": True, "status": "sent", "detail": message_id}
