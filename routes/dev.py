# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, time, shutil, threading, subprocess, tempfile
import pty, select, termios, fcntl
from datetime import datetime
from pathlib import Path

import paramiko
from flask_sock import Sock

from flask import Blueprint, request, jsonify, session as flask_session

from core.config import DEV_BASE, DEV_QUOTA, DEV_TYPES, DEV_MAX_FILE, DEV_ALLOWED, get_sess, set_sess, get_dev_state, set_dev_state, set_ssh_creds, get_ssh_creds, del_ssh_creds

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
        dev_uid = "u_" + hashlib.sha256(email.encode()).hexdigest()[:16]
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

@sock.route("/ws/dev/ssh")
def ws_ssh(ws):
    """WebSocket terminal SSH — connexion persistante, pas de polling.
    Évite le problème d'isolation mémoire entre workers gunicorn."""
    uid, err = _dev_auth()
    if err:
        ws.close(); return

    # Attendre les identifiants de connexion
    import json as _json
    raw = ws.receive(timeout=15)
    if not raw:
        ws.close(); return
    try:
        cfg = _json.loads(raw)
    except:
        ws.close(); return

    host = cfg.get("host", "").strip()
    port = int(cfg.get("port", 22))
    username = cfg.get("username", "").strip()
    password = cfg.get("password", "")

    if not host or not username:
        ws.send(_json.dumps({"error": "Hôte et utilisateur requis"}))
        ws.close(); return

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(host, port, username, password,
                       timeout=10, allow_agent=False, look_for_keys=False)
        channel = client.invoke_shell(term="xterm", width=200, height=50)
        channel.settimeout(0.0)
    except Exception as e:
        ws.send(_json.dumps({"error": str(e)}))
        try: client.close()
        except: pass
        ws.close(); return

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
    with _process_lock:
        proc = _processes.pop(uid, None)
    if proc:
        try: os.kill(proc["proc"].pid, 9)
        except: pass
        try: os.close(proc["master"])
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
    """Résout un chemin relatif dans le workspace de l'utilisateur, en bloquant
    toute tentative de sortie du dossier (../, chemins absolus, etc.)."""
    base = _workspace_dir(uid).resolve()
    rel_path = (rel_path or "").strip().lstrip("/")
    target = (base / rel_path).resolve()
    if not _check_path(target, base):
        return None
    return target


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


@dev_bp.route("/api/dev/chat", methods=["POST"])
def dev_chat():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    msg = data.get("message", "").strip()
    if not msg:
        return jsonify({"error": "Message vide"}), 400

    from core.config import PROVIDERS
    import requests as _req

    sess_data = get_sess(flask_session.get("sid"))
    if not sess_data:
        return jsonify({"error": "Session invalide"}), 401

    api_keys = (sess_data.get("secrets") or {}).get("api_keys", {})
    if not api_keys:
        return jsonify({"error": "Aucune cle API configuree"}), 400

    provider_key = None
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
    model = next((m for m in provider["models"] if m != "auto"), None) or "auto"
    system_prompt = (data.get("system", "") or "").strip() or "Tu es un assistant de codage."

    messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": msg}]

    def generate():
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if provider_key == "openrouter":
            headers["HTTP-Referer"] = "https://mediatec.ci"
            headers["X-Title"] = "DevSpace"
        payload = {"model": model, "messages": messages, "stream": True, "max_tokens": 4096}
        try:
            with _req.post(provider["url"], json=payload, headers=headers, stream=True, timeout=120) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    line = line.decode("utf-8")
                    if line.startswith("data: "):
                        d = line[6:].strip()
                        if d == "[DONE]":
                            yield "data: [DONE]\n\n"
                            break
                        try:
                            chunk = json.loads(d)
                            content = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                            if content:
                                yield "data: " + json.dumps({"content": content}) + "\n\n"
                        except json.JSONDecodeError:
                            pass
        except Exception as e:
            yield "data: " + json.dumps({"error": str(e)}) + "\n\n"

    return Response(generate(), mimetype="text/event-stream")
