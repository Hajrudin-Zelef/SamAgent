# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, time, shutil, threading, subprocess, tempfile
import pty, select, termios, fcntl
from datetime import datetime
from pathlib import Path

import paramiko

from flask import Blueprint, request, jsonify, session as flask_session

from core.config import DEV_BASE, DEV_QUOTA, DEV_TYPES, DEV_MAX_FILE, DEV_ALLOWED, get_sess

dev_bp = Blueprint("dev", __name__)

# ── Helpers ─────────────────────────────────────────────

def _dev_auth():
    if not flask_session.get("user_authenticated"):
        return None, ({"error": "Non authentifié"}, 401)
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


# ── SSH Terminal ────────────────────────────────────────

_ssh_connections = {}
_ssh_lock = threading.Lock()


@dev_bp.route("/api/dev/ssh/connect", methods=["POST"])
def dev_ssh_connect():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    host = data.get("host", "")
    port = int(data.get("port", 22))
    username = data.get("username", "")
    password = data.get("password", "")
    print(f"[SSH CONNECT] uid={uid}, host={host}, port={port}, user={username}")
    if not host or not username:
        return jsonify({"error": "Host et username requis"}), 400

    with _ssh_lock:
        old = _ssh_connections.pop(uid, None)
        if old:
            try: old["channel"].close()
            except: pass
            try: old["client"].close()
            except: pass

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        print(f"[SSH CONNECT] Connecting to {username}@{host}:{port}...")
        client.connect(host, port, username, password,
                       timeout=10, allow_agent=False, look_for_keys=False)
        print(f"[SSH CONNECT] Connected! Invoking shell...")
        channel = client.invoke_shell(term="xterm", width=200, height=50)
        channel.settimeout(0.2)
        time.sleep(0.2)  # Laisser le shell envoyer son prompt
        print(f"[SSH CONNECT] Shell ready. Storing connection...")
        with _ssh_lock:
            _ssh_connections[uid] = {"client": client, "channel": channel}
        result = {"ok": True, "msg": f"Connecté à {username}@{host}:{port}"}
        print(f"[SSH CONNECT] SUCCESS")
    except Exception as e:
        print(f"[SSH CONNECT] ERROR: {e}")
        return jsonify({"error": str(e)}), 502

    return jsonify(result)


@dev_bp.route("/api/dev/ssh/read", methods=["GET"])
def dev_ssh_read():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _ssh_lock:
        conn = _ssh_connections.get(uid)
    if not conn:
        print(f"[SSH READ] No connection for {uid}")
        return jsonify({"output": "", "running": False})

    output = ""
    running = True
    try:
        # Lire tout ce qui est disponible sans bloquer
        ready = conn["channel"].recv_ready()
        print(f"[SSH READ] recv_ready={ready}")
        if ready:
            data = conn["channel"].recv(4096)
            print(f"[SSH READ] recv={len(data)} bytes")
            if data:
                output = data.decode("utf-8", errors="replace")
            else:
                # recv() retourna vide = EOF = channel fermé
                print(f"[SSH READ] Empty data = EOF")
                running = False
    except (EOFError, OSError) as e:
        # Channel fermé proprement
        print(f"[SSH READ] Exception: {e}")
        running = False
    except Exception as e:
        # Autre erreur mais on reste connecté
        print(f"[SSH READ] Other error: {e}")
        pass
    
    print(f"[SSH READ] Returning: output_len={len(output)}, running={running}")
    return jsonify({"output": output, "running": running})


@dev_bp.route("/api/dev/ssh/send", methods=["POST"])
def dev_ssh_send():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    data = request.get_json(silent=True) or {}
    cmd = data.get("cmd", "")
    with _ssh_lock:
        conn = _ssh_connections.get(uid)
    if not conn or conn["channel"].closed:
        return jsonify({"error": "SSH non connecte"}), 400
    try:
        conn["channel"].send(cmd)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@dev_bp.route("/api/dev/ssh/disconnect", methods=["POST"])
def dev_ssh_disconnect():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    with _ssh_lock:
        conn = _ssh_connections.pop(uid, None)
    if conn:
        try: conn["channel"].close()
        except: pass
        try: conn["client"].close()
        except: pass
    return jsonify({"ok": True})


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


# ── Local Terminal (pty fallback) ───────────────────────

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


def _set_ctty(fd):
    """Make *fd* the controlling terminal of the current process."""
    try:
        fcntl.ioctl(fd, termios.TIOCSCTTY, 0)
    except OSError:
        pass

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
    running = True
    try:
        while True:
            r, _, _ = select.select([proc["master"]], [], [], 0.01)
            if not r:
                break
            data = os.read(proc["master"], 4096)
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
# GIT STATUS — pour le panneau Git de DevSpace
# ══════════════════════════════════════════════════════════════════════════════

@dev_bp.route("/api/git-status", methods=["GET"])
def dev_git_status():
    uid, err = _dev_auth()
    if err: return jsonify(err[0]), err[1]
    base = _workspace_dir(uid)
    if not (base / ".git").exists():
        return jsonify({"output": "Pas de dépôt git dans ce workspace.\nUtilise le terminal SSH pour lancer `git init` si besoin."})
    try:
        result = subprocess.run(
            ["git", "status"], cwd=str(base),
            capture_output=True, text=True, timeout=10
        )
        out = result.stdout or result.stderr or "Aucun changement"
        return jsonify({"output": out})
    except Exception as e:
        return jsonify({"output": f"Erreur git: {e}"})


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
