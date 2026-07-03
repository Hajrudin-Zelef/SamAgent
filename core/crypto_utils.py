# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

#!/usr/bin/env python3
"""Chiffrement coffre — AES-256-GCM + PBKDF2-SHA256 (cryptography lib)."""
import os, sys, json, subprocess

# ── Auto-install requirements ─────────────────────────────────────────────────
_req = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "requirements.txt")
subprocess.check_call(
    [sys.executable, "-m", "pip", "install", "-r", _req, "--break-system-packages", "--quiet"],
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
