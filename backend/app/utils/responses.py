from flask import jsonify


def ok(data=None, message=None, status=200):
    body = {"success": True}
    if message:
        body["message"] = message
    if data is not None:
        body["data"] = data
    return jsonify(body), status


def err(code, message, status, details=None):
    payload = {"code": code, "message": message}
    if details is not None:
        payload["details"] = details
    return jsonify({"success": False, "error": payload}), status
