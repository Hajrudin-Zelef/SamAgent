# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

#!/usr/bin/env python3
"""
SamAgent — MEDIATEC Agent IA (WebUI)
Lance: gunicorn app:app
Accès: http://localhost:5000
"""
import os
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_session import Session
from flask_compress import Compress
from datetime import timedelta
import redis

from routes.core    import core_bp
from routes.session import session_bp
from routes.sam     import sam_bp
from routes.convs   import convs_bp
from routes.dev     import dev_bp, sock
from core.auth      import auth_bp
from core.config    import HISTORY_DIR

os.makedirs(HISTORY_DIR, exist_ok=True)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# ── Jinja2 bytecode cache (évite de re-parser les templates) ────────────────
_jinja_cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".sam", "jinja_cache")
os.makedirs(_jinja_cache, exist_ok=True)
try:
    from jinja2 import FileSystemBytecodeCache
    app.jinja_env.bytecode_cache = FileSystemBytecodeCache(_jinja_cache)
except Exception:
    pass

# ── Compression Gzip ───────────────────────────────────────────────────────────
Compress(app)
app.config["COMPRESS_MIN_SIZE"] = 500
app.config["COMPRESS_LEVEL"] = 6

# ── Session Redis ──────────────────────────────────────────────────────────────
_redis_pass = os.environ.get("REDIS_PASSWORD") or None
app.config["SESSION_TYPE"]        = "redis"
app.config["SESSION_REDIS"]       = redis.Redis(host="127.0.0.1", port=6379, db=0, password=_redis_pass)
app.config["SESSION_PERMANENT"]   = True
app.config["SESSION_USE_SIGNER"]  = True
app.config["SESSION_KEY_PREFIX"]  = "samagent:"
app.config["SESSION_COOKIE_SAMESITE"] = "Strict"
app.config["SESSION_COOKIE_HTTPONLY"] = True
Session(app)

try:
    raw = os.environ.get("FLASK_SECRET", "")
    app.secret_key = bytes.fromhex(raw) if raw else os.urandom(32)
except (ValueError, TypeError):
    app.secret_key = os.urandom(32)
from core.config import init_sess_encryption
init_sess_encryption(app.secret_key)
from core.crypto_utils import init_conv_encryption
init_conv_encryption(app.secret_key)
app.permanent_session_lifetime = timedelta(days=30)

# If no FLASK_SECRET is set, warn that sessions will reset on restart
if not os.environ.get("FLASK_SECRET"):
    import warnings
    warnings.warn("FLASK_SECRET not set in environment. Using random key — sessions invalidated on restart.")

# ── Blueprints ─────────────────────────────────────────────────────────────────
app.register_blueprint(core_bp)
app.register_blueprint(session_bp)
app.register_blueprint(sam_bp)
app.register_blueprint(convs_bp)
app.register_blueprint(dev_bp)
sock.init_app(app)
app.register_blueprint(auth_bp)

# ── CSRF protection (Content-Type check) ────────────────────────────────────
@app.before_request
def csrf_protect_json():
    """Bloque requêtes POST/PUT/DELETE sans Content-Type application/json.
    Protège contre CSRF par formulaire HTML (qui ne peut pas envoyer de JSON).
    Exceptions: /api/upload (multipart)."""
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        if request.path == "/api/upload":
            return
        ct = (request.content_type or "").lower()
        if "application/json" not in ct:
            return jsonify({"error": "CSRF protection: JSON requis"}), 403

# ── Cache statique (1 an, fingerprint par ?v= dans le HTML) ───────────────────
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 31536000
@app.after_request
def add_response_headers(resp):
    if resp.status_code == 200 and resp.content_type and resp.content_type.startswith("text/html"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    elif resp.status_code == 200:
        resp.headers["X-Robots-Tag"] = "noindex"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp

# ── Dev launch ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import webbrowser, threading
    port = 5000
    print(f"\n  MEDIATEC Agent IA — WebUI")
    print(f"  http://localhost:{port}\n")
    threading.Timer(1.2, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
