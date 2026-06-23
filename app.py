#!/usr/bin/env python3
"""
SamAgent — MEDIATEC Agent IA (WebUI)
Lance: gunicorn -c gunicorn.conf.py app:app
Accès: http://localhost:5000
"""
import os
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_session import Session
from dotenv import load_dotenv
from datetime import timedelta
import redis

from routes.core    import core_bp
from routes.session import session_bp
from routes.sam     import sam_bp
from core.auth      import auth_bp
from core.config    import HISTORY_DIR

os.makedirs(HISTORY_DIR, exist_ok=True)

load_dotenv()

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# ── Session Redis ──────────────────────────────────────────────────────────────
app.config["SESSION_TYPE"]        = "redis"
app.config["SESSION_REDIS"]       = redis.Redis(host="127.0.0.1", port=6379, db=0)
app.config["SESSION_PERMANENT"]   = False
app.config["SESSION_USE_SIGNER"]  = True
app.config["SESSION_KEY_PREFIX"]  = "samagent:"
Session(app)

app.secret_key = bytes.fromhex(os.environ.get("FLASK_SECRET", "")) or os.urandom(32)
app.permanent_session_lifetime = timedelta(days=30)

# If no FLASK_SECRET is set, warn that sessions will reset on restart
if not os.environ.get("FLASK_SECRET"):
    import warnings
    warnings.warn("FLASK_SECRET not set in environment. Using random key — sessions invalidated on restart.")

# ── Blueprints ─────────────────────────────────────────────────────────────────
app.register_blueprint(core_bp)
app.register_blueprint(session_bp)
app.register_blueprint(sam_bp)
app.register_blueprint(auth_bp)

# ── Dev launch ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import webbrowser, threading
    port = 5000
    print(f"\n  MEDIATEC Agent IA — WebUI")
    print(f"  http://localhost:{port}\n")
    threading.Timer(1.2, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
