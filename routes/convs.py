# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, threading
from flask import Blueprint, request, jsonify, session
from core.config import email_to_conv_path

convs_bp = Blueprint("convs", __name__)
CONVS_LOCK = threading.Lock()


@convs_bp.route("/api/convs", methods=["GET"])
def api_convs_get():
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401
    path = email_to_conv_path(email)
    with CONVS_LOCK:
        try:
            with open(path, "r") as f:
                data = json.load(f)
            convs = data.get("conversations", {})
        except (FileNotFoundError, json.JSONDecodeError):
            convs = {}
    return jsonify({"conversations": convs})


@convs_bp.route("/api/convs/save", methods=["POST"])
def api_convs_save():
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401
    body = request.json or {}
    convs = body.get("conversations", {})
    path = email_to_conv_path(email)
    tmp = path + ".tmp"
    with CONVS_LOCK:
        with open(tmp, "w") as f:
            json.dump({"conversations": convs}, f, ensure_ascii=False)
        os.replace(tmp, path)
    return jsonify({"ok": True})
