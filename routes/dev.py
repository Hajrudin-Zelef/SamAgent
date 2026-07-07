# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, time, shutil, threading, subprocess, tempfile
import re as _re
import pty, select, termios, fcntl
import hashlib, random, ipaddress, logging
from datetime import datetime
from pathlib import Path
from collections import defaultdict

import paramiko
from flask_sock import Sock

from flask import Blueprint, request, jsonify, session as flask_session, Response

from core.config import DEV_BASE, DEV_QUOTA, DEV_TYPES, DEV_MAX_FILE, DEV_ALLOWED, get_sess, set_sess, get_dev_state, set_dev_state, set_ssh_creds, get_ssh_creds, del_ssh_creds
import uuid
from typing import Optional, Dict, List, Callable

dev_bp = Blueprint("dev", __name__)
sock = Sock()

# ── Helpers ─────────────────────────────────────────────

_DEVUID_TTL = 86400 * 30  # 30 jours

def _get_dev_uid():
    """Retourne un identifiant persistant pour le workspace.
    - Si l'utilisateur a un email → hash de l'email (stable à vie)
    - Sinon → UUID stocké dans la session permanente (30j)
    Survit aux redémarrages de navigateur.
    """
    dev_uid = flask_session.get("dev_uid")
    if dev_uid:
        return dev_uid

    import hashlib, uuid
    sid = flask_session.get("sid")
    sess = get_sess(sid) if sid else None
    email = (sess or {}).get("user_email")
    if email:
        # Migration: old 16-char → new 64-char (full SHA-256)
        old_uid = "u_" + hashlib.sha256(email.encode()).hexdigest()[:16]
        new_uid = "u_" + hashlib.sha256(email.encode()).hexdigest()
        old_dir = os.path.join(DEV_BASE, old_uid)
        new_dir = os.path.join(DEV_BASE, new_uid)
        if os.path.isdir(old_dir) and not os.path.isdir(new_dir):
            try: os.rename(old_dir, new_dir)
            except OSError: pass
        dev_uid = new_uid
    else:
        dev_uid = str(uuid.uuid4())

    flask_session["dev_uid"] = dev_uid
    return dev_uid

def _migrate_orphan(uid, sid):
    """Migre les fichiers workspace d'un ancien UID (sid) vers le nouveau UID persistant.
    Ne fait rien si la migration a déjà eu lieu ou s'il n'y a rien à migrer."""
    if not sid or uid == sid:
        return
    old_workspace = Path(DEV_BASE) / sid / "workspace"
    old_scripts = Path(DEV_BASE) / sid / "scripts"
    old_notes = Path(DEV_BASE) / sid / "notes"
    new_workspace = Path(DEV_BASE) / uid / "workspace"

    if old_workspace.exists() and not new_workspace.exists():
        try:
            new_workspace.parent.mkdir(parents=True, exist_ok=True)
            for p in old_workspace.rglob("*"):
                rel = p.relative_to(old_workspace)
                dst = new_workspace / rel
                if p.is_dir():
                    dst.mkdir(parents=True, exist_ok=True)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if not dst.exists():
                        import shutil
                        shutil.copy2(p, dst)
            print(f"[DEV MIGRATE] Workspace migré: {sid} → {uid}")
        except Exception as e:
            print(f"[DEV MIGRATE] Erreur: {e}")

    # Migrer aussi scripts/notes si dev_uid est nouveau
    for old_dir, ftype in [(old_scripts, "scripts"), (old_notes, "notes")]:
        if old_dir.exists():
            new_dir = Path(DEV_BASE) / uid / ftype
            new_dir.mkdir(parents=True, exist_ok=True)
            for p in old_dir.iterdir():
                if p.is_file():
                    dst = new_dir / p.name
                    if not dst.exists():
                        import shutil
                        shutil.copy2(p, dst)


def _dev_auth():
    if not flask_session.get("user_authenticated"):
        return None, ({"error": "Non authentifié"}, 401)
    sid = flask_session.get("sid")
    sess = get_sess(sid) if sid else None
    if not sess:
        return None, ({"error": "Non authentifié"}, 401)
    # Utiliser le dev_uid persistant (≠ sid qui change à chaque session)
    uid = _get_dev_uid()
    # Migration one-shot des anciens workspaces (sid → dev_uid)
    _migrate_orphan(uid, sid)
    return uid, None


def _devspace_guard():
    """Vérifie que l'utilisateur a déverrouillé le DevSpace (mot de passe)."""
    if not flask_session.get("dev_unlocked"):
        return False
    return True


# ── DevSpace Unlock ─────────────────────────────────────

@dev_bp.route("/api/dev/unlock", methods=["POST"])
def dev_unlock():
    """Déverrouille le DevSpace — vérifie le mot de passe + auth."""
    uid, err = _dev_auth()
    if err:
        return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    dev_pass = os.environ.get("DEVSPACE_PASS", "")
    if not dev_pass:
        return jsonify({"ok": False, "error": "DevSpace non configuré"}), 500
    if data.get("pass", "") != dev_pass:
        return jsonify({"ok": False, "error": "Mot de passe DevSpace incorrect"}), 403
    flask_session["dev_unlocked"] = True
    flask_session.permanent = True
    return jsonify({"ok": True})

def _dev_dir(uid, ftype):
    d = Path(DEV_BASE) / uid / ftype
    d.mkdir(parents=True, exist_ok=True)
    return d

def _dev_used(uid):
    root = Path(DEV_BASE) / uid
    if not root.exists():
        return 0
    return sum(f.stat().st_size for f in root.rglob("*") if f.is_file())

def _check_path(target, base):
    try:
        return os.path.commonpath([str(target.resolve()), str(base.resolve())]) == str(base.resolve())
    except (ValueError, OSError):
        return False


# ══════════════════════════════════════════════════════════════════════════════
# CODED ERRORS & FILEGUARD — sécurité renforcée (Claude Code / Cursor level)
# ══════════════════════════════════════════════════════════════════════════════

class CodedError(Exception):
    """Exception with typed error code."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f'[{code}] {message}')

class _ErrorCodesMeta(type):
    """Metaclass: ErrorCodes['X'], ErrorCodes.X, ErrorCodes.get('X') marchent tous."""
    def __getitem__(cls, key):
        return getattr(cls, key)
    def get(cls, key, default=None):
        return getattr(cls, key, default)


class ErrorCodes(metaclass=_ErrorCodesMeta):
    PATH_FORBIDDEN = 'PATH_FORBIDDEN'
    AMBIGUOUS_MATCH = 'AMBIGUOUS_MATCH'
    NOT_FOUND = 'NOT_FOUND'
    CONFLICT = 'CONFLICT'
    VALIDATION_FAILED = 'VALIDATION_FAILED'
    PERMISSION_DENIED = 'PERMISSION_DENIED'
    ALREADY_EXISTS = 'ALREADY_EXISTS'
    IO_ERROR = 'IO_ERROR'
    BINARY_CONTENT = 'BINARY_CONTENT'
    UNDO_EMPTY = 'UNDO_EMPTY'
    QUOTA_EXCEEDED = 'QUOTA_EXCEEDED'
    UNKNOWN = 'UNKNOWN'

FILE_GUARD_CONFIG = {
    'allowed_dirs': None,
    'allowed_exts': None,
}

def _is_within_workspace(target, base):
    """Vérifie que target est strictement contenu dans base.
    Utilise os.path.commonpath (pas startswith qui avait un bug:
    /foo/bar semblait contenu dans /foo/ba)."""
    try:
        t = os.path.abspath(str(target))
        b = os.path.abspath(str(base))
        return os.path.commonpath([t, b]) == b
    except (ValueError, OSError):
        return False


def _check_symlink_escape(target, base):
    """Vérifie qu'aucun composant du chemin (de base → target) n'est un symlink
    qui s'échappe du workspace. Retourne True si OK, False si violation."""
    try:
        base_resolved = base.resolve(strict=False)
        rel = target.relative_to(base) if target != base else Path(".")
        current = base
        for part in rel.parts:
            if part == ".":
                continue
            current = current / part
            if current.is_symlink():
                try:
                    real = current.resolve(strict=False)
                    if not _is_within_workspace(real, base_resolved):
                        return False
                except (OSError, RuntimeError):
                    return False
        return True
    except (ValueError, OSError, RuntimeError):
        return False


def _resolve_path(uid: str, rel_path: str):
    """Resolution sécurisée avec path-traversal, symlink et allowlist guards.

    Sécurité (Claude Code / Cursor level):
    - Rejette les chemins absolus AVANT tout stripping (bug fix: lstrip('/') contournait isabs)
    - Rejette le path traversal après normalisation (utilise commonpath, pas startswith)
    - Vérifie TOUS les composants symlink (pas seulement la cible)
    - Allowlist configurable des dossiers et extensions
    """
    base = _workspace_dir(uid).resolve(strict=False)

    # Strip whitespace mais NE PAS lstrip("/") — sinon /etc/passwd devient etc/passwd
    # et contourne le check os.path.isabs() (bug de sécurité critique)
    raw_input = (rel_path or '').strip()

    # 1) Rejeter les chemins absolus (AVANT tout stripping)
    if os.path.isabs(raw_input):
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Chemins absolus interdits')

    # Détecter les chemins Windows (C:\, C:/)
    if len(raw_input) >= 2 and raw_input[1] == ':' and raw_input[0].isalpha():
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Chemins absolus interdits')

    # Normaliser les séparateurs
    rel_clean = raw_input.replace('\\', '/').lstrip('/')

    # 2) Rejeter le path traversal après normalisation
    normalized = os.path.normpath(rel_clean).replace('\\', '/')
    if normalized.startswith('..') or os.path.isabs(normalized):
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Path traversal détecté')
    parts = [p for p in normalized.split('/') if p not in ('', '.')]
    if '..' in parts:
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Path traversal détecté')

    # 3) Construire le target et vérifier le containment
    target = (base / Path(*parts)).resolve(strict=False) if parts else base
    if not _is_within_workspace(target, base):
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Path traversal détecté')

    # 4) Vérifier les symlinks sur TOUS les composants
    if not _check_symlink_escape(target, base):
        raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Symlink hors du workspace')

    # 5) Allowlist des dossiers
    cfg_dirs = FILE_GUARD_CONFIG.get('allowed_dirs')
    if cfg_dirs:
        try:
            rel = str(target.relative_to(base))
        except ValueError:
            raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Chemin hors du workspace')
        in_allowed = any(
            rel == d or rel.startswith(d + os.sep) or rel.startswith(d + '/')
            for d in cfg_dirs
        )
        if not in_allowed:
            raise CodedError(ErrorCodes['PATH_FORBIDDEN'], 'Dossier non autorisé')

    # 6) Allowlist des extensions (uniquement si extension présente)
    cfg_exts = FILE_GUARD_CONFIG.get('allowed_exts')
    if cfg_exts:
        ext = target.suffix.lower()
        # Autoriser les fichiers sans extension (Makefile, Dockerfile, etc.)
        if ext and ext not in cfg_exts:
            raise CodedError(ErrorCodes['PATH_FORBIDDEN'], f'Extension non autorisée: {ext}')

    return target

# ── File CRUD ───────────────────────────────────────────

@dev_bp.route("/api/dev/save", methods=["POST"])
def dev_save():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    name = Path(data.get("name", "")).name
    ftype = data.get("type", "scripts")
    content = data.get("content", "")
    if not name:
        return jsonify({"error": "Nom requis"}), 400
    if ftype not in DEV_TYPES:
        ftype = "scripts"
    ext = Path(name).suffix.lower()
    if ext and ext not in DEV_ALLOWED:
        return jsonify({"error": f"Extension refusee: {ext}"}), 400
    raw = content.encode("utf-8", errors="replace") if isinstance(content, str) else content
    if len(raw) > DEV_MAX_FILE:
        return jsonify({"error": "Fichier trop grand (5 Mo max)"}), 413
    if _dev_used(uid) + len(raw) > DEV_QUOTA:
        return jsonify({"error": "Quota depasse (256 Mo)"}), 413
    target = (_dev_dir(uid, ftype) / name).resolve()
    if not _check_path(target, _dev_dir(uid, ftype).resolve()):
        return jsonify({"error": "Chemin invalide"}), 400
    target.write_text(content, encoding="utf-8")
    return jsonify({"ok": True, "name": name, "type": ftype}), 201


@dev_bp.route("/api/dev/files", methods=["GET"])
def dev_files_list():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    ftype = request.args.get("type", "scripts")
    if ftype not in DEV_TYPES:
        ftype = "scripts"
    d = _dev_dir(uid, ftype)
    files = []
    for f in sorted(d.iterdir()):
        if f.is_file():
            files.append({"name": f.name, "size_kb": round(f.stat().st_size/1024, 1),
                          "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()[:16]})
    return jsonify({"files": files})


@dev_bp.route("/api/dev/files/<ftype>/<name>", methods=["GET"])
def dev_file_get(ftype, name):
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    if ftype not in DEV_TYPES:
        return jsonify({"error": "Type invalide"}), 400
    target = (_dev_dir(uid, ftype) / Path(name).name).resolve()
    if not _check_path(target, _dev_dir(uid, ftype).resolve()):
        return jsonify({"error": "Chemin invalide"}), 400
    if not target.exists():
        return jsonify({"error": "Fichier introuvable"}), 404
    try:
        return jsonify({"content": target.read_text(encoding="utf-8", errors="replace")})
    except Exception:
        return jsonify({"error": "Erreur lecture"}), 500


@dev_bp.route("/api/dev/files/<ftype>/<name>", methods=["DELETE"])
def dev_file_delete(ftype, name):
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    if ftype not in DEV_TYPES:
        return jsonify({"error": "Type invalide"}), 400
    target = (_dev_dir(uid, ftype) / Path(name).name).resolve()
    if not _check_path(target, _dev_dir(uid, ftype).resolve()):
        return jsonify({"error": "Chemin invalide"}), 400
    if not target.exists():
        return jsonify({"error": "Fichier introuvable"}), 404
    target.unlink()
    return jsonify({"ok": True})


@dev_bp.route("/api/dev/quota", methods=["GET"])
def dev_quota():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    used = _dev_used(uid)
    return jsonify({"used": used, "mb": round(used/1024/1024, 2),
                    "total": DEV_QUOTA, "free": DEV_QUOTA - used,
                    "pct": round(used/DEV_QUOTA*100, 1)})


# ── DevState — état persistant Redis (tabs, curseur, UI) ───────

@dev_bp.route("/api/dev/state", methods=["GET"])
def dev_get_state():
    """Restaure l'état du workspace depuis Redis (tabs ouverts, curseur, etc.)."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    state = get_dev_state(uid)
    return jsonify(state)


@dev_bp.route("/api/dev/state", methods=["POST"])
def dev_set_state():
    """Sauvegarde l'état du workspace dans Redis."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    set_dev_state(uid, data)
    return jsonify({"ok": True})


# ── SSH Terminal (WebSocket) ────────────────────────────
#   Sécurité (3 couches, ne touchent PAS au cœur SSH) :
#   1. Rate limiting — 5 tentatives/min/uid (anti brute-force)
#   2. Validation host:port — bloque ports dangereux, IPs loopback, formats invalides
#   3. Audit log — trace toutes les connexions SSH (succès + échec)

_SSH_RATE_WINDOW = 60       # secondes
_SSH_RATE_MAX = 5           # tentatives par fenêtre
_ssh_rate_map = defaultdict(list)
_ssh_rate_lock = threading.Lock()

_SSH_BLOCKED_PORTS = {
    21, 23, 25, 53, 110, 111, 135, 139, 143, 389, 445, 636,
    873, 993, 995, 1080, 1433, 1521, 2049, 2375, 2376, 3128,
    3260, 3306, 3389, 5060, 5432, 5900, 5984, 6379, 6443,
    7077, 8080, 8086, 8090, 8125, 8443, 9000, 9090, 9200,
    9300, 9999, 10250, 11211, 15672, 27017, 27018, 27019,
    28017, 50000, 50010, 50030, 50070, 50075, 50090,
}


def _ssh_check_rate(uid: str) -> tuple:
    """Rate limiter anti brute-force SSH. (ok, err_msg)."""
    now = time.time()
    with _ssh_rate_lock:
        attempts = [t for t in _ssh_rate_map.get(uid, []) if now - t < _SSH_RATE_WINDOW]
        if len(attempts) >= _SSH_RATE_MAX:
            retry_in = int(_SSH_RATE_WINDOW - (now - attempts[0]))
            return False, f"Trop de tentatives SSH. Réessayez dans {retry_in}s."
        attempts.append(now)
        _ssh_rate_map[uid] = attempts
    return True, None


def _ssh_validate_target(host: str, port: int):
    """Valide host/port AVANT connexion SSH. (ok, err_msg)."""
    # Hostname/IP : 1-253 chars, lettres/chiffres/tirets/points uniquement
    if not host or len(host) > 253:
        return False, "Hôte invalide (taille)"
    if not _re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9\-\.]{0,251}[a-zA-Z0-9])?$', host):
        return False, "Format d'hôte invalide"

    # Port range
    if port < 1 or port > 65535:
        return False, "Port hors plage (1-65535)"

    # Bloquer les ports internes/services dangereux
    if port in _SSH_BLOCKED_PORTS:
        return False, f"Port {port} bloqué (sécurité)"

    # Bloquer loopback (127.x.x.x, ::1)
    try:
        addr = ipaddress.ip_address(host)
        if addr.is_loopback:
            return False, "Connexion loopback interdite"
    except ValueError:
        pass  # hostname, pas IP — sera résolu par paramiko

    return True, None


def _ssh_audit(uid: str, host: str, port: int, username: str,
               success: bool, error: str = "", client_ip: str = ""):
    """Loggue la tentative SSH dans un fichier d'audit."""
    try:
        log_path = Path(DEV_BASE) / "ssh_audit.log"
        entry = json.dumps({
            "ts": datetime.now().isoformat(),
            "uid": uid,
            "host": host,
            "port": port,
            "user": username,
            "ok": success,
            "error": str(error)[:300] if error else "",
            "ip": client_ip,
        })
        with open(log_path, "a") as f:
            f.write(entry + "\n")
        # Rotation basique : garde 10 000 dernières lignes
        if log_path.stat().st_size > 5 * 1024 * 1024:
            lines = log_path.read_text().splitlines()
            log_path.write_text("\n".join(lines[-5000:]) + "\n")
    except Exception:
        pass  # l'audit ne doit jamais bloquer la connexion


@sock.route("/ws/dev/ssh")
def ws_ssh(ws):
    """WebSocket terminal SSH — connexion persistante, pas de polling.
    Évite le problème d'isolation mémoire entre workers gunicorn."""
    import json as _json

    uid, err = _dev_auth()
    if err:
        ws.close(); return

    # ── Couche 1 : Rate limiting ──────────────────────────
    ok, rate_err = _ssh_check_rate(uid)
    if not ok:
        ws.send(_json.dumps({"error": rate_err}))
        ws.close(); return

    # Attendre les identifiants de connexion
    raw = ws.receive(timeout=15)
    if not raw:
        ws.close(); return
    try:
        cfg = _json.loads(raw)
    except:
        ws.close(); return

    host = cfg.get("host", "").strip()
    port = int(cfg.get("port", 1988))
    username = cfg.get("username", "").strip()
    password = cfg.get("password", "")
    client_ip = request.remote_addr or ""

    if not host or not username:
        ws.send(_json.dumps({"error": "Hôte et utilisateur requis"}))
        ws.close(); return

    # ── Couche 2 : Validation host/port ──────────────────
    ok, val_err = _ssh_validate_target(host, port)
    if not ok:
        ws.send(_json.dumps({"error": val_err}))
        _ssh_audit(uid, host, port, username, False, val_err, client_ip)
        ws.close(); return

    # ══════════════════════════════════════════════════════════
    #  CODE SSH EXISTANT — NE PAS MODIFIER
    # ══════════════════════════════════════════════════════════
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(host, port, username, password,
                       timeout=10, allow_agent=False, look_for_keys=False)
        channel = client.invoke_shell(term="xterm", width=200, height=50)
        channel.settimeout(0.0)
    except Exception as e:
        ws.send(_json.dumps({"error": str(e)}))
        _ssh_audit(uid, host, port, username, False, str(e), client_ip)
        try: client.close()
        except: pass
        ws.close(); return

    _ssh_audit(uid, host, port, username, True, "", client_ip)
    # ══════════════════════════════════════════════════════════
    #  FIN CODE SSH EXISTANT
    # ══════════════════════════════════════════════════════════

    ws.send(_json.dumps({"ok": True, "msg": f"Connecté à {username}@{host}:{port}"}))
    stop = threading.Event()

    def pump():
        """Lit le canal SSH et pousse vers le WebSocket."""
        while not stop.is_set():
            try:
                r, _, _ = select.select([channel], [], [], 0.05)
                if r and channel.recv_ready():
                    data = channel.recv(65536)
                    if not data:
                        break
                    ws.send(data.decode("utf-8", errors="replace"))
            except Exception:
                break
        stop.set()

    threading.Thread(target=pump, daemon=True).start()

    try:
        while not stop.is_set():
            msg = ws.receive(timeout=0.5)
            if msg is None:
                continue
            if msg.startswith('{'):
                try:
                    obj = _json.loads(msg)
                    if obj.get("type") == "resize":
                        channel.resize_pty(width=int(obj.get("cols",80)), height=int(obj.get("rows",24)))
                        continue
                except Exception:
                    pass
            channel.send(msg)
    except Exception:
        pass
    finally:
        stop.set()
        try: channel.close()
        except: pass
        try: client.close()
        except: pass


# ── Code Run (fallback sans SSH) ────────────────────────

@dev_bp.route("/api/run", methods=["POST"])
def run_code():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    if not _devspace_guard():
        return jsonify({"error": "DevSpace verrouillé. Mot de passe requis."}), 403
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip()
    lang = str(data.get("lang", "python")).strip()
    if not code:
        return jsonify({"stdout": "", "stderr": "Aucun code fourni"}), 200
    if len(code) > 20000:
        return jsonify({"stdout": "", "stderr": "Code trop long"}), 200
    try:
        mapping = {"python": (".py", ["python3"]), "node": (".js", ["node"]), "bash": (".sh", ["bash"])}
        ext, cmd = mapping.get(lang, (None, None))
        if not ext:
            return jsonify({"stdout": "", "stderr": f"Langage non supporte: {lang}"}), 200
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False, mode='w') as f:
            f.write(code); fpath = f.name
        result = subprocess.run(cmd + [fpath], capture_output=True, text=True, timeout=15)
        os.unlink(fpath)
        return jsonify({"stdout": result.stdout, "stderr": result.stderr}), 200
    except subprocess.TimeoutExpired:
        return jsonify({"stdout": "", "stderr": "Timeout (>15s)"}), 200
    except Exception as e:
        return jsonify({"stdout": "", "stderr": str(e)}), 200


# ── Local Terminal (pty fallback) — Multi-terminal support ────────

_processes = {}          # {uid: {termId: {master, proc, created}}}
_process_lock = threading.Lock()
_term_counter = {}       # {uid: int}

def _term_cleanup():
    while True:
        time.sleep(300)
        with _process_lock:
            for uid, terms in list(_processes.items()):
                for tid, proc_info in list(terms.items()):
                    if proc_info["proc"].poll() is not None:
                        try: os.close(proc_info["master"])
                        except: pass
                        del terms[tid]
                if not terms:
                    del _processes[uid]

threading.Thread(target=_term_cleanup, daemon=True).start()


def _set_ctty(fd):
    """Make *fd* the controlling terminal of the current process."""
    try:
        fcntl.ioctl(fd, termios.TIOCSCTTY, 0)
    except OSError:
        pass

@dev_bp.route("/api/dev/terminal/list", methods=["GET"])
def dev_terminal_list():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _process_lock:
        terms = _processes.get(uid, {})
        result = [{"id": tid, "created": p["created"]} for tid, p in terms.items()]
    return jsonify({"terminals": result})

@dev_bp.route("/api/dev/terminal/start", methods=["POST"])
def dev_terminal_start():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    if not _devspace_guard():
        return jsonify({"error": "DevSpace verrouillé. Mot de passe requis."}), 403
    data = request.get_json(silent=True) or {}
    term_id = data.get("term_id", "")
    with _process_lock:
        if uid not in _term_counter:
            _term_counter[uid] = 0
        _term_counter[uid] += 1
        if not term_id:
            term_id = "term-" + str(_term_counter[uid])
        # If term_id exists, kill and replace
        old = _processes.get(uid, {}).pop(term_id, None)
        if old:
            try: os.kill(old["proc"].pid, 9)
            except: pass
            try: os.close(old["master"])
            except: pass
    master_fd, slave_fd = pty.openpty()
    proc = subprocess.Popen(
        ["/bin/bash"],
        stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
        start_new_session=True,
        preexec_fn=lambda: _set_ctty(slave_fd),
        close_fds=True,
        pass_fds=(slave_fd,),
    )
    os.close(slave_fd)
    os.set_blocking(master_fd, False)
    import datetime
    with _process_lock:
        if uid not in _processes:
            _processes[uid] = {}
        _processes[uid][term_id] = {"master": master_fd, "proc": proc,
                                     "created": datetime.datetime.now().isoformat()}
    return jsonify({"ok": True, "term_id": term_id})


@dev_bp.route("/api/dev/terminal/read", methods=["GET"])
def dev_terminal_read():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    term_id = request.args.get("term_id", "")
    with _process_lock:
        terms = _processes.get(uid, {})
        proc_info = terms.get(term_id) if term_id else next(iter(terms.values()), None)
    if not proc_info:
        return jsonify({"output": "", "running": False})
    out = ""
    running = True
    try:
        while True:
            r, _, _ = select.select([proc_info["master"]], [], [], 0.01)
            if not r:
                break
            data = os.read(proc_info["master"], 4096)
            if not data:
                running = False
                break
            out += data.decode("utf-8", errors="replace")
    except (OSError, TypeError):
        running = False
    return jsonify({"output": out, "running": running})


@dev_bp.route("/api/dev/terminal/send", methods=["POST"])
def dev_terminal_send():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    if not _devspace_guard():
        return jsonify({"error": "DevSpace verrouillé. Mot de passe requis."}), 403
    data = request.get_json(silent=True) or {}
    cmd = data.get("cmd", "")
    term_id = data.get("term_id", "")
    with _process_lock:
        terms = _processes.get(uid, {})
        proc_info = terms.get(term_id) if term_id else next(iter(terms.values()), None)
    if not proc_info:
        return jsonify({"error": "Terminal non demarre"}), 400
    try:
        os.write(proc_info["master"], cmd.encode("utf-8"))
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@dev_bp.route("/api/dev/terminal/stop", methods=["POST"])
def dev_terminal_stop():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    term_id = data.get("term_id", "")
    with _process_lock:
        terms = _processes.get(uid, {})
        proc_info = terms.pop(term_id, None) if term_id else None
        if not term_id:
            # Stop all terminals for this user
            for tid, pi in list(terms.items()):
                try: os.kill(pi["proc"].pid, 9)
                except: pass
                try: os.close(pi["master"])
                except: pass
            _processes.pop(uid, None)
    if proc_info:
        try: os.kill(proc_info["proc"].pid, 9)
        except: pass
        try: os.close(proc_info["master"])
        except: pass
    return jsonify({"ok": True})


# ══════════════════════════════════════════════════════════════════════════════
# WORKSPACE — arborescence de dossiers (Explorateur DevSpace)
# Ajouté pour le nouvel explorateur type VSCode (tree, fichiers imbriqués,
# dossiers). Coexiste avec /api/dev/save (scripts/notes) sans le remplacer.
# ══════════════════════════════════════════════════════════════════════════════

def _workspace_dir(uid):
    d = Path(DEV_BASE) / uid / "workspace"
    d.mkdir(parents=True, exist_ok=True)
    return d

def _safe_workspace_path(uid, rel_path):
    """Résolution sécurisée — retourne None si le chemin est invalide."""
    try:
        return _resolve_path(uid, rel_path)
    except CodedError:
        return None


@dev_bp.route("/api/dev/tree", methods=["GET"])
def dev_tree():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = _workspace_dir(uid)

    def walk(d):
        nodes = []
        try:
            entries = sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return nodes
        for p in entries:
            rel = str(p.relative_to(base))
            if p.is_dir():
                nodes.append({"type": "dir", "name": p.name, "path": rel, "children": walk(p)})
            else:
                nodes.append({
                    "type": "file", "name": p.name, "path": rel,
                    "size_kb": round(p.stat().st_size / 1024, 1),
                })
        return nodes

    return jsonify({"tree": walk(base)})


@dev_bp.route("/api/dev/file/<path:rel_path>", methods=["GET"])
def dev_file_get_path(rel_path):
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    target = _safe_workspace_path(uid, rel_path)
    if target is None:
        return jsonify({"error": "Chemin invalide"}), 400
    if not target.exists() or not target.is_file():
        return jsonify({"error": "Fichier introuvable"}), 404
    try:
        return jsonify({"content": target.read_text(encoding="utf-8", errors="replace")})
    except Exception:
        return jsonify({"error": "Erreur lecture"}), 500


@dev_bp.route("/api/dev/file/<path:rel_path>", methods=["POST"])
def dev_file_save_path(rel_path):
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    target = _safe_workspace_path(uid, rel_path)
    if target is None:
        return jsonify({"error": "Chemin invalide"}), 400
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    raw = content.encode("utf-8", errors="replace") if isinstance(content, str) else content
    if len(raw) > DEV_MAX_FILE:
        return jsonify({"error": "Fichier trop grand (5 Mo max)"}), 413
    if _dev_used(uid) + len(raw) > DEV_QUOTA:
        return jsonify({"error": "Quota dépassé (256 Mo)"}), 413
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return jsonify({"ok": True, "path": rel_path}), 201


@dev_bp.route("/api/dev/file/<path:rel_path>", methods=["DELETE"])
def dev_file_delete_path(rel_path):
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    target = _safe_workspace_path(uid, rel_path)
    if target is None:
        return jsonify({"error": "Chemin invalide"}), 400
    if not target.exists():
        return jsonify({"error": "Introuvable"}), 404
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return jsonify({"ok": True})


@dev_bp.route("/api/dev/mkdir", methods=["POST"])
def dev_mkdir():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    target = _safe_workspace_path(uid, data.get("path", ""))
    if target is None:
        return jsonify({"error": "Chemin invalide"}), 400
    target.mkdir(parents=True, exist_ok=True)
    return jsonify({"ok": True})


@dev_bp.route("/api/dev/rename", methods=["POST"])
def dev_rename():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    src = _safe_workspace_path(uid, data.get("src", ""))
    dst = _safe_workspace_path(uid, data.get("dst", ""))
    if src is None or dst is None:
        return jsonify({"error": "Chemin invalide"}), 400
    if not src.exists():
        return jsonify({"error": "Source introuvable"}), 404
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return jsonify({"ok": True})


_workspace_ctx_cache = {}
_workspace_ctx_lock = threading.Lock()
_CTX_CACHE_MAX = 50


@dev_bp.route("/api/dev/workspace-context", methods=["GET"])
def dev_workspace_context():
    """Concatène le contenu des fichiers texte du workspace pour donner du
    contexte à l'IA. Cache par signature (mtime+size) pour éviter de relire
    tous les fichiers à chaque appel."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = _workspace_dir(uid)

    sig_parts = []
    for p in sorted(base.rglob("*")):
        if p.is_file():
            try:
                st = p.stat()
                sig_parts.append((str(p.relative_to(base)), st.st_mtime_ns, st.st_size))
            except Exception:
                pass
    signature = hash(tuple(sig_parts))

    with _workspace_ctx_lock:
        cached = _workspace_ctx_cache.get(uid)
        if cached and cached[0] == signature:
            return jsonify(cached[1])

    MAX_TOTAL = 150000
    MAX_PER_FILE = 15000
    parts, files, all_paths = [], [], []
    total = 0
    for rel, _, size in sig_parts:
        all_paths.append(f"{rel} ({round(size/1024,1)}k)")
        if total >= MAX_TOTAL:
            continue
        p = base / rel
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        snippet = text[:MAX_PER_FILE]
        truncated = len(text) > MAX_PER_FILE
        block = f"\n### {rel}{' [TRONQUÉ]' if truncated else ''}\n```\n{snippet}\n```\n"
        total += len(block)
        parts.append(block)
        files.append(rel)

    tree_txt = "\n".join(f"- {p}" for p in all_paths) or "(vide)"
    header = f"### ARBORESCENCE COMPLÈTE DU WORKSPACE ({len(all_paths)} fichiers)\n{tree_txt}\n\n### CONTENU DES FICHIERS\n"
    context = header + "".join(parts) if parts else header
    result = {"context": context, "files": files, "all_paths": all_paths}

    with _workspace_ctx_lock:
        # LRU eviction: supprime la plus ancienne entrée si limite atteinte
        if len(_workspace_ctx_cache) >= _CTX_CACHE_MAX and uid not in _workspace_ctx_cache:
            oldest = next(iter(_workspace_ctx_cache))
            del _workspace_ctx_cache[oldest]
        _workspace_ctx_cache[uid] = (signature, result)

    return jsonify(result)


@dev_bp.route("/api/dev/workspace", methods=["DELETE"])
def dev_workspace_clear():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = _workspace_dir(uid)
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    return jsonify({"ok": True})


# ══════════════════════════════════════════════════════════════════════════════
# GIT — panneau Git complet (status, add, commit, push, pull, log, branch)
# ══════════════════════════════════════════════════════════════════════════════

def _git_run(args, uid, timeout=15):
    """Helper: exécute une commande git dans le workspace et retourne le résultat."""
    base = _workspace_dir(uid)
    if not (base / ".git").exists():
        return None, "Pas de dépôt git dans ce workspace."
    try:
        r = subprocess.run(["git"] + args, cwd=str(base),
            capture_output=True, text=True, timeout=timeout)
        out = r.stdout or ""
        err = r.stderr or ""
        if r.returncode != 0:
            return None, err.strip() or out.strip() or "Erreur git"
        return out.strip(), None
    except subprocess.TimeoutExpired:
        return None, "Commande git expirée (timeout)"
    except Exception as e:
        return None, f"Erreur git: {e}"

def _git_parse_status(uid):
    """Retourne la branche, les fichiers modifiés, ahead/behind."""
    branch, _ = _git_run(["branch", "--show-current"], uid)
    changed = []
    out, err = _git_run(["status", "--porcelain"], uid)
    if out:
        for line in out.split("\n"):
            line = line.strip()
            if not line: continue
            xy = line[:2]
            path = line[3:].strip()
            staged = xy[0] != " "
            status = xy[0] if staged else xy[1]
            status_map = {"M": "M", "A": "A", "D": "D", "?": "?", "R": "R", "C": "C"}
            s = status_map.get(status, status)
            changed.append({"path": path, "status": s, "staged": staged})
    ahead = behind = 0
    out2, _ = _git_run(["rev-list", "--count", "--left-right", "HEAD...@{upstream}"], uid, 5)
    if out2:
        parts = out2.split("\t")
        if len(parts) == 2:
            behind = int(parts[0]) if parts[0].isdigit() else 0
            ahead = int(parts[1]) if parts[1].isdigit() else 0
    return {
        "branch": branch or "main",
        "changed": changed,
        "ahead": ahead,
        "behind": behind
    }

@dev_bp.route("/api/git-status", methods=["GET"])
def dev_git_status():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = _workspace_dir(uid)
    if not (base / ".git").exists():
        return jsonify({"error": "no_repo", "branch": "—", "changed": [], "ahead": 0, "behind": 0})
    info = _git_parse_status(uid)
    return jsonify(info)

@dev_bp.route("/api/git-add", methods=["POST"])
def dev_git_add():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    files = data.get("files", ["."])
    out, e = _git_run(["add"] + files, uid)
    if e: return jsonify({"error": e})
    info = _git_parse_status(uid)
    return jsonify({"ok": True, "output": out, **info})

@dev_bp.route("/api/git-commit", methods=["POST"])
def dev_git_commit():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    msg = (request.get_json(silent=True) or {}).get("message", "")
    if not msg.strip():
        return jsonify({"error": "Message de commit vide"})
    out, e = _git_run(["commit", "-m", msg.strip()], uid)
    if e: return jsonify({"error": e})
    info = _git_parse_status(uid)
    return jsonify({"ok": True, "output": out, **info})

@dev_bp.route("/api/git-push", methods=["POST"])
def dev_git_push():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    remote = data.get("remote", "origin")
    branch = data.get("branch", "")
    args = ["push", remote]
    if branch: args.append(branch)
    out, e = _git_run(args, uid, 30)
    if e: return jsonify({"error": e})
    return jsonify({"ok": True, "output": out})

@dev_bp.route("/api/git-pull", methods=["POST"])
def dev_git_pull():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    remote = data.get("remote", "origin")
    branch = data.get("branch", "")
    args = ["pull", remote]
    if branch: args.append(branch)
    out, e = _git_run(args, uid, 30)
    if e: return jsonify({"error": e})
    return jsonify({"ok": True, "output": out})

@dev_bp.route("/api/git-log", methods=["GET"])
def dev_git_log():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    out, e = _git_run(["log", "--oneline", "--graph", "-20"], uid)
    if e: return jsonify({"error": e})
    return jsonify({"output": out or "Aucun commit"})

@dev_bp.route("/api/git-branch", methods=["GET"])
def dev_git_branch():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    current, _ = _git_run(["branch", "--show-current"], uid)
    all_branches, _ = _git_run(["branch", "-a"], uid)
    branches = []
    if all_branches:
        for line in all_branches.split("\n"):
            b = line.strip().strip("*").strip()
            if b: branches.append(b)
    return jsonify({"current": current or "main", "branches": branches})


# ══════════════════════════════════════════════════════════════════════════════
# LINT — analyse statique légère (pas d'appel IA, gratuit et instantané)
# ══════════════════════════════════════════════════════════════════════════════

def _lint_python(code):
    import ast
    markers, suggestions = [], []
    try:
        ast.parse(code)
    except SyntaxError as e:
        line = e.lineno or 1
        markers.append({"line": line, "col": e.offset or 1, "severity": 8,
                         "message": f"Erreur de syntaxe : {e.msg}"})
        suggestions.append({"line": line, "severity": 8, "message": f"Erreur de syntaxe : {e.msg}", "fix": None})
    for i, raw in enumerate(code.split("\n"), start=1):
        if raw.rstrip("\n") != raw.rstrip():
            markers.append({"line": i, "col": 1, "severity": 4, "message": "Espaces en fin de ligne"})
        if "\t" in raw and "    " in raw:
            markers.append({"line": i, "col": 1, "severity": 4, "message": "Mélange tabulations / espaces"})
        if len(raw) > 120:
            markers.append({"line": i, "col": 121, "severity": 4, "message": "Ligne très longue (>120 caractères)"})
    return markers, suggestions


def _lint_generic(code, lang):
    markers, suggestions = [], []
    lines = code.split("\n")
    opens = {"{": "}", "(": ")", "[": "]"}
    balance = {v: 0 for v in opens.values()}
    for i, raw in enumerate(lines, start=1):
        if raw.rstrip("\n") != raw.rstrip():
            markers.append({"line": i, "col": 1, "severity": 4, "message": "Espaces en fin de ligne"})
        if len(raw) > 120:
            markers.append({"line": i, "col": 121, "severity": 4, "message": "Ligne très longue (>120 caractères)"})
        if lang in ("js", "ts") and "console.log(" in raw:
            suggestions.append({"line": i, "severity": 4, "message": "console.log oublié ?",
                                 "fix": raw.replace("console.log(", "// console.log(")})
        for o, c in opens.items():
            balance[c] += raw.count(o) - raw.count(c)
    for c, v in balance.items():
        if v != 0:
            markers.append({"line": len(lines), "col": 1, "severity": 8,
                             "message": f"Parenthèses/accolades déséquilibrées ('{c}')"})
    return markers, suggestions


@dev_bp.route("/api/lint", methods=["POST"])
def dev_lint():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", ""))
    lang = str(data.get("lang", "txt"))
    if not code.strip():
        return jsonify({"markers": [], "suggestions": []})
    if lang == "py":
        markers, suggestions = _lint_python(code)
    else:
        markers, suggestions = _lint_generic(code, lang)
    return jsonify({"markers": markers, "suggestions": suggestions})


# ══════════════════════════════════════════════════════════════════════════════
# WORKSPACE SEARCH — recherche globale dans tous les fichiers du workspace
# ══════════════════════════════════════════════════════════════════════════════

_BINARY_EXTS = {".png",".jpg",".jpeg",".gif",".bmp",".ico",".svg",".webp",
                ".pyc",".o",".so",".dll",".exe",".zip",".tar",".gz",".tgz",
                ".bz2",".xz",".7z",".rar",".pdf",".ttf",".otf",".woff",".woff2",
                ".mp3",".mp4",".avi",".mov",".mkv",".webm",".wav",".flac",
                ".lock",".map",".DS_Store",".gitkeep",".gitignore"}

_GENERIC_EXTS = {".py",".js",".ts",".jsx",".tsx",".html",".css",".scss",
                 ".json",".xml",".yaml",".yml",".toml",".ini",".cfg",".conf",
                 ".md",".txt",".rst",".sh",".bash",".zsh",".env",".sql",
                 ".java",".cpp",".c",".h",".hpp",".go",".rs",".rb",".php",
                 ".swift",".kt",".vue",".svelte",".astro"}

@dev_bp.route("/api/dev/search", methods=["POST"])
def dev_search():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    query = data.get("query", "").strip()
    if not query or len(query) < 2:
        return jsonify({"results": [], "total": 0, "truncated": False})
    case_sensitive = bool(data.get("case_sensitive", False))
    base = _workspace_dir(uid)
    results = []
    total = 0
    truncated = False
    max_results = 500
    start = time.time()
    timeout = 10

    if not case_sensitive:
        query_lower = query.lower()

    for p in sorted(base.rglob("*")):
        if total >= max_results:
            truncated = True
            break
        if time.time() - start > timeout:
            truncated = True
            break
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in _BINARY_EXTS:
            continue
        if ext not in _GENERIC_EXTS and ext not in _BINARY_EXTS:
            # skip files without text extensions + large files
            try:
                if p.stat().st_size > 1024 * 1024:
                    continue
            except: continue
        try:
            rel = str(p.relative_to(base))
            text = p.read_text(encoding="utf-8", errors="replace")
            lines = text.split("\n")
            file_matches = []
            for i, line in enumerate(lines, 1):
                if total >= max_results:
                    break
                if case_sensitive:
                    col = line.find(query)
                else:
                    col = line.lower().find(query_lower)
                if col >= 0:
                    file_matches.append({
                        "line": i,
                        "col": col + 1,
                        "content": line.strip()[:200]
                    })
                    total += 1
            if file_matches:
                results.append({"file": rel, "matches": file_matches})
        except: continue

    return jsonify({"results": results, "total": total, "truncated": truncated})


# ══════════════════════════════════════════════════════════════════════════════
# FILE OPERATION HELPERS (AI temps réel) — Claude Code / Cursor level
# ══════════════════════════════════════════════════════════════════════════════
#
# Cette section est le coeur du système d'édition IA. Elle contient:
# 1. Regex de parsing des blocs file ops dans la réponse IA
# 2. Helpers sécurisés: hash, binary detection, atomic write, validation
# 3. Undo stack (Redis + fallback mémoire)
# 4. _execute_file_ops: exécute les ops dans l'ordre du document (pas l'ordre regex)
# 5. PatchEngine: singleton par uid avec concurrence optimiste + file locking
# 6. Watcher: détection des changements externes (watchdog ou polling)
# 7. Routes API: /api/dev/edit/* + /api/dev/chat (streaming IA avec file ops)
#
# Codes d'erreur: PATH_FORBIDDEN, AMBIGUOUS_MATCH, NOT_FOUND, CONFLICT,
#                 VALIDATION_FAILED, PERMISSION_DENIED, ALREADY_EXISTS,
#                 IO_ERROR, BINARY_CONTENT, UNDO_EMPTY, QUOTA_EXCEEDED, UNKNOWN

import fcntl as _fcntl_mod

# ── Configuration ────────────────────────────────────────────

_UNDO_MAX = 50            # max undo entries per uid
_UNDO_TTL = 86400         # 24h
_LOCK_TIMEOUT = 5.0       # seconds to acquire file lock
_LOCK_POLL = 0.05         # poll interval for lock
_ATOMIC_RETRIES = 3       # retries on EBUSY/EPERM
_ATOMIC_BACKOFF = 0.05    # base backoff
_CHUNK_SIZE = 65536       # 64 KB chunks for hashing/streaming
_MAX_UNDO_FILE_SIZE = 5 * 1024 * 1024  # 5 MB — skip undo for larger files

# Regex pour parser les blocs file ops dans la réponse IA
_RE_FILEBLOCK = _re.compile(
    r'```(\w+)\s+filepath:([^\n]+?)\s*\n(.*?)```',
    _re.DOTALL
)
_RE_FILEDEL = _re.compile(
    r'\[FILE_DELETE\](.*?)\[/FILE_DELETE\]',
    _re.DOTALL
)
_RE_EDITBLOCK = _re.compile(
    r'```EDIT:([^\n`]+)\n<<<<<<< OLD\n([\s\S]*?)\n=======\n([\s\S]*?)\n>>>>>>> NEW\n```',
    _re.DOTALL
)
_RE_FILEBLOCK_OLD = _re.compile(
    r'```FILE:([^\n`]+)\n([\s\S]*?)```',
    _re.DOTALL
)
_RE_RENAMEBLOCK = _re.compile(
    r'\[FILE_RENAME\]([^\n]+?)\s*→\s*([^\n]+?)\[/FILE_RENAME\]',
    _re.DOTALL
)
_WORKSPACE_TMP = ".tmp-"


# ── Hash + Binary Detection ─────────────────────────────────

def _sha256_file(target):
    """SHA256 hex d'un fichier (streaming, None si inexistant)."""
    try:
        h = hashlib.sha256()
        with open(target, "rb") as f:
            for chunk in iter(lambda: f.read(_CHUNK_SIZE), b""):
                h.update(chunk)
        return h.hexdigest()
    except (FileNotFoundError, OSError):
        return None


def _sha256_content(content):
    """SHA256 hex d'une string (encodée UTF-8 pour cohérence du hash)."""
    if isinstance(content, str):
        return hashlib.sha256(content.encode("utf-8")).hexdigest()
    return hashlib.sha256(content).hexdigest()


def _is_binary(content):
    """Détecte si le contenu est binaire (présence de byte nul dans les 8KB)."""
    if isinstance(content, str):
        content = content.encode("utf-8", errors="replace")
    if not content:
        return False
    return b'\x00' in content[:8192]


def _detect_encoding(raw):
    """Détecte l'encodage et les fins de ligne.
    Returns: (encoding, has_bom, line_ending)
    """
    if not raw:
        return "utf-8", False, os.linesep
    # BOM detection
    has_bom = False
    if raw.startswith(b'\xef\xbb\xbf'):
        encoding = "utf-8-sig"
        has_bom = True
    elif raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        encoding = "utf-16"
        has_bom = True
    else:
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "latin-1"  # always succeeds
    # Line ending detection
    try:
        decoded = raw.decode(encoding, errors="replace")
    except Exception:
        decoded = raw.decode("latin-1", errors="replace")
    if '\r\n' in decoded:
        line_ending = '\r\n'
    elif '\r' in decoded:
        line_ending = '\r'
    else:
        line_ending = '\n'
    return encoding, has_bom, line_ending


# ── Validation ──────────────────────────────────────────────

def _validate_content(target, content):
    """Validation syntaxique post-écriture (avant rename final).
    Returns: (ok, error_message)
    """
    ext = target.suffix.lower()
    if ext == ".json":
        try:
            json.loads(content)
        except json.JSONDecodeError as e:
            return False, f"JSON invalide: {e.msg} (ligne {e.lineno})"
    elif ext == ".py":
        try:
            compile(content, str(target), "exec")
        except SyntaxError as e:
            return False, f"Syntaxe Python: {e.msg} (ligne {e.lineno})"
    elif ext in (".yaml", ".yml"):
        try:
            import yaml
            yaml.safe_load(content)
        except ImportError:
            pass  # PyYAML pas installé — skip
        except Exception as e:
            return False, f"YAML invalide: {e}"
    elif ext in (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"):
        # Validation JS via node --check (si Node.js installé)
        try:
            with tempfile.NamedTemporaryFile(suffix=".js", delete=False, mode="w",
                                             encoding="utf-8") as f:
                f.write(content)
                fpath = f.name
            try:
                result = subprocess.run(
                    ["node", "--check", fpath],
                    capture_output=True, text=True, timeout=10,
                )
                if result.returncode != 0:
                    return False, f"JS/TS invalide: {result.stderr.strip()}"
            finally:
                try:
                    os.unlink(fpath)
                except OSError:
                    pass
        except FileNotFoundError:
            pass  # node pas installé — skip validation
        except subprocess.TimeoutExpired:
            return False, "Validation JS/TS timeout"
        except Exception as e:
            return False, f"Validation JS/TS échouée: {e}"
    return True, None


# ── Atomic Write ─────────────────────────────────────────────

def _atomic_write(target, content, encoding="utf-8", line_ending=None,
                   preserve_mode=True, validate=True,
                   retries=_ATOMIC_RETRIES, backoff=_ATOMIC_BACKOFF):
    """Écriture atomique crash-safe.

    1. Valide le contenu AVANT d'écrire (économise les I/O si invalide)
    2. Écrit dans .tmp-<uuid> sur le même filesystem
    3. Préserve les permissions du fichier original
    4. os.replace() atomique (POSIX) vers la cible
    5. Retry avec backoff exponentiel sur EBUSY/EPERM

    Returns: (ok, error_code, error_message)
    """
    tmp = None
    original_mode = None
    try:
        # 1) Validation AVANT écriture
        if validate:
            ok, vmsg = _validate_content(target, content)
            if not ok:
                return False, ErrorCodes['VALIDATION_FAILED'], vmsg

        # 2) Préserver les permissions originales
        if preserve_mode and target.exists():
            try:
                original_mode = target.stat().st_mode
            except OSError:
                pass

        # 3) Normaliser les fins de ligne
        write_content = content
        if line_ending and line_ending != '\n':
            write_content = (
                write_content
                .replace('\r\n', '\n')
                .replace('\r', '\n')
                .replace('\n', line_ending)
            )

        # 4) Écrire dans le fichier temporaire
        tmp = target.parent / f"{_WORKSPACE_TMP}{uuid.uuid4().hex}"
        tmp.write_bytes(write_content.encode(encoding, errors="replace"))

        # 5) Préserver les permissions sur le tmp
        if original_mode is not None:
            try:
                os.chmod(str(tmp), original_mode & 0o7777)
            except OSError:
                pass

        # 6) Rename atomique avec retry
        last_err = None
        for i in range(retries):
            try:
                os.replace(str(tmp), str(target))
                tmp = None  # consommé
                return True, None, None
            except (OSError, PermissionError) as e:
                last_err = e
                # EACCES=13, EBUSY=16, EPERM=1
                if i < retries - 1 and e.errno in (1, 13, 16):
                    time.sleep(backoff * (2 ** i))
                    continue
                raise

        return False, ErrorCodes['PERMISSION_DENIED'], f"Écriture échouée après {retries} essais: {last_err}"

    except CodedError as e:
        return False, e.code, e.message
    except OSError as e:
        return False, ErrorCodes['PERMISSION_DENIED'], f"OSError: {e}"
    except Exception as e:
        return False, ErrorCodes.get('IO_ERROR', 'IO_ERROR'), f"Erreur écriture: {e}"
    finally:
        # Cleanup du tmp si toujours présent (crash pendant write/replace)
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass


# ── File Locking (cross-process) ────────────────────────────

class _FileLock:
    """Verrou exclusif cross-process via fcntl.flock sur un fichier .lock.

    Usage:
        with _FileLock(target_path, timeout=5.0):
            # read, modify, write atomically
    """

    def __init__(self, target, timeout=_LOCK_TIMEOUT, poll=_LOCK_POLL):
        self.target = target
        self.timeout = timeout
        self.poll = poll
        self._fd = None
        self._lockfile = None

    def __enter__(self):
        lockfile = self.target.parent / f".{self.target.name}.lock"
        self._lockfile = lockfile
        start = time.time()
        last_err = None
        while True:
            try:
                self._fd = open(lockfile, "a+")
                _fcntl_mod.flock(self._fd.fileno(), _fcntl_mod.LOCK_EX | _fcntl_mod.LOCK_NB)
                return self
            except (OSError, IOError) as e:
                last_err = e
                if self._fd:
                    try:
                        self._fd.close()
                    except Exception:
                        pass
                    self._fd = None
                if time.time() - start > self.timeout:
                    raise CodedError(
                        ErrorCodes['PERMISSION_DENIED'],
                        f"Verrouillage échoué sur {self.target.name} "
                        f"(timeout {self.timeout}s): {last_err}"
                    )
                time.sleep(self.poll)

    def __exit__(self, *args):
        if self._fd:
            try:
                _fcntl_mod.flock(self._fd.fileno(), _fcntl_mod.LOCK_UN)
            except Exception:
                pass
            try:
                self._fd.close()
            except Exception:
                pass
            self._fd = None


# Per-uid threading locks (sérialise les ops dans le même process)
_thread_locks = {}
_thread_locks_guard = threading.Lock()

def _get_thread_lock(uid):
    """Retourne un verrou threading par uid."""
    with _thread_locks_guard:
        if uid not in _thread_locks:
            _thread_locks[uid] = threading.Lock()
        return _thread_locks[uid]

# Alias public pour compatibilité API
FileLock = _FileLock


# ── Undo Stack (Redis + fallback mémoire) ───────────────────

_redis_client = None
_redis_lock = threading.Lock()
_undo_fallback = {}
_undo_fallback_lock = threading.Lock()

def _get_redis():
    """Retourne un client Redis partagé (lazy init). Fallback mémoire si indisponible."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client if _redis_client is not False else None
    with _redis_lock:
        if _redis_client is not None:
            return _redis_client if _redis_client is not False else None
        try:
            import redis as _rd
            _redis_client = _rd.Redis(
                host="127.0.0.1", port=6379, db=1,
                decode_responses=True, socket_timeout=5,
                socket_connect_timeout=5,
            )
            _redis_client.ping()
        except Exception as e:
            print(f"[UNDO] Redis indisponible, fallback mémoire: {e}")
            _redis_client = False  # sentinel
        return _redis_client if _redis_client is not False else None


def _undo_key(uid):
    return f"samagent_undo:{uid}"


def _push_undo(uid, path, content_before, content_after, op_type="edit", extra=None):
    """Push une opération dans la pile undo. Redis en primaire, fallback mémoire."""
    if content_before == content_after:
        return
    entry = {
        "path": path,
        "before": content_before,
        "after": content_after,
        "type": op_type,
        "ts": time.time(),
    }
    if extra:
        entry.update(extra)
    serialized = json.dumps(entry, ensure_ascii=False)
    try:
        r = _get_redis()
        if r:
            key = _undo_key(uid)
            r.lpush(key, serialized)
            r.ltrim(key, 0, _UNDO_MAX - 1)
            r.expire(key, _UNDO_TTL)
            return
    except Exception as e:
        print(f"[UNDO] Redis push échoué, fallback mémoire: {e}")
    with _undo_fallback_lock:
        stack = _undo_fallback.setdefault(uid, [])
        stack.insert(0, serialized)
        if len(stack) > _UNDO_MAX:
            stack[:] = stack[:_UNDO_MAX]


def _pop_undo(uid):
    """Pop la dernière opération undo. Redis en primaire, fallback mémoire."""
    try:
        r = _get_redis()
        if r:
            raw = r.lpop(_undo_key(uid))
            if raw:
                return json.loads(raw)
            return None
    except Exception as e:
        print(f"[UNDO] Redis pop échoué, fallback mémoire: {e}")
    with _undo_fallback_lock:
        stack = _undo_fallback.get(uid)
        if not stack:
            return None
        raw = stack.pop(0)
        return json.loads(raw)


def _undo_count(uid):
    """Nombre d'opérations dans la pile undo."""
    try:
        r = _get_redis()
        if r:
            return int(r.llen(_undo_key(uid)))
    except Exception:
        pass
    with _undo_fallback_lock:
        return len(_undo_fallback.get(uid, []))


def _file_result(success, path, **kw):
    """Construit un EditResult standardisé."""
    r = {"success": success, "path": path}
    if "hash_before" in kw:
        r["hashBefore"] = kw.pop("hash_before")
    if "hash_after" in kw:
        r["hashAfter"] = kw.pop("hash_after")
    if "error" in kw:
        r["error"] = kw["error"]
    return r

# Alias pour compatibilité API
_result = _file_result


def _err(code, message):
    return {"code": code, "message": message}


# ── File Operations Execution (AI response parsing) ─────────

def _execute_file_ops(uid, text, done_set):
    """Parse text for file operations and execute them with atomic writes,
    hash verification, undo tracking, and validation.

    IMPORTANT: Les ops sont exécutées dans l'ORDRE DU DOCUMENT (pas l'ordre regex)
    pour gérer correctement les ops dépendantes (ex: rename puis edit).

    Returns list of (event_type, path, extra_dict).
    """
    events = []
    ws = _workspace_dir(uid)

    # Collecter tous les matches avec leur position
    matches = []
    for m in _RE_FILEBLOCK.finditer(text):
        matches.append((m.start(), "create_rewrite", m))
    for m in _RE_EDITBLOCK.finditer(text):
        matches.append((m.start(), "edit", m))
    for m in _RE_FILEBLOCK_OLD.finditer(text):
        matches.append((m.start(), "create_only", m))
    for m in _RE_FILEDEL.finditer(text):
        matches.append((m.start(), "delete", m))
    for m in _RE_RENAMEBLOCK.finditer(text):
        matches.append((m.start(), "rename", m))

    # Trier par position (ordre du document)
    matches.sort(key=lambda x: x[0])

    for pos, op_type, m in matches:
        if pos in done_set:
            continue
        done_set.add(pos)

        if op_type == "create_rewrite":
            path = m.group(2).strip()
            content = m.group(3)
            if not path:
                continue
            if _is_binary(content):
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['BINARY_CONTENT'], "Contenu binaire"))))
                continue
            target = _safe_workspace_path(uid, path)
            if target is None:
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['PATH_FORBIDDEN'], "Chemin invalide"))))
                continue
            # Si le fichier existe → réécriture; sinon → création
            if target.exists():
                try:
                    raw = target.read_bytes()
                    if _is_binary(raw):
                        events.append(("file_error", path, _file_result(False, path,
                            error=_err(ErrorCodes['BINARY_CONTENT'], "Fichier binaire"))))
                        continue
                    encoding, _, line_ending = _detect_encoding(raw)
                    current = raw.decode(encoding, errors="replace")
                    hash_before = _sha256_content(current)
                    with _FileLock(target):
                        ok, code, msg = _atomic_write(target, content,
                                                      encoding=encoding, line_ending=line_ending)
                    if ok:
                        _push_undo(uid, path, current, content, "edit")
                        hash_after = _sha256_content(content)
                        events.append(("file_edited", path, _file_result(True, path,
                            hash_before=hash_before, hash_after=hash_after)))
                    else:
                        events.append(("file_error", path, _file_result(False, path,
                            error=_err(code, msg))))
                except Exception as e:
                    events.append(("file_error", path, _file_result(False, path,
                        error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), str(e)))))
            else:
                # Création
                target.parent.mkdir(parents=True, exist_ok=True)
                with _FileLock(target):
                    ok, code, msg = _atomic_write(target, content)
                if ok:
                    hash_after = _sha256_content(content)
                    _push_undo(uid, path, None, content, "create")
                    events.append(("file_created", path, _file_result(True, path,
                        hash_after=hash_after)))
                else:
                    events.append(("file_error", path, _file_result(False, path,
                        error=_err(code, msg))))

        elif op_type == "edit":
            p = m.group(1).strip()
            old_snippet = m.group(2)
            new_snippet = m.group(3)
            if not p:
                continue
            target = _safe_workspace_path(uid, p)
            if target is None or not target.exists():
                events.append(("file_error", p, _file_result(False, p,
                    error=_err(ErrorCodes['NOT_FOUND'], "Fichier introuvable"))))
                continue
            try:
                raw = target.read_bytes()
                if _is_binary(raw):
                    events.append(("file_error", p, _file_result(False, p,
                        error=_err(ErrorCodes['BINARY_CONTENT'], "Fichier binaire"))))
                    continue
                encoding, _, line_ending = _detect_encoding(raw)
                old_content = raw.decode(encoding, errors="replace")
                occ = old_content.count(old_snippet)
                if occ != 1:
                    msg = "old_str non trouvé" if occ == 0 else f"old_str trouvé {occ} fois (attendu 1)"
                    events.append(("file_error", p, _file_result(False, p,
                        error=_err(ErrorCodes['AMBIGUOUS_MATCH'], msg))))
                    continue
                new_content = old_content.replace(old_snippet, new_snippet, 1)
                hash_before = _sha256_content(old_content)
                with _FileLock(target):
                    ok, code, msg = _atomic_write(target, new_content,
                                                  encoding=encoding, line_ending=line_ending)
                if not ok:
                    events.append(("file_error", p, _file_result(False, p,
                        error=_err(code, msg), hash_before=hash_before)))
                    continue
                hash_after = _sha256_content(new_content)
                _push_undo(uid, p, old_content, new_content, "edit")
                events.append(("file_edited", p, _file_result(True, p,
                    hash_before=hash_before, hash_after=hash_after)))
            except Exception as e:
                events.append(("file_error", p, _file_result(False, p,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), str(e)))))

        elif op_type == "create_only":
            path = m.group(1).strip()
            content = m.group(2)
            if not path:
                continue
            if _is_binary(content):
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['BINARY_CONTENT'], "Contenu binaire"))))
                continue
            target = _safe_workspace_path(uid, path)
            if target is None:
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['PATH_FORBIDDEN'], "Chemin invalide"))))
                continue
            if target.exists():
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['ALREADY_EXISTS'], "Fichier existe déjà"))))
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with _FileLock(target):
                ok, code, msg = _atomic_write(target, content)
            if not ok:
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(code, msg))))
                continue
            hash_after = _sha256_content(content)
            _push_undo(uid, path, None, content, "create")
            events.append(("file_created", path, _file_result(True, path,
                hash_after=hash_after)))

        elif op_type == "delete":
            path = m.group(1).strip()
            if not path:
                continue
            target = _safe_workspace_path(uid, path)
            if target is None:
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['PATH_FORBIDDEN'], "Chemin invalide"))))
                continue
            if not target.exists():
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes['NOT_FOUND'], "Fichier introuvable"))))
                continue
            trash = ws / ".trash"
            trash.mkdir(parents=True, exist_ok=True)
            trash_path = trash / f"{target.name}.{int(time.time())}.{uuid.uuid4().hex[:8]}"
            content_before = None
            try:
                with _FileLock(target):
                    if target.is_dir():
                        content_before = "__DIR__"
                        shutil.copytree(target, trash_path)
                        shutil.rmtree(target)
                    else:
                        # Lire le contenu pour undo (si pas trop gros et pas binaire)
                        try:
                            if target.stat().st_size < _MAX_UNDO_FILE_SIZE:
                                raw = target.read_bytes()
                                if not _is_binary(raw):
                                    encoding, _, _ = _detect_encoding(raw)
                                    content_before = raw.decode(encoding, errors="replace")
                                else:
                                    content_before = "__BINARY__"
                        except OSError:
                            pass
                        shutil.copy2(target, trash_path)
                        target.unlink()
                _push_undo(uid, path, content_before, None, "delete",
                          extra={"trash_path": str(trash_path.relative_to(ws))})
                events.append(("file_deleted", path, _file_result(True, path)))
            except Exception as e:
                events.append(("file_error", path, _file_result(False, path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"DELETE_FAILED: {e}"))))

        elif op_type == "rename":
            src_path = m.group(1).strip()
            dst_path = m.group(2).strip()
            if not src_path or not dst_path:
                continue
            target_src = _safe_workspace_path(uid, src_path)
            target_dst = _safe_workspace_path(uid, dst_path)
            if target_src is None or target_dst is None:
                events.append(("file_error", src_path, _file_result(False, src_path,
                    error=_err(ErrorCodes['PATH_FORBIDDEN'], "Chemin invalide"))))
                continue
            if not target_src.exists():
                events.append(("file_error", src_path, _file_result(False, src_path,
                    error=_err(ErrorCodes['NOT_FOUND'], "Source introuvable"))))
                continue
            if target_dst.exists():
                events.append(("file_error", dst_path, _file_result(False, dst_path,
                    error=_err(ErrorCodes['ALREADY_EXISTS'], "Destination existe déjà"))))
                continue
            # Lire le contenu pour undo (si fichier texte et pas trop gros)
            content_before = None
            if target_src.is_file():
                try:
                    if target_src.stat().st_size < _MAX_UNDO_FILE_SIZE:
                        raw = target_src.read_bytes()
                        if not _is_binary(raw):
                            encoding, _, _ = _detect_encoding(raw)
                            content_before = raw.decode(encoding, errors="replace")
                except OSError:
                    pass
            try:
                with _FileLock(target_src):
                    target_dst.parent.mkdir(parents=True, exist_ok=True)
                    with _FileLock(target_dst):
                        try:
                            os.replace(str(target_src), str(target_dst))
                        except OSError:
                            # Cross-filesystem fallback
                            shutil.move(str(target_src), str(target_dst))
                _push_undo(uid, src_path, content_before, None, "rename",
                          extra={"new_path": dst_path, "old_path": src_path})
                events.append(("file_renamed", dst_path, _file_result(True, dst_path)))
            except Exception as e:
                events.append(("file_error", src_path, _file_result(False, src_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"RENAME_FAILED: {e}"))))

    return events


def _clean_op_text(text):
    """Remove file operation markers from text for display."""
    t = _RE_FILEBLOCK.sub(r'```\1\n\3```', text)
    t = _RE_EDITBLOCK.sub("", t)
    t = _RE_FILEBLOCK_OLD.sub("", t)
    t = _RE_FILEDEL.sub("", t)
    t = _RE_RENAMEBLOCK.sub("", t)
    return t


# ══════════════════════════════════════════════════════════════════════════════
# UNDO API — route legacy (délègue à PatchEngine)
# ══════════════════════════════════════════════════════════════════════════════

@dev_bp.route("/api/dev/undo", methods=["POST"])
def dev_undo():
    """Annule la dernière opération fichier de l'IA.
    Gère création, édition, suppression et renommage."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    result = PatchEngine.get(uid).undo()
    return jsonify(result), 200 if result["success"] else 400


# ══════════════════════════════════════════════════════════════════════════════
# PATCHENGINE — Singleton per UID, Optimistic Concurrency, Undo, Validation
# ══════════════════════════════════════════════════════════════════════════════

class PatchEngine:
    """Moteur d'édition de fichiers workspace niveau Claude Code / Cursor.

    Caractéristiques:
    - Singleton par uid (undo stack et hash cache persistants entre requêtes)
    - Concurrence optimiste via hash SHA-256
    - Écriture atomique crash-safe (préserve encodage + permissions + fins de ligne)
    - Validation syntaxique avant rename
    - File locking cross-process (fcntl.flock)
    - Undo persistant (Redis + fallback mémoire)
    - Trash pour suppression (pas de suppression définitive)
    """

    _instances = {}
    _instances_lock = threading.Lock()

    @classmethod
    def get(cls, uid):
        """Récupère ou crée le singleton PatchEngine pour cet uid."""
        with cls._instances_lock:
            if uid not in cls._instances:
                cls._instances[uid] = cls(uid)
            return cls._instances[uid]

    @classmethod
    def invalidate(cls, uid):
        """Invalide le hash cache pour un uid (sur changement externe)."""
        with cls._instances_lock:
            inst = cls._instances.get(uid)
            if inst:
                with inst._cache_lock:
                    inst._hash_cache.clear()

    def __init__(self, uid):
        self.uid = uid
        self._hash_cache = {}
        self._cache_lock = threading.Lock()
        self._op_lock = _get_thread_lock(uid)

    # ── Hash Cache ──────────────────────────────────────────

    def _cached_hash(self, target):
        with self._cache_lock:
            return self._hash_cache.get(str(target))

    def _set_cached_hash(self, target, h):
        with self._cache_lock:
            if h is None:
                self._hash_cache.pop(str(target), None)
            else:
                self._hash_cache[str(target)] = h

    def invalidate_hash(self, rel_path):
        """Invalide le hash cache pour un chemin (sur changement externe)."""
        try:
            target = _resolve_path(self.uid, rel_path)
            self._set_cached_hash(target, None)
        except CodedError:
            pass

    def invalidate_all(self):
        """Invalide tout le cache (sur watcher mass change)."""
        with self._cache_lock:
            self._hash_cache.clear()

    # ── Core Operations ─────────────────────────────────────

    def _result(self, success, path, hash_before=None, hash_after=None, error=None):
        r = {"success": success, "path": path,
             "hashBefore": hash_before, "hashAfter": hash_after}
        if error:
            r["error"] = error
        return r

    def patch(self, rel_path, old_str, new_str, expected_hash=None):
        """Remplace old_str par new_str. Erreur si old_str absent ou >1 fois.
        Erreur si expected_hash fourni et ne correspond pas."""
        with self._op_lock:
            try:
                target = _resolve_path(self.uid, rel_path)
            except CodedError as e:
                return self._result(False, rel_path,
                    error=_err(e.code, e.message))

            if not target.exists() or not target.is_file():
                return self._result(False, rel_path,
                    error=_err(ErrorCodes['NOT_FOUND'], "Fichier introuvable"))

            try:
                with _FileLock(target):
                    # 1) Lire avec détection d'encodage
                    raw = target.read_bytes()
                    if _is_binary(raw):
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes['BINARY_CONTENT'],
                                       "Fichier binaire — patch non supporté"))
                    encoding, has_bom, line_ending = _detect_encoding(raw)
                    content = raw.decode(encoding, errors="replace")

                    # 2) Hash avant
                    hash_before = _sha256_content(content)

                    # 3) Concurrence optimiste
                    if expected_hash and hash_before != expected_hash:
                        return self._result(False, rel_path, hash_before,
                            error=_err(ErrorCodes['CONFLICT'],
                                       "Hash mismatch: fichier modifié extérieurement"))

                    # 4) Compter les occurrences
                    occurrences = content.count(old_str)
                    if occurrences == 0:
                        return self._result(False, rel_path, hash_before,
                            error=_err(ErrorCodes['AMBIGUOUS_MATCH'],
                                       "old_str non trouvé dans le fichier"))
                    if occurrences > 1:
                        return self._result(False, rel_path, hash_before,
                            error=_err(ErrorCodes['AMBIGUOUS_MATCH'],
                                       f"old_str trouvé {occurrences} fois (attendu 1)"))

                    # 5) Appliquer le remplacement
                    new_content = content.replace(old_str, new_str, 1)

                    # 6) Écriture atomique (préserve encodage + fins de ligne)
                    ok, code, msg = _atomic_write(target, new_content,
                                                  encoding=encoding,
                                                  line_ending=line_ending)
                    if not ok:
                        return self._result(False, rel_path, hash_before,
                            error=_err(code, msg))

                    # 7) Hash après + cache
                    hash_after = _sha256_content(new_content)
                    self._set_cached_hash(target, hash_after)

                    # 8) Undo
                    _push_undo(self.uid, rel_path, content, new_content, "edit")

                    return self._result(True, rel_path, hash_before, hash_after)

            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))
            except Exception as e:
                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"Patch échoué: {e}"))

    def create(self, rel_path, content):
        """Crée un nouveau fichier. Erreur s'il existe déjà.
        Crée les dossiers parents si nécessaire."""
        with self._op_lock:
            try:
                target = _resolve_path(self.uid, rel_path)
            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))

            if target.exists():
                return self._result(False, rel_path,
                    error=_err(ErrorCodes['ALREADY_EXISTS'], "Le fichier existe déjà"))

            # Vérifier le contenu binaire
            if _is_binary(content if isinstance(content, bytes)
                         else content.encode("utf-8", errors="replace")):
                return self._result(False, rel_path,
                    error=_err(ErrorCodes['BINARY_CONTENT'], "Contenu binaire non supporté"))

            # Vérifier le quota
            size = len(content.encode("utf-8", errors="replace")) if isinstance(content, str) else len(content)
            if _dev_used(self.uid) + size > DEV_QUOTA:
                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('QUOTA_EXCEEDED', 'QUOTA_EXCEEDED'),
                               "Quota dépassé"))

            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with _FileLock(target):
                    # Re-check après lock (race condition)
                    if target.exists():
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes['ALREADY_EXISTS'],
                                       "Fichier créé concurrentiellement"))
                    ok, code, msg = _atomic_write(target, content, validate=True)
                    if not ok:
                        return self._result(False, rel_path, error=_err(code, msg))
                    hash_after = _sha256_content(content)
                    self._set_cached_hash(target, hash_after)
                    _push_undo(self.uid, rel_path, None, content, "create")
                    return self._result(True, rel_path, None, hash_after)
            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))
            except Exception as e:
                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"Create échoué: {e}"))

    def delete(self, rel_path):
        """Déplace le fichier vers .trash/ (pas de suppression définitive)."""
        with self._op_lock:
            try:
                target = _resolve_path(self.uid, rel_path)
            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))

            if not target.exists():
                return self._result(False, rel_path,
                    error=_err(ErrorCodes['NOT_FOUND'], "Fichier introuvable"))

            try:
                with _FileLock(target):
                    if not target.exists():
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes['NOT_FOUND'],
                                       "Fichier supprimé concurrentiellement"))
                    hash_before = _sha256_file(target) if target.is_file() else None
                    # Lire le contenu pour undo
                    content_before = None
                    if target.is_file():
                        try:
                            if target.stat().st_size < _MAX_UNDO_FILE_SIZE:
                                raw = target.read_bytes()
                                if not _is_binary(raw):
                                    encoding, _, _ = _detect_encoding(raw)
                                    content_before = raw.decode(encoding, errors="replace")
                                else:
                                    content_before = "__BINARY__"
                        except OSError:
                            pass
                    # Déplacer vers .trash/
                    trash = _workspace_dir(self.uid) / ".trash"
                    trash.mkdir(parents=True, exist_ok=True)
                    trash_name = f"{target.name}.{int(time.time())}.{uuid.uuid4().hex[:8]}"
                    trash_path = trash / trash_name
                    shutil.move(str(target), str(trash_path))
                    self._set_cached_hash(target, None)
                    _push_undo(self.uid, rel_path, content_before, None, "delete",
                              extra={"trash_path": str(trash_path.relative_to(_workspace_dir(self.uid)))})
                    return self._result(True, rel_path, hash_before, None)
            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))
            except Exception as e:
                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"Delete échoué: {e}"))

    # Alias pour compatibilité avec le spec (remove = delete)
    remove = delete

    def rename(self, old_rel_path, new_rel_path):
        """Renomme un fichier. Erreur si la destination existe déjà."""
        with self._op_lock:
            try:
                old_target = _resolve_path(self.uid, old_rel_path)
                new_target = _resolve_path(self.uid, new_rel_path)
            except CodedError as e:
                return self._result(False, old_rel_path, error=_err(e.code, e.message))

            if not old_target.exists():
                return self._result(False, old_rel_path,
                    error=_err(ErrorCodes['NOT_FOUND'], "Source introuvable"))
            if new_target.exists():
                return self._result(False, new_rel_path,
                    error=_err(ErrorCodes['ALREADY_EXISTS'], "Destination existe déjà"))

            # Lire le contenu pour undo
            content_before = None
            if old_target.is_file():
                try:
                    if old_target.stat().st_size < _MAX_UNDO_FILE_SIZE:
                        raw = old_target.read_bytes()
                        if not _is_binary(raw):
                            encoding, _, _ = _detect_encoding(raw)
                            content_before = raw.decode(encoding, errors="replace")
                except OSError:
                    pass

            try:
                with _FileLock(old_target):
                    if not old_target.exists():
                        return self._result(False, old_rel_path,
                            error=_err(ErrorCodes['NOT_FOUND'],
                                       "Source supprimée concurrentiellement"))
                    if new_target.exists():
                        return self._result(False, new_rel_path,
                            error=_err(ErrorCodes['ALREADY_EXISTS'],
                                       "Destination créée concurrentiellement"))
                    new_target.parent.mkdir(parents=True, exist_ok=True)
                    with _FileLock(new_target):
                        try:
                            os.replace(str(old_target), str(new_target))
                        except OSError:
                            shutil.move(str(old_target), str(new_target))
                        self._set_cached_hash(old_target, None)
                        self._set_cached_hash(new_target, None)
                        _push_undo(self.uid, old_rel_path, content_before, None, "rename",
                                  extra={"new_path": new_rel_path, "old_path": old_rel_path})
                        return self._result(True, new_rel_path, None, None)
            except CodedError as e:
                return self._result(False, old_rel_path, error=_err(e.code, e.message))
            except Exception as e:
                return self._result(False, old_rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"Rename échoué: {e}"))

    def undo(self):
        """Annule la dernière opération fichier.
        Gère création, édition, suppression et renommage."""
        with self._op_lock:
            entry = _pop_undo(self.uid)
            if not entry:
                return self._result(False, "",
                    error=_err(ErrorCodes.get('UNDO_EMPTY', 'UNDO_EMPTY'), "Rien à annuler"))

            rel_path = entry.get("path", "")
            content_before = entry.get("before")
            content_after = entry.get("after")
            op_type = entry.get("type", "edit")

            if not rel_path:
                return self._result(False, "",
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), "Undo: chemin manquant"))

            try:
                target = _resolve_path(self.uid, rel_path)

                # Cas 1: create → undo = delete (vers trash)
                if op_type == "create" and content_before is None and content_after is not None:
                    if target.exists():
                        with _FileLock(target):
                            trash = _workspace_dir(self.uid) / ".trash"
                            trash.mkdir(parents=True, exist_ok=True)
                            trash_name = f"{target.name}.undo.{int(time.time())}.{uuid.uuid4().hex[:8]}"
                            shutil.move(str(target), str(trash / trash_name))
                            self._set_cached_hash(target, None)
                    return self._result(True, rel_path, None, None)

                # Cas 2: delete → undo = restore
                if op_type == "delete" and content_before is not None and content_after is None:
                    if content_before == "__DIR__":
                        target.mkdir(parents=True, exist_ok=True)
                        return self._result(True, rel_path, None, None)
                    elif content_before == "__BINARY__":
                        # Restaurer depuis trash si possible
                        trash_rel = entry.get("trash_path")
                        if trash_rel:
                            trash_path = _workspace_dir(self.uid) / trash_rel
                            if trash_path.exists():
                                target.parent.mkdir(parents=True, exist_ok=True)
                                with _FileLock(target):
                                    shutil.move(str(trash_path), str(target))
                                self._set_cached_hash(target, None)
                                return self._result(True, rel_path, None, None)
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'),
                                       "Undo: fichier binaire introuvable dans trash"))
                    else:
                        # Restaurer le contenu texte
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with _FileLock(target):
                            ok, code, msg = _atomic_write(target, content_before, validate=False)
                            if not ok:
                                return self._result(False, rel_path,
                                    error=_err(code, f"Undo restore échoué: {msg}"))
                        hash_after = _sha256_content(content_before)
                        self._set_cached_hash(target, hash_after)
                        return self._result(True, rel_path, None, hash_after)

                # Cas 3: rename → undo = rename back
                if op_type == "rename":
                    new_path = entry.get("new_path", rel_path)
                    try:
                        new_target = _resolve_path(self.uid, new_path)
                    except CodedError:
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'),
                                       "Undo rename: chemin invalide"))
                    if not new_target.exists():
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes['NOT_FOUND'],
                                       f"Undo rename: {new_path} introuvable"))
                    with _FileLock(new_target):
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if target.exists():
                            return self._result(False, rel_path,
                                error=_err(ErrorCodes['ALREADY_EXISTS'],
                                           f"Undo rename: {rel_path} existe déjà"))
                        try:
                            os.replace(str(new_target), str(target))
                        except OSError:
                            shutil.move(str(new_target), str(target))
                        self._set_cached_hash(new_target, None)
                        self._set_cached_hash(target, None)
                    return self._result(True, rel_path, None, None)

                # Cas 4: edit → undo = restore before
                if op_type == "edit" and content_before is not None:
                    if not target.exists():
                        return self._result(False, rel_path,
                            error=_err(ErrorCodes['NOT_FOUND'],
                                       "Fichier supprimé — undo impossible"))
                    with _FileLock(target):
                        raw = target.read_bytes()
                        if _is_binary(raw):
                            return self._result(False, rel_path,
                                error=_err(ErrorCodes['BINARY_CONTENT'],
                                           "Fichier devenu binaire"))
                        encoding, _, line_ending = _detect_encoding(raw)
                        ok, code, msg = _atomic_write(target, content_before,
                                                      encoding=encoding,
                                                      line_ending=line_ending, validate=True)
                        if not ok:
                            return self._result(False, rel_path,
                                error=_err(code, f"Undo write échoué: {msg}"))
                    hash_after = _sha256_content(content_before)
                    self._set_cached_hash(target, hash_after)
                    return self._result(True, rel_path, None, hash_after)

                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'),
                               "Undo: type d'opération inconnu"))

            except CodedError as e:
                return self._result(False, rel_path, error=_err(e.code, e.message))
            except Exception as e:
                return self._result(False, rel_path,
                    error=_err(ErrorCodes.get('UNKNOWN', 'UNKNOWN'), f"Undo échoué: {e}"))


# ============================================================================
# MODULE API: functions matching the spec
# ============================================================================

def patch(uid, path, old_str, new_str, expected_hash=None):
    """API publique: patch un fichier."""
    return PatchEngine.get(uid).patch(path, old_str, new_str, expected_hash)

def create(uid, path, content):
    """API publique: crée un fichier."""
    return PatchEngine.get(uid).create(path, content)

def remove(uid, path):
    """API publique: supprime (vers trash) un fichier."""
    return PatchEngine.get(uid).delete(path)

def rename(uid, old_path, new_path):
    """API publique: renomme un fichier."""
    return PatchEngine.get(uid).rename(old_path, new_path)

def undo(uid):
    """API publique: annule la dernière opération."""
    return PatchEngine.get(uid).undo()


# ══════════════════════════════════════════════════════════════════════════════
# DEVAGENT — outils structurés pour LLM (Tool Calling)
# ══════════════════════════════════════════════════════════════════════════════

class DevAgent:
    """Pont entre le tool calling du LLM et le PatchEngine.

    Chaque outil est défini en JSON Schema (format OpenAI) et exécuté
    via execute(). Les résultats sont toujours des dict JSON sérialisables.
    """

    TOOLS = [
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Lire le contenu d'un fichier du workspace. Retourne le contenu et le SHA256 hash.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif dans le workspace"}
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "apply_patch",
                "description": "Remplacer un texte exact dans un fichier. Vérifie avec read_file d'abord pour obtenir le bon old_str.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif dans le workspace"},
                        "old_str": {"type": "string", "description": "Texte EXACT à remplacer (doit apparaître une seule fois)"},
                        "new_str": {"type": "string", "description": "Texte de remplacement"},
                        "expected_hash": {"type": "string", "description": "SHA256 obtenu via read_file (optionnel mais recommandé)"}
                    },
                    "required": ["path", "old_str", "new_str"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "create_file",
                "description": "Créer un nouveau fichier avec son contenu. Échoue si le fichier existe déjà.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif dans le workspace"},
                        "content": {"type": "string", "description": "Contenu du fichier"}
                    },
                    "required": ["path", "content"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "delete_file",
                "description": "Supprimer un fichier (déplacé vers .trash/, réversible via undo).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif dans le workspace"}
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "glob",
                "description": "Chercher des fichiers par motif glob dans le workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Motif glob (ex: **/*.py, src/**)"}
                    },
                    "required": ["pattern"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "grep",
                "description": "Chercher du texte dans les fichiers du workspace.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Texte ou regex à chercher"},
                        "include": {"type": "string", "description": "Filtre de fichiers (ex: *.py), optionnel"}
                    },
                    "required": ["pattern"]
                }
            }
        }
    ]

    def __init__(self, uid):
        self.uid = uid
        self.engine = PatchEngine.get(uid)

    def execute(self, name, args):
        try:
            fn = getattr(self, f"_tool_{name}", None)
            if fn:
                return fn(args)
            return {"success": False, "error": f"UNKNOWN_TOOL: {name}"}
        except CodedError as e:
            return {"success": False, "error": e.code, "message": e.message}
        except Exception as e:
            return {"success": False, "error": "EXECUTION_ERROR", "message": str(e)}

    def _tool_read_file(self, args):
        path = args.get("path", "")
        target = _safe_workspace_path(self.uid, path)
        if target is None:
            return {"success": False, "error": "PATH_FORBIDDEN", "path": path}
        if not target.exists():
            return {"success": False, "error": "NOT_FOUND", "path": path}
        content = target.read_text(encoding="utf-8", errors="replace")
        h = _sha256_file(target)
        return {"success": True, "path": path, "content": content, "hash": h, "size": len(content)}

    def _tool_apply_patch(self, args):
        result = self.engine.patch(
            args.get("path", ""),
            args.get("old_str", ""),
            args.get("new_str", ""),
            args.get("expected_hash")
        )
        if result.get("success"):
            target = _safe_workspace_path(self.uid, args.get("path", ""))
            if target and target.exists():
                verify = target.read_text(encoding="utf-8", errors="replace")
                if args.get("new_str", "") in verify:
                    result["verified"] = True
                else:
                    result["verified"] = False
        return result

    def _tool_create_file(self, args):
        return self.engine.create(args.get("path", ""), args.get("content", ""))

    def _tool_delete_file(self, args):
        return self.engine.remove(args.get("path", ""))

    def _tool_glob(self, args):
        base = _workspace_dir(self.uid)
        matches = []
        for p in sorted(base.rglob(args.get("pattern", ""))):
            if p.is_file():
                try:
                    matches.append(str(p.relative_to(base)))
                except ValueError:
                    pass
        return {"success": True, "files": matches[:200], "total": len(matches)}

    def _tool_grep(self, args):
        base = _workspace_dir(self.uid)
        results = []
        for p in sorted(base.rglob(args.get("include", "*"))):
            if not p.is_file():
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
                if _re.search(args["pattern"], text):
                    results.append(str(p.relative_to(base)))
            except Exception:
                continue
        return {"success": True, "files": results[:100], "total": len(results)}


# WATCHER — surveillance des changements externes (watchdog ou polling)
# ══════════════════════════════════════════════════════════════════════════════

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    _HAS_WATCHDOG = True
except ImportError:
    _HAS_WATCHDOG = False


if _HAS_WATCHDOG:
    class _WorkspaceHandler(FileSystemEventHandler):
        def __init__(self, uid, on_change):
            self.uid = uid
            self.on_change = on_change
            self._debounce = {}
            self._debounce_lock = threading.Lock()

        def _emit(self, src_path, evt_type):
            # Ignore .tmp-* et .lock et .trash
            name = os.path.basename(src_path)
            if name.startswith(".tmp-") or name.endswith(".lock"):
                return
            if ".trash" in src_path:
                return
            try:
                rel = str(Path(src_path).relative_to(_workspace_dir(self.uid)))
            except ValueError:
                return
            # Debounce: ignorer les events répétitifs < 100ms
            now = time.time()
            key = f"{rel}:{evt_type}"
            with self._debounce_lock:
                last = self._debounce.get(key, 0)
                if now - last < 0.1:
                    return
                self._debounce[key] = now
            # Invalider le hash cache pour ce fichier
            PatchEngine.get(self.uid).invalidate_hash(rel)
            self.on_change({"path": rel, "type": evt_type})

        def on_created(self, event):
            if not event.is_directory:
                self._emit(event.src_path, "add")

        def on_modified(self, event):
            if not event.is_directory:
                self._emit(event.src_path, "change")

        def on_deleted(self, event):
            if not event.is_directory:
                self._emit(event.src_path, "unlink")

        def on_moved(self, event):
            if not event.is_directory:
                self._emit(event.src_path, "unlink")
                self._emit(event.dest_path, "add")


# Watcher registry: uid -> cleanup function (PAS l'observer — bug fix)
_watchers = {}
_watchers_lock = threading.Lock()


def watch_workspace(uid, on_change):
    """Démarre un watcher sur le workspace. Retourne une fonction cleanup().

    Sur changement externe détecté:
    1. Invalide le hash cache pour ce fichier
    2. Appelle on_change({path, type})
    """
    base = _workspace_dir(uid)

    if _HAS_WATCHDOG:
        observer = Observer()
        handler = _WorkspaceHandler(uid, on_change)
        observer.schedule(handler, str(base), recursive=True)
        observer.start()

        def cleanup():
            try:
                observer.stop()
                observer.join(timeout=2)
            except Exception:
                pass
            with _watchers_lock:
                _watchers.pop(uid, None)

        with _watchers_lock:
            # Cleanup previous watcher if exists
            old = _watchers.pop(uid, None)
            if old:
                try:
                    old()
                except Exception:
                    pass
            _watchers[uid] = cleanup
        return cleanup

    else:
        # Polling fallback (toutes les 1s)
        last_mtimes = {}
        stop_event = threading.Event()

        def poll():
            # Initial scan
            try:
                for p in base.rglob("*"):
                    if p.is_file():
                        last_mtimes[str(p)] = p.stat().st_mtime
            except Exception:
                pass

            while not stop_event.is_set():
                try:
                    current = {}
                    for p in base.rglob("*"):
                        if p.is_file():
                            name = p.name
                            if name.startswith(".tmp-") or name.endswith(".lock"):
                                continue
                            if ".trash" in str(p):
                                continue
                            try:
                                current[str(p)] = p.stat().st_mtime
                            except OSError:
                                pass

                    for path, mtime in current.items():
                        rel = str(Path(path).relative_to(base))
                        if path not in last_mtimes:
                            PatchEngine.get(uid).invalidate_hash(rel)
                            on_change({"path": rel, "type": "add"})
                        elif last_mtimes[path] != mtime:
                            PatchEngine.get(uid).invalidate_hash(rel)
                            on_change({"path": rel, "type": "change"})

                    for path in list(last_mtimes.keys()):
                        if path not in current:
                            rel = str(Path(path).relative_to(base))
                            PatchEngine.get(uid).invalidate_hash(rel)
                            on_change({"path": rel, "type": "unlink"})

                    last_mtimes.clear()
                    last_mtimes.update(current)
                except Exception as e:
                    print(f"[WATCHER] Erreur polling: {e}")
                time.sleep(1)

        t = threading.Thread(target=poll, daemon=True)
        t.start()

        def cleanup():
            stop_event.set()
            t.join(timeout=2)
            with _watchers_lock:
                _watchers.pop(uid, None)

        with _watchers_lock:
            old = _watchers.pop(uid, None)
            if old:
                try:
                    old()
                except Exception:
                    pass
            _watchers[uid] = cleanup
        return cleanup


def stop_watcher(uid):
    """Arrête le watcher pour cet uid."""
    with _watchers_lock:
        cleanup = _watchers.pop(uid, None)
    if cleanup:
        try:
            cleanup()
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════════════════
# EDIT API — routes publiques (Claude Code / Cursor level)
# ══════════════════════════════════════════════════════════════════════════════

@dev_bp.route("/api/dev/edit/patch", methods=["POST"])
def dev_edit_patch():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    result = PatchEngine.get(uid).patch(
        data.get("path", ""),
        data.get("oldStr", ""),
        data.get("newStr", ""),
        data.get("expectedHash"),
    )
    if result["success"]:
        return jsonify(result), 200
    code = result.get("error", {}).get("code", "")
    status = 409 if code == ErrorCodes['CONFLICT'] else 404 if code == ErrorCodes['NOT_FOUND'] else 400
    return jsonify(result), status


@dev_bp.route("/api/dev/edit/create", methods=["POST"])
def dev_edit_create():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    result = PatchEngine.get(uid).create(data.get("path", ""), data.get("content", ""))
    return jsonify(result), 201 if result["success"] else 400


@dev_bp.route("/api/dev/edit/delete", methods=["POST"])
def dev_edit_delete():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    result = PatchEngine.get(uid).delete(data.get("path", ""))
    return jsonify(result), 200 if result["success"] else 400


@dev_bp.route("/api/dev/edit/rename", methods=["POST"])
def dev_edit_rename():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    result = PatchEngine.get(uid).rename(data.get("oldPath", ""), data.get("newPath", ""))
    return jsonify(result), 200 if result["success"] else 400


@dev_bp.route("/api/dev/edit/undo", methods=["POST"])
def dev_edit_undo():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    result = PatchEngine.get(uid).undo()
    return jsonify(result), 200 if result["success"] else 400


@dev_bp.route("/api/dev/edit/undo-count", methods=["GET"])
def dev_edit_undo_count():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    return jsonify({"count": _undo_count(uid)})


@dev_bp.route("/api/dev/edit/watch", methods=["POST"])
def dev_edit_watch():
    """Démarre un watcher sur le workspace.
    Les changements externes invalident le hash cache."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]

    def on_change(event):
        print(f"[WATCHER] uid={uid} {event['type']} {event['path']}")

    cleanup = watch_workspace(uid, on_change)
    return jsonify({"ok": True, "watching": True, "hasWatchdog": _HAS_WATCHDOG}), 200


@dev_bp.route("/api/dev/edit/unwatch", methods=["POST"])
def dev_edit_unwatch():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    stop_watcher(uid)
    return jsonify({"ok": True}), 200


# ══════════════════════════════════════════════════════════════════════════════
# AI CHAT — streaming avec file ops temps réel
# ══════════════════════════════════════════════════════════════════════════════

@dev_bp.route("/api/dev/chat", methods=["POST"])
def dev_chat():
    """Chat IA DevSpace — simple, streaming, pas de tools."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])
    if not messages:
        return jsonify({"error": "Messages requis"}), 400

    # Mémoire RAM+Redis pour DevSpace chat normal
    _chat_ram = getattr(dev_chat, "_ram", {})
    if not hasattr(dev_chat, "_ram"):
        dev_chat._ram = {}
        _chat_ram = dev_chat._ram
    import redis as _redis_mod
    _chat_redis = getattr(dev_chat, "_redis", None)
    if not _chat_redis:
        dev_chat._redis = _redis_mod.Redis(host="127.0.0.1", port=6379, db=2, decode_responses=True)
        _chat_redis = dev_chat._redis
    _uid_mem = uid + ":chat"
    if _uid_mem not in _chat_ram:
        _chat_ram[_uid_mem] = []
        try:
            raw = _chat_redis.get("dev_chat_mem:" + _uid_mem)
            if raw:
                d = json.loads(raw)
                if isinstance(d, dict) and "recent" in d:
                    _chat_ram[_uid_mem] = d["recent"]
        except Exception:
            pass

    # Dernier message user + contexte mémoire
    user_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_msg = m.get("content", "")
            break
    memory_ctx = "\n".join(
        f"{'User' if m['role']=='user' else 'You'}: {m['content'][:200]}"
        for m in _chat_ram[_uid_mem][-4:]
    )
    if memory_ctx:
        messages = list(messages)
        if messages and messages[-1].get("role") == "user":
            messages[-1]["content"] = str(messages[-1].get("content", "")) + "\n\n[Contexte]\n" + memory_ctx

    from core.config import PROVIDERS
    import requests as _req

    sess_data = get_sess(flask_session.get("sid"))
    if not sess_data:
        return jsonify({"error": "Session invalide"}), 401

    api_keys = (sess_data.get("secrets") or {}).get("api_keys", {})
    if not api_keys:
        return jsonify({"error": "Aucune cle API configuree"}), 400

    # Provider sélectionné par le mode (envoyé par le frontend)
    requested_provider = data.get("provider", "")
    provider_key = None
    if requested_provider and requested_provider in PROVIDERS:
        if api_keys.get(PROVIDERS[requested_provider]["name"]):
            provider_key = requested_provider
    if not provider_key:
        for pk, pv in PROVIDERS.items():
            if pv.get("local"):
                continue
            if api_keys.get(pv["name"]):
                provider_key = pk
                break

    if not provider_key:
        return jsonify({"error": "Aucun provider distant configure (cle API manquante)"}), 400

    provider = PROVIDERS[provider_key]
    api_key = api_keys[provider["name"]]
    models = list(provider.get("models", {}).keys())
    model = next((m for m in models if m != "auto"), None) or "auto"

    def generate():
        """Stream un appel API simple, pas de ReAct, pas de tools."""
        yield "data: " + json.dumps({"_model": model}) + "\n\n"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {"model": model, "messages": messages, "stream": True, "max_tokens": 4096}
        r = None
        full_text = ""
        try:
            r = _req.post(provider["url"], json=payload, headers=headers, stream=True, timeout=120)
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                line = line.decode("utf-8")
                if not line.startswith("data: "):
                    continue
                d = line[6:].strip()
                if d == "[DONE]":
                    break
                try:
                    chunk = json.loads(d)
                except json.JSONDecodeError:
                    continue
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    if delta.get("content"):
                        c = delta["content"]
                        full_text += c
                        yield "data: " + json.dumps({"content": c}) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"error": f"API error: {e}"}) + "\n\n"
            return
        finally:
            if r:
                r.close()
        # Sauvegarder en mémoire
        if full_text and user_msg:
            _chat_ram[_uid_mem].append({"role": "user", "content": user_msg[:512]})
            _chat_ram[_uid_mem].append({"role": "assistant", "content": full_text[:512]})
            if len(_chat_ram[_uid_mem]) > 40:
                _chat_ram[_uid_mem] = _chat_ram[_uid_mem][-40:]
            try:
                msgs = _chat_ram[_uid_mem]
                if len(msgs) <= 12:
                    data = {"recent": msgs}
                else:
                    old = msgs[:-6]
                    recent = msgs[-6:]
                    summaries = [f"{'U' if m['role']=='user' else 'A'}:{m['content'][:80]}" for m in old]
                    data = {"summary": " | ".join(summaries[-20:]), "recent": recent}
                raw = json.dumps(data)
                if len(raw) < 512 * 1024 * 1024:
                    _chat_redis.setex("dev_chat_mem:" + _uid_mem, 86400 * 30, raw)
            except Exception:
                pass
        yield "data: [DONE]\n\n"

    return Response(generate(), mimetype="text/event-stream")


@dev_bp.route("/api/dev/marex", methods=["POST"])
def dev_marex():
    """Chat DevSpace via Marexcode — ReAct avec outils (Read, Write, Edit, Bash)."""
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])
    if not messages:
        return jsonify({"error": "Messages requis"}), 400

    # Dernier message utilisateur
    user_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_msg = m.get("content", "")
            break
    if not user_msg:
        return jsonify({"error": "Message utilisateur requis"}), 400

    # RAM + Redis : mémoire persistante partagée entre workers
    _REDIS = getattr(dev_marex, "_redis", None)
    if not _REDIS:
        import redis as _redis_mod
        dev_marex._redis = _redis_mod.Redis(host="127.0.0.1", port=6379, db=2, decode_responses=True)
        _REDIS = dev_marex._redis
    _MEM_PREFIX = "dev_marex_mem:"
    _MEM_TTL = 86400 * 30  # 30 jours

    _ram_memory = getattr(dev_marex, "_ram", {})
    if not hasattr(dev_marex, "_ram"):
        dev_marex._ram = {}
        _ram_memory = dev_marex._ram
    if uid not in _ram_memory:
        _ram_memory[uid] = []
        try:
            raw = _REDIS.get(_MEM_PREFIX + uid)
            if raw:
                data = json.loads(raw)
                if isinstance(data, dict) and "recent" in data:
                    _ram_memory[uid] = data["recent"]
        except Exception:
            pass

    def _save_to_redis():
        """Sauvegarde RAM → Redis (résumé si > 12 messages)."""
        try:
            msgs = _ram_memory.get(uid, [])
            if not msgs:
                return
            if len(msgs) <= 12:
                data = {"recent": msgs}
            else:
                old = msgs[:-6]
                recent = msgs[-6:]
                summaries = [f"{'U' if m['role']=='user' else 'A'}:{m['content'][:80]}" for m in old]
                data = {"summary": " | ".join(summaries[-20:]), "recent": recent}
            raw = json.dumps(data)
            if len(raw) > 512 * 1024 * 1024:
                return
            _REDIS.setex(_MEM_PREFIX + uid, _MEM_TTL, raw)
        except Exception:
            pass

    # Contexte des derniers échanges
    _original_user_msg = user_msg
    memory_ctx_lines = []
    for m in _ram_memory[uid][-6:]:
        memory_ctx_lines.append(f"{'User' if m['role']=='user' else 'You'}: {m['content'][:200]}")
    memory_ctx = "\n".join(memory_ctx_lines)
    if memory_ctx:
        user_msg = f"[Conversation]\n{memory_ctx}\n[Message]\n{user_msg}"
    workspace = str(_workspace_dir(uid).resolve())

    def _clean_ansi(text):
        import re as _re2
        text = _re2.sub(r"\x1b\[[0-9;]*m", "", text)
        text = _re2.sub(r"\x1b\[[0-9;]*[HK]", "", text)
        text = _re2.sub(r"\x1b\[[0-9]+[ABCD]", "", text)
        text = _re2.sub(r"\r\n?", "\n", text)
        return text

    def _is_banner(line):
        return any(c in line for c in "║╔╚╗╝") or "━━━" in line or "█" in line or line.startswith("MAREX")

    def generate():
        yield "data: " + json.dumps({"_model": "marexcode (deepseek-v4-flash)"}) + "\n\n"
        try:
            proc = subprocess.Popen(
                ["node", "/home/sam/Marexcode/dist/marex.js"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=workspace,
                env={**os.environ, "MAREX_WORKSPACE": workspace},
            )
            out, _ = proc.communicate(input=user_msg.encode("utf-8"), timeout=120)
        except subprocess.TimeoutExpired:
            proc.kill()
            yield "data: " + json.dumps({"error": "Marexcode timeout"}) + "\n\n"
            yield "data: [DONE]\n\n"
            return
        except Exception as e:
            yield "data: " + json.dumps({"error": f"Marex error: {e}"}) + "\n\n"
            yield "data: [DONE]\n\n"
            return

        text = _clean_ansi(out.decode("utf-8", errors="replace"))
        # Enlever le banner
        raw_log = "\n".join(l for l in text.split("\n") if not _is_banner(l)).strip()
        if raw_log:
            # Tout le raw log va dans thinking, on extrait la dernière ligne non-vide comme réponse
            all_lines = [l for l in raw_log.split("\n") if l.strip()]
            answer = all_lines[-1] if all_lines else raw_log
            thinking_log = "\n".join(all_lines[:-1]).strip() if len(all_lines) > 1 else ""
            # Sauvegarder en mémoire
            _ram_memory[uid].append({"role": "user", "content": _original_user_msg[:512]})
            _ram_memory[uid].append({"role": "assistant", "content": answer[:512]})
            if len(_ram_memory[uid]) > 40:
                _ram_memory[uid] = _ram_memory[uid][-40:]
            # Persister dans Redis tous les 3 messages
            if len(_ram_memory[uid]) % 3 == 0:
                _save_to_redis()
            if thinking_log:
                yield "data: " + json.dumps({"type": "thinking", "content": thinking_log}) + "\n\n"
            yield "data: " + json.dumps({"content": answer}) + "\n\n"
        else:
            yield "data: " + json.dumps({"content": "(pas de réponse)"}) + "\n\n"

        yield "data: [DONE]\n\n"

    return Response(generate(), mimetype="text/event-stream")