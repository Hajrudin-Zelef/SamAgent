# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, time, shutil, threading, subprocess, tempfile
import pty, select, termios, fcntl
from datetime import datetime
from pathlib import Path

from flask import Blueprint, request, jsonify, session as flask_session

from core.config import DEV_BASE, DEV_QUOTA, DEV_TYPES, DEV_MAX_FILE, DEV_ALLOWED, get_sess

dev_bp = Blueprint("dev", __name__)

# ── Helpers ─────────────────────────────────────────────

def _dev_auth():
    sid = flask_session.get("sid")
    sess = get_sess(sid) if sid else None
    if not sess:
        return None, ({"error": "Non authentifié"}, 401)
    uid = sess.get("user_email", sid)
    return uid, None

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
    return str(target.resolve()).startswith(str(base.resolve()))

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


@dev_bp.route("/api/dev/tree", methods=["GET"])
def dev_tree():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = Path(DEV_BASE) / uid
    target = base
    target.mkdir(parents=True, exist_ok=True)
    def build_tree(path, rel=""):
        entries = []
        try:
            items = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            return entries
        for item in items:
            item_rel = (rel + "/" + item.name).lstrip("/")
            if item.is_dir():
                entries.append({"type": "dir", "name": item.name, "path": item_rel, "children": build_tree(item, item_rel)})
            else:
                entries.append({"type": "file", "name": item.name, "path": item_rel, "size_kb": round(item.stat().st_size/1024, 1)})
        return entries
    return jsonify({"tree": build_tree(target), "root": str(target)})


@dev_bp.route("/api/dev/rename", methods=["POST"])
def dev_rename():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = (Path(DEV_BASE) / uid).resolve()
    data = request.get_json(force=True)
    src = (base / data.get("src", "")).resolve()
    dst = (base / data.get("dst", "")).resolve()
    if not _check_path(src, base) or not _check_path(dst, base):
        return jsonify({"error": "Acces refuse"}), 403
    if not src.exists():
        return jsonify({"error": "Source introuvable"}), 404
    src.rename(dst)
    return jsonify({"ok": True})


@dev_bp.route("/api/dev/mkdir", methods=["POST"])
def dev_mkdir():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = (Path(DEV_BASE) / uid).resolve()
    data = request.get_json(force=True)
    target = (base / data.get("path", "")).resolve()
    if not _check_path(target, base):
        return jsonify({"error": "Acces refuse"}), 403
    target.mkdir(parents=True, exist_ok=True)
    return jsonify({"ok": True})

# ── Code Run ────────────────────────────────────────────

@dev_bp.route("/api/run", methods=["POST"])
def run_code():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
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

# ── Terminal (via polling) ──────────────────────────────

_processes = {}
_process_lock = threading.Lock()

def _term_cleanup():
    while True:
        time.sleep(300)
        with _process_lock:
            dead = [uid for uid, p in _processes.items() if p["proc"].poll() is not None]
            for uid in dead:
                try: os.close(_processes[uid]["master"])
                except: pass
                del _processes[uid]

threading.Thread(target=_term_cleanup, daemon=True).start()


@dev_bp.route("/api/dev/terminal/start", methods=["POST"])
def dev_terminal_start():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _process_lock:
        old = _processes.pop(uid, None)
        if old:
            try: os.kill(old["proc"].pid, 9)
            except: pass
            try: os.close(old["master"])
            except: pass
    master_fd, slave_fd = pty.openpty()
    pid = os.fork()
    if pid == 0:
        os.setsid()
        fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
        os.dup2(slave_fd, 0); os.dup2(slave_fd, 1); os.dup2(slave_fd, 2)
        os.close(master_fd)
        os.execvpe("bash", ["bash"], os.environ.copy())
        os._exit(1)
    os.close(slave_fd)
    proc = type('', (), {})()
    proc.pid = pid
    with _process_lock:
        _processes[uid] = {"master": master_fd, "proc": proc}
    return jsonify({"ok": True})


@dev_bp.route("/api/dev/terminal/read", methods=["GET"])
def dev_terminal_read():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _process_lock:
        proc = _processes.get(uid)
    if not proc:
        return jsonify({"output": "", "running": False})
    out = ""
    try:
        while True:
            r, _, _ = select.select([proc["master"]], [], [], 0.01)
            if r:
                data = os.read(proc["master"], 4096)
                out += data.decode("utf-8", errors="replace")
            else:
                break
    except (OSError, TypeError):
        return jsonify({"output": out, "running": False})
    return jsonify({"output": out, "running": True})


@dev_bp.route("/api/dev/terminal/send", methods=["POST"])
def dev_terminal_send():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    cmd = data.get("cmd", "")
    with _process_lock:
        proc = _processes.get(uid)
    if not proc:
        return jsonify({"error": "Terminal non demarre"}), 400
    try:
        os.write(proc["master"], cmd.encode("utf-8"))
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@dev_bp.route("/api/dev/terminal/stop", methods=["POST"])
def dev_terminal_stop():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _process_lock:
        proc = _processes.pop(uid, None)
    if proc:
        try: os.kill(proc["proc"].pid, 9)
        except: pass
        try: os.close(proc["master"])
        except: pass
    return jsonify({"ok": True})
