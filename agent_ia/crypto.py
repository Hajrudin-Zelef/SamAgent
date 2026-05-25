#!/usr/bin/env python3
"""Crypto — délègue à core/crypto_utils.py (AES-256-GCM)."""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core.crypto_utils import save_secrets, load_secrets

SECRETS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".vault", ".enc")

def load(password: str) -> dict:
    return load_secrets(SECRETS_FILE, password)

def save(password: str, data: dict):
    save_secrets(SECRETS_FILE, password, data)
