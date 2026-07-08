# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, sqlite3, hashlib
from flask import Blueprint, jsonify, render_template, session, send_from_directory, request
import redis as _redis_mod

from core.config import PROVIDERS, SYSTEM_PROMPTS, get_sess
from core.auth import DB_FILE

core_bp = Blueprint("core", __name__)

# ── Redis pool partagé (db → client) ──
_redis_pool = {}
def _get_redis(db: int):
    """Retourne un client Redis partagé pour le db donné."""
    if db not in _redis_pool:
        _redis_pool[db] = _redis_mod.Redis(
            host="127.0.0.1", port=6379, db=db,
            decode_responses=True,
            password=os.environ.get("REDIS_PASSWORD") or None,
        )
    return _redis_pool[db]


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


@core_bp.route("/competences")
def competences_page():
    return render_template("competences.html")


@core_bp.route("/agent-code")
def agent_code():
    return render_template("agent_code.html")


@core_bp.route("/api/agent-code/convs", methods=["GET", "POST"])
def agent_code_convs():
    """Agent Code memory — RAM + Redis, same pattern as DevSpace Coder."""
    import hashlib
    email = session.get("user_email")
    if not email:
        return jsonify({"error": "Non authentifié"}), 401
    _uid = "ac:" + hashlib.sha256(email.encode()).hexdigest()[:16]
    _db = _get_redis(2)
    _key = "agent_code_convs:" + _uid

    if request.method == "GET":
        raw = _db.get(_key)
        if raw:
            try: return jsonify(json.loads(raw))
            except: pass
        return jsonify({"conversations": {}, "active": None})
    else:
        data = request.get_json(silent=True) or {}
        convs = data.get("conversations", {})
        active = data.get("active", None)
        # Résumé si > 15 messages par conv
        for cid in list(convs.keys()):
            msgs = convs[cid].get("messages", [])
            if len(msgs) > 15:
                recent = msgs[-10:]
                summaries = [f"{'U' if m['role']=='user' else 'A'}:{str(m.get('content',''))[:80]}" for m in msgs[:-10]]
                convs[cid]["messages"] = recent
                convs[cid]["summary"] = " | ".join(summaries[-10:])
        payload = {"conversations": convs, "active": active}
        raw = json.dumps(payload)
        if len(raw) < 512 * 1024 * 1024:
            _db.setex(_key, 86400 * 30, raw)
            return jsonify({"ok": True})
        else:
            return jsonify({"ok": False, "error": "Payload trop volumineuse"})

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

    _r = _get_redis(1)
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


@core_bp.route("/api/health/fresh")
def health_fresh():
    """Endpoint santé du pipeline fraîcheur."""
    import os as _os
    from datetime import datetime as _dt

    status = {"ok": True, "timestamp": _dt.now().isoformat()}

    # Vérifier données fraîches
    fresh_base = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), ".sam")
    clean_dir = _os.path.join(fresh_base, "fresh_clean")
    raw_dir = _os.path.join(fresh_base, "fresh")

    for label, d in [("fresh_clean", clean_dir), ("fresh", raw_dir)]:
        if _os.path.isdir(d):
            articles = 0
            latest = ""
            for f in sorted(_os.listdir(d)):
                if f.endswith(".jsonl.gz") or f.endswith(".jsonl"):
                    fpath = _os.path.join(d, f)
                    size_kb = _os.path.getsize(fpath) / 1024
                    # Compter les lignes
                    try:
                        import gzip
                        opener = gzip.open if f.endswith(".gz") else open
                        with opener(fpath, "rt", encoding="utf-8") as fh:
                            lines = sum(1 for _ in fh)
                        articles += lines
                    except Exception:
                        pass
                    mtime = _dt.fromtimestamp(_os.path.getmtime(fpath)).isoformat()
                    if mtime > latest:
                        latest = mtime
            status[label] = {"articles": articles, "updated": latest}
        else:
            status[label] = None

    # Vérifier llama.cpp
    try:
        import requests as _req
        r = _req.get("http://localhost:8083/health", timeout=2)
        status["llama_cpp"] = "online" if r.status_code == 200 else "error"
    except Exception:
        status["llama_cpp"] = "offline"

    # Vérifier OpenSERP
    try:
        import requests as _req
        r = _req.get("http://localhost:7000/health", timeout=2)
        status["openserp"] = "online" if r.status_code == 200 else "error"
    except Exception:
        status["openserp"] = "offline"

    return jsonify(status)
