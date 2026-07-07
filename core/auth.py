# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

#!/usr/bin/env python3
"""
AUTH — MEDIATEC Agent IA
Gestion comptes utilisateurs : inscription, vérification email, login.
"""
import os, sqlite3, hashlib, hmac, secrets, smtplib, threading
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from flask import Blueprint, request, jsonify, session

from core.config import BASE_DIR, SECRETS_FILE, get_sess, set_sess
from core.crypto_utils import load_secrets
import uuid

def _utcnow():
    """Naive UTC datetime (backward-compatible with existing DB records)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

# ── Vault crypto helpers ─────────────────────────────────────────────────────

import hashlib as _hl

def _derive_key_email(email_password: str, salt: bytes) -> bytes:
    return _hl.pbkdf2_hmac("sha256", email_password.encode(), salt, 400_000, dklen=32)

def _xor_crypt(data: bytes, key: bytes) -> bytes:
    out = bytearray()
    for i, b in enumerate(data):
        out.append(b ^ key[i % len(key)])
    return bytes(out)

def encrypt_vault_pwd(vault_pwd: str, email_pwd: str):
    salt = os.urandom(16)
    key  = _derive_key_email(email_pwd, salt)
    enc  = _xor_crypt(vault_pwd.encode(), key)
    return enc, salt

def decrypt_vault_pwd(enc: bytes, email_pwd: str, salt: bytes) -> str:
    key = _derive_key_email(email_pwd, salt)
    return _xor_crypt(enc, key).decode()

# ── Config ───────────────────────────────────────────────────────────────────

DB_FILE      = os.path.join(BASE_DIR, "users.db")
TOKEN_EXPIRY = 24  # heures

auth_bp = Blueprint("auth", __name__)
_db_lock = threading.Lock()

# ── Rate limiter (Redis, 10 req/min par IP) ─────────────────
import redis as _redis_rate
_redis_rate_client = _redis_rate.Redis(host="127.0.0.1", port=6379, db=3, decode_responses=True, password=os.environ.get("REDIS_PASSWORD") or None)

def _rate_limit(key_prefix, max_req=10, window=60):
    from functools import wraps
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            try:
                ip = request.remote_addr or "unknown"
                key = f"ratelimit:{key_prefix}:{ip}"
                pipe = _redis_rate_client.pipeline()
                pipe.incr(key)
                pipe.expire(key, window)
                count, _ = pipe.execute()
                if count > max_req:
                    return jsonify({"ok": False, "error": "Trop de requêtes. Réessayez dans une minute."}), 429
            except Exception:
                pass
            return f(*args, **kwargs)
        return wrapper
    return decorator

# ── DB ───────────────────────────────────────────────────────────────────────

def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA mmap_size=67108864")
        conn.execute("PRAGMA cache_size=-8000")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                email               TEXT    UNIQUE NOT NULL,
                password_hash       TEXT    NOT NULL,
                verified            INTEGER NOT NULL DEFAULT 0,
                verify_token        TEXT,
                token_expiry        TEXT,
                encrypted_vault_pwd BLOB   DEFAULT NULL,
                vault_salt          BLOB   DEFAULT NULL,
                created_at          TEXT    NOT NULL
            )
        """)
        conn.commit()


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}:{h.hex()}"


def _check_password(password: str, stored: str) -> bool:
    try:
        salt, h = stored.split(":", 1)
        h2 = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
        return hmac.compare_digest(h, h2.hex())
    except Exception:
        return False


def get_user_by_email(email: str):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None


def create_user(email: str, password: str, vault_pwd: str = "") -> str:
    """Crée user non vérifié, retourne le token de vérification."""
    token   = secrets.token_urlsafe(32)
    expiry  = (_utcnow() + timedelta(hours=TOKEN_EXPIRY)).isoformat()
    pw_hash = _hash_password(password)
    enc_v, salt_v = encrypt_vault_pwd(vault_pwd, password) if vault_pwd else (b"", b"")
    with _db_lock:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("""
                INSERT INTO users (email, password_hash, verified, verify_token, token_expiry, created_at, encrypted_vault_pwd, vault_salt)
                VALUES (?, ?, 0, ?, ?, ?, ?, ?)
            """, (email, pw_hash, token, expiry, _utcnow().isoformat(), enc_v, salt_v))
            conn.commit()
    return token


def verify_user_token(token: str) -> bool:
    """Marque user comme vérifié si token valide et non expiré."""
    with _db_lock:
        with sqlite3.connect(DB_FILE) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM users WHERE verify_token = ?", (token,)
            ).fetchone()
            if not row:
                return False
            if _utcnow() > datetime.fromisoformat(row["token_expiry"]):
                return False
            conn.execute("""
                UPDATE users SET verified = 1, verify_token = NULL, token_expiry = NULL
                WHERE verify_token = ?
            """, (token,))
            conn.commit()
            return True


# ── Mail ─────────────────────────────────────────────────────────────────────

def _get_gmail_config(sid: str):
    """Récupère config Gmail depuis le coffre de la session."""
    sess = get_sess(sid)
    if not sess:
        return None, None
    gmail = sess.get("secrets", {}).get("gmail", {})
    return gmail.get("email"), gmail.get("password")


def send_verification_email(sid: str, to_email: str, token: str, base_url: str) -> tuple:
    gmail_email, gmail_pwd = _get_gmail_config(sid)
    if not gmail_email or not gmail_pwd:
        return False, "Gmail non configuré dans le coffre. Lance setup_gmail.py d'abord."

    verify_url = f"{base_url}/api/auth/verify?token={token}"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "MEDIATEC Agent IA — Vérification de votre compte"
    msg["From"]    = f"MEDIATEC Agent IA <{gmail_email}>"
    msg["To"]      = to_email

    text = f"""Bonjour,

Cliquez sur ce lien pour vérifier votre compte MEDIATEC Agent IA :

{verify_url}

Ce lien expire dans {TOKEN_EXPIRY} heures.

Si vous n'avez pas créé de compte, ignorez cet email.

— MEDIATEC Agent IA
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e0e0e0;padding:30px;">
  <div style="max-width:520px;margin:auto;background:#111;border:1px solid #76b900;border-radius:8px;padding:32px;">
    <div style="text-align:center;margin-bottom:24px;">
      <span style="color:#76b900;font-size:22px;font-weight:bold;">MEDIATEC</span>
      <span style="color:#fff;font-size:22px;font-weight:bold;"> Agent IA</span>
    </div>
    <h2 style="color:#76b900;margin-bottom:8px;">Vérification de compte</h2>
    <p>Cliquez sur le bouton ci-dessous pour vérifier votre adresse email et activer votre compte.</p>
    <div style="text-align:center;margin:32px 0;">
      <a href="{verify_url}"
         style="background:#76b900;color:#000;padding:14px 32px;border-radius:5px;
                text-decoration:none;font-weight:bold;font-size:16px;">
        ✓ Vérifier mon compte
      </a>
    </div>
    <p style="color:#888;font-size:13px;">
      Ce lien expire dans <strong style="color:#76b900;">{TOKEN_EXPIRY} heures</strong>.<br>
      Si vous n'avez pas créé de compte, ignorez cet email.
    </p>
    <hr style="border-color:#222;margin-top:24px;">
    <p style="color:#555;font-size:12px;text-align:center;">MEDIATEC — Abidjan, Côte d'Ivoire</p>
  </div>
</body>
</html>
"""

    msg.attach(MIMEText(text, "plain"))
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as srv:
            srv.login(gmail_email, gmail_pwd)
            srv.sendmail(gmail_email, to_email, msg.as_string())
        return True, None
    except smtplib.SMTPAuthenticationError:
        return False, "Authentification Gmail échouée. Relance setup_gmail.py."
    except Exception as e:
        return False, str(e)


# ── Routes Flask ─────────────────────────────────────────────────────────────

@auth_bp.route("/api/auth/status")
def auth_status():
    """Vérifie si le user de la session a un compte lié et vérifié."""
    sid = session.get("sid")
    if not sid or not get_sess(sid):
        return jsonify({"linked": False, "verified": False})
    sess = get_sess(sid)
    email = sess.get("user_email")
    if not email:
        # Fallback: email en session Flask
        email = session.get("user_email")
    if not email:
        return jsonify({"linked": False, "verified": False})
    # Toujours relire depuis DB (verification peut venir d'un autre onglet)
    user = get_user_by_email(email)
    if not user:
        return jsonify({"linked": False, "verified": False})
    if user["verified"]:
        sess["user_email"] = email  # sync RAM
    return jsonify({"linked": True, "verified": bool(user["verified"]), "email": email})


@auth_bp.route("/api/auth/register", methods=["POST"])
@_rate_limit("register")
def auth_register():
    """Enregistre un nouveau compte et envoie l'email de vérification."""
    sid = session.get("sid")
    if not sid or not get_sess(sid):
        return jsonify({"ok": False, "error": "Non authentifié au coffre."})

    data     = request.json
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or "@" not in email:
        return jsonify({"ok": False, "error": "Email invalide."})
    if len(password) < 8:
        return jsonify({"ok": False, "error": "Mot de passe trop court (min 8 caractères)."})

    vault_pwd = get_sess(sid).get("password", "") if get_sess(sid) else ""
    existing = get_user_by_email(email)
    if existing:
        if existing["verified"]:
            return jsonify({"ok": False, "error": "Email déjà utilisé."})
        else:
            # Resend verification
            token = secrets.token_urlsafe(32)
            expiry = (_utcnow() + timedelta(hours=TOKEN_EXPIRY)).isoformat()
            enc_v, salt_v = encrypt_vault_pwd(vault_pwd, password) if vault_pwd else (b"", b"")
            with _db_lock:
                with sqlite3.connect(DB_FILE) as conn:
                    conn.execute(
                        "UPDATE users SET verify_token=?, token_expiry=?, encrypted_vault_pwd=?, vault_salt=? WHERE email=?",
                        (token, expiry, enc_v, salt_v, email)
                    )
                    conn.commit()
    else:
        token = create_user(email, password, vault_pwd)

    # Store email in session
    sess = get_sess(sid)
    if sess:
        sess["user_email"] = email
    session["user_email"] = email

    base_url = request.host_url.rstrip("/")
    ok, err = send_verification_email(sid, email, token, base_url)
    if not ok:
        return jsonify({"ok": False, "error": f"Email non envoyé : {err}"})

    return jsonify({"ok": True, "message": f"Email de vérification envoyé à {email}"})


@auth_bp.route("/api/auth/verify")
def auth_verify():
    """Vérifie le token du lien email."""
    token = request.args.get("token", "")
    if not token:
        return "<h2 style='color:red'>Token manquant.</h2>", 400

    ok = verify_user_token(token)
    if ok:
        return """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Compte vérifié</title></head>
<body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e0e0e0;
             display:flex;align-items:center;justify-content:center;height:100vh;margin:0;">
  <div style="text-align:center;background:#111;border:1px solid #76b900;
              border-radius:12px;padding:48px 40px;max-width:420px;width:90%;">
    <div style="font-size:64px;margin-bottom:16px;">✅</div>
    <h2 style="color:#76b900;margin-bottom:8px;">Compte vérifié !</h2>
    <p style="color:#aaa;margin-bottom:32px;">
      Votre compte est activé.<br>Vous allez être redirigé vers la connexion.
    </p>
    <div style="background:#0a0a0a;border-radius:8px;padding:16px 24px;margin-bottom:24px;">
      <span style="color:#888;font-size:14px;">Redirection dans</span><br>
      <span id="count" style="color:#76b900;font-size:48px;font-weight:bold;">5</span>
      <span style="color:#888;font-size:14px;">secondes</span>
    </div>
    <div style="background:#1a1a1a;border-radius:4px;height:4px;overflow:hidden;">
      <div id="bar" style="background:#76b900;height:4px;width:100%;transition:width 1s linear;"></div>
    </div>
  </div>
  <script>
    let n = 5;
    const bar = document.getElementById("bar");
    const count = document.getElementById("count");
    bar.style.width = "100%";
    setTimeout(() => { bar.style.width = "0%"; bar.style.transition = "width 5s linear"; }, 50);
    const t = setInterval(() => {
      n--;
      count.textContent = n;
      if (n <= 0) {
        clearInterval(t);
        if (window.opener) { try { window.opener.location.reload(); } catch(e){} }
        window.location.href = "/";
      }
    }, 1000);
  </script>
</body>
</html>
"""
    else:
        return """
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#0a0a0a;color:#e0e0e0;
             display:flex;align-items:center;justify-content:center;height:100vh;margin:0;">
  <div style="text-align:center;background:#111;border:1px solid #ff4444;
              border-radius:8px;padding:48px 40px;max-width:400px;">
    <div style="font-size:48px;margin-bottom:16px;">❌</div>
    <h2 style="color:#ff4444;">Lien invalide ou expiré</h2>
    <p>Ce lien de vérification est invalide ou a expiré.<br>
       Reconnectez-vous et demandez un nouveau lien.</p>
  </div>
</body>
</html>
""", 400


@auth_bp.route("/api/auth/login", methods=["POST"])
@_rate_limit("login")
def auth_login():
    """Login avec email + mot de passe du compte (après vérification)."""
    sid = session.get("sid")

    data     = request.json
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    user = get_user_by_email(email)
    if not user:
        return jsonify({"ok": False, "error": "Email ou mot de passe incorrect."})
    if not user["verified"]:
        return jsonify({"ok": False, "error": "Compte non vérifié. Vérifiez votre email."})
    if not _check_password(password, user["password_hash"]):
        return jsonify({"ok": False, "error": "Email ou mot de passe incorrect."})

    # Recharger coffre depuis vault_pwd chiffré
    enc_v = user["encrypted_vault_pwd"]
    salt_v = user["vault_salt"]
    if enc_v and salt_v:
        vault_pwd = decrypt_vault_pwd(bytes(enc_v), password, bytes(salt_v))
        secrets_data = load_secrets(SECRETS_FILE, vault_pwd)
        if secrets_data:
            old_sid = session.get("sid")
            if old_sid: del_sess(old_sid)
            sid = str(uuid.uuid4())
            session["sid"] = sid
            set_sess(sid, {"password": vault_pwd, "secrets": secrets_data})
    sess = get_sess(session.get("sid"))
    if sess:
        sess["user_email"] = email
    session["user_authenticated"] = True
    session["user_email"] = email
    session.permanent = True
    return jsonify({"ok": True, "email": email})


# ── Init ─────────────────────────────────────────────────────────────────────

init_db()
