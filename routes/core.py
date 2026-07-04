# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import json, sqlite3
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
                           prompts_dict=SYSTEM_PROMPTS)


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
