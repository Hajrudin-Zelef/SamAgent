# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, threading, logging
from flask import Blueprint, request, jsonify, session
from core.config import email_to_conv_path
from core.crypto_utils import encrypt_file_data, decrypt_file_data

convs_bp = Blueprint("convs", __name__)
CONVS_LOCK = threading.Lock()
_MAX_SIZE = 20 * 1024 * 1024        # 20 Mo max
_TRIGGER_SIZE = int(_MAX_SIZE * 0.6)  # 12 Mo = seuil compression

_log = logging.getLogger("convs")

def _load_convs(path):
    """Load conversations with automatic migration from plaintext."""
    enc_path = path + ".enc"
    # Try encrypted first
    if os.path.exists(enc_path):
        try:
            with open(enc_path, "rb") as f:
                return decrypt_file_data(f.read()).get("conversations", {})
        except (json.JSONDecodeError, OSError, ValueError) as e:
            _log.warning("Décryptage conversations échoué pour %s: %s", path, e)
    # Try plaintext (migration)
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                data = json.load(f)
            convs = data.get("conversations", {})
            # Migrate to encrypted
            _save_convs(path, convs)
            try: os.remove(path)
            except OSError: pass
            return convs
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    return {}

def _save_convs(path, convs):
    """Save conversations encrypted."""
    enc_path = path + ".enc"
    tmp = enc_path + ".tmp"
    data = {"conversations": convs}
    with open(tmp, "wb") as f:
        f.write(encrypt_file_data(data))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, enc_path)

def _compress(convs):
    """Compresse les conversations si taille > 60% du quota."""
    for cid in list(convs.keys()):
        conv = convs[cid]
        msgs = conv.get("messages", [])
        if not msgs:
            # Purge les conversations vides
            del convs[cid]
            continue
        # Tronquer chaque message à 500 caractères max
        for m in msgs:
            if isinstance(m.get("content"), str) and len(m["content"]) > 500:
                m["content"] = m["content"][:500] + "…"
        # Garder max 15 derniers messages par conversation
        if len(msgs) > 15:
            conv["messages"] = msgs[-15:]
    # Garder max 30 conversations
    keys = sorted(convs.keys(), reverse=True)[:30]
    for k in list(convs.keys()):
        if k not in keys:
            del convs[k]
    return convs

def _check_size(convs, path):
    """Vérifie la taille et compress si nécessaire."""
    raw = json.dumps({"conversations": convs}, ensure_ascii=False).encode()
    if len(raw) > _TRIGGER_SIZE:
        convs = _compress(convs)
    return convs


@convs_bp.route("/api/convs", methods=["GET"])
def api_convs_get():
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401
    path = email_to_conv_path(email)
    with CONVS_LOCK:
        convs = _load_convs(path)
    return jsonify({"conversations": convs})


@convs_bp.route("/api/convs/save", methods=["POST"])
def api_convs_save():
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401
    body = request.json or {}
    convs = body.get("conversations", {})
    path = email_to_conv_path(email)

    convs = _check_size(convs, path)

    with CONVS_LOCK:
        _save_convs(path, convs)
    return jsonify({"ok": True})
