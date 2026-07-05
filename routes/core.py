# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, sqlite3
from flask import Blueprint, jsonify, render_template, session, send_from_directory

from core.config import PROVIDERS, SYSTEM_PROMPTS, get_sess
from core.auth import DB_FILE

core_bp = Blueprint("core", __name__)


@core_bp.route("/sw.js")
def sw():
    return send_from_directory("static", "sw.js", mimetype="application/javascript")


@core_bp.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json", mimetype="application/manifest+json")


@core_bp.route("/")
def index():
    providers_data = {
        k: {"name": v["name"], "local": v["local"], "models": v["models"]}
        for k, v in PROVIDERS.items()
    }
    prompts_data = {
        k: [n, p] for k, (n, p) in SYSTEM_PROMPTS.items()
    }
    return render_template("index.html",
                           providers_json=providers_data,
                           prompts_json=prompts_data,
                           prompts_dict=SYSTEM_PROMPTS)


@core_bp.route("/dev")
def devspace():
    providers_data = {
        k: {"name": v["name"], "local": v["local"], "models": v["models"]}
        for k, v in PROVIDERS.items()
    }
    prompts_data = {
        k: [n, p] for k, (n, p) in SYSTEM_PROMPTS.items()
    }
    return render_template("dev.html",
                           providers_json=providers_data,
                           prompts_json=prompts_data,
                           prompts_dict=SYSTEM_PROMPTS,
                           dev_pass=os.environ.get("DEVSPACE_PASS", ""))


@core_bp.route("/marexcode")
def marexcode_docs():
    return render_template("marexcode.html")

@core_bp.route("/api/auth/check")
def auth_check():
    """Vérifie si au moins un compte vérifié existe (pour le flow de démarrage)."""
    try:
        with sqlite3.connect(DB_FILE) as conn:
            row = conn.execute("SELECT COUNT(*) FROM users WHERE verified=1").fetchone()
            has_account = row[0] > 0 if row else False
    except Exception:
        has_account = False
    return jsonify({"has_account": has_account})


@core_bp.route("/api/auth/status")
def auth_status():
    """Polling — vérifie si l'email de la session courante est vérifié."""
    email = session.get("user_email")
    if not email:
        return jsonify({"verified": False})
    try:
        with sqlite3.connect(DB_FILE) as conn:
            row = conn.execute(
                "SELECT verified FROM users WHERE email=?", (email,)
            ).fetchone()
            verified = bool(row and row[0])
    except Exception:
        verified = False
    if verified:
        session["user_authenticated"] = True
    return jsonify({"verified": verified})

@core_bp.route("/api/check_session")
def check_session():
    if session.get("user_authenticated"):
        sid = session.get("sid")
        if not sid or not get_sess(sid):
            email = session.get("user_email")
            if email:
                return jsonify({"logged_in": False, "need_login": True})
        return jsonify({"logged_in": True})
    return jsonify({"logged_in": False})

@core_bp.route("/api/prefs", methods=["GET", "POST"])
def user_prefs():
    """Préférences utilisateur persistées en Redis."""
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401

    import hashlib, redis as _redis_mod
    _r = _redis_mod.Redis(host="127.0.0.1", port=6379, db=1, decode_responses=True)
    _key = f"prefs:{hashlib.sha256(email.encode()).hexdigest()[:16]}"

    if request.method == "GET":
        raw = _r.get(_key)
        if raw:
            try: return jsonify(json.loads(raw))
            except: pass
        return jsonify({})
    else:
        data = request.get_json(silent=True) or {}
        _r.setex(_key, 86400 * 365, json.dumps(data))
        return jsonify({"saved": True})
