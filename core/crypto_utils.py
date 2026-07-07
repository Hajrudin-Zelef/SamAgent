# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

#!/usr/bin/env python3
"""Chiffrement coffre — AES-256-GCM + PBKDF2-SHA256 (cryptography lib)."""
import os, sys, json

# ── Auto-install requirements (only if missing) ──
try:
    import cryptography
except ImportError:
    import subprocess
    _req = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "requirements.txt")
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", "-r", _req, "--quiet"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

# ── Constantes ────────────────────────────────────────────────────────────────
_SALT_LEN  = 16
_NONCE_LEN = 12   # AES-GCM standard
_ITER      = 400_000

def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=_ITER)
    return kdf.derive(password.encode("utf-8"))

def save_secrets(secrets_file: str, password: str, data: dict):
    salt  = os.urandom(_SALT_LEN)
    nonce = os.urandom(_NONCE_LEN)
    key   = _derive_key(password, salt)
    ct    = AESGCM(key).encrypt(nonce, json.dumps(data).encode("utf-8"), None)
    with open(secrets_file, "wb") as f:
        f.write(salt + nonce + ct)
    try:
        os.chmod(secrets_file, 0o600)
    except Exception:
        pass

def load_secrets(secrets_file: str, password: str):
    if not os.path.exists(secrets_file):
        return None
    try:
        raw   = open(secrets_file, "rb").read()
        salt  = raw[:_SALT_LEN]
        nonce = raw[_SALT_LEN:_SALT_LEN + _NONCE_LEN]
        ct    = raw[_SALT_LEN + _NONCE_LEN:]
        key   = _derive_key(password, salt)
        plain = AESGCM(key).decrypt(nonce, ct, None)
        return json.loads(plain.decode("utf-8"))
    except Exception:
        return None

# ── Session encryption (AES-256-GCM, key derived from secret_key + SID) ──
import hashlib

def _sess_derive_key(secret_key: bytes, sid: str) -> bytes:
    """Derive encryption key for session secrets."""
    return hashlib.sha256(secret_key + sid.encode()).digest()

def encrypt_sess_secrets(secret_key: bytes, sid: str, secrets: dict) -> str:
    """Encrypt secrets dict -> hex string for Redis storage."""
    import os as _os
    salt = _os.urandom(16)
    key = _sess_derive_key(secret_key, sid)
    nonce = _os.urandom(12)
    plain = json.dumps(secrets).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, plain, None)
    result = salt + nonce + ct
    return result.hex()

def decrypt_sess_secrets(secret_key: bytes, sid: str, encrypted_hex: str) -> dict:
    """Decrypt hex string -> secrets dict."""
    try:
        raw = bytes.fromhex(encrypted_hex)
        salt = raw[:16]
        nonce = raw[16:28]
        ct = raw[28:]
        key = _sess_derive_key(secret_key, sid)
        plain = AESGCM(key).decrypt(nonce, ct, None)
        return json.loads(plain.decode("utf-8"))
    except Exception:
        return None

# ── File encryption helpers (AES-256-GCM, key from app secret) ──
_CONV_KEY = None

def init_conv_encryption(secret_key: bytes):
    global _CONV_KEY
    _CONV_KEY = hashlib.sha256(secret_key + b"conv_storage").digest()

def encrypt_file_data(data: dict) -> bytes:
    """Encrypt dict -> bytes for file storage."""
    import os as _os
    nonce = _os.urandom(12)
    plain = json.dumps(data, ensure_ascii=False).encode("utf-8")
    ct = AESGCM(_CONV_KEY).encrypt(nonce, plain, None)
    return nonce + ct

def decrypt_file_data(raw: bytes) -> dict:
    """Decrypt bytes -> dict."""
    nonce = raw[:12]
    ct = raw[12:]
    plain = AESGCM(_CONV_KEY).decrypt(nonce, ct, None)
    return json.loads(plain.decode("utf-8"))
