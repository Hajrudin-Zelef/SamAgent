import os, json, threading
from flask import Blueprint, request, jsonify, session

from core.config import SAM_DIR, CONVS_DIR, get_sess, set_sess, sam_cache_get, sam_cache_set, email_to_conv_path

sam_bp = Blueprint("sam", __name__)


def _sam_auth():
    """Retourne (sid, erreur) — erreur=None si ok."""
    sid = session.get("sid")
    if not sid or not get_sess(sid):
        return None, jsonify({"ok": False, "error": "Non authentifié"})
    return sid, None


@sam_bp.route("/api/sam/skills")
def sam_skills():
    sid, err = _sam_auth()
    if err: return err
    skills_dir = os.path.join(SAM_DIR, "skills")
    if not os.path.isdir(skills_dir):
        return jsonify({"skills": [], "active": None})
    skills = []
    for fname in sorted(os.listdir(skills_dir)):
        if fname.endswith(".txt"):
            fpath = os.path.join(skills_dir, fname)
            rel   = f"skills/{fname}"
            cached = sam_cache_get(rel)
            if cached is None:
                with open(fpath, "r", encoding="utf-8") as f:
                    cached = f.read()
                sam_cache_set(rel, cached)
            lines_cached = cached.splitlines()
            first_line = lines_cached[0].strip().lstrip("# ") if lines_cached else ""
            nom = fname.replace(".txt", "")
            skills.append({"nom": nom, "description": first_line})
    active = get_sess(sid).get("sam_skill")
    return jsonify({"skills": skills, "active": active})


@sam_bp.route("/api/sam/skill/activate", methods=["POST"])
def sam_skill_activate():
    sid, err = _sam_auth()
    if err: return err
    nom   = request.json.get("nom", "").strip()
    fpath = os.path.join(SAM_DIR, "skills", nom + ".txt")
    if not os.path.exists(fpath):
        return jsonify({"ok": False, "error": f"Skill '{nom}' introuvable."})
    rel    = f"skills/{nom}.txt"
    cached = sam_cache_get(rel)
    if cached is None:
        with open(fpath, "r", encoding="utf-8") as f:
            cached = f.read()
        sam_cache_set(rel, cached)
    lines  = cached.splitlines()
    prompt = "\n".join(l for l in lines if not l.startswith("#")).strip()
    sess   = get_sess(sid)
    sess["sam_skill"] = {"nom": nom, "prompt": prompt}
    return jsonify({"ok": True, "nom": nom})


@sam_bp.route("/api/sam/skill", methods=["DELETE"])
def sam_skill_deactivate():
    sid, err = _sam_auth()
    if err: return err
    sess = get_sess(sid)
    sess.pop("sam_skill", None)
    return jsonify({"ok": True})


@sam_bp.route("/api/sam/load", methods=["POST"])
def sam_load():
    sid, err = _sam_auth()
    if err: return err
    data  = request.json
    type_ = data.get("type", "").strip()
    nom   = data.get("nom", "").strip()
    if type_ not in ("config", "projets", "docs", "memory"):
        return jsonify({"ok": False, "error": "Type invalide. Valeurs: config, projets, docs, memory"})
    fpath = os.path.realpath(os.path.join(SAM_DIR, type_, nom))
    allowed = os.path.realpath(os.path.join(SAM_DIR, type_))
    if not fpath.startswith(allowed + os.sep) and fpath != allowed:
        return jsonify({"ok": False, "error": "Chemin invalide."})
    if not os.path.exists(fpath):
        return jsonify({"ok": False, "error": f"Fichier '{type_}/{nom}' introuvable."})
    rel          = f"{type_}/{nom}"
    content_file = sam_cache_get(rel)
    if content_file is None:
        with open(fpath, "r", encoding="utf-8") as f:
            content_file = f.read()
        sam_cache_set(rel, content_file)
    sess = get_sess(sid)
    if "sam_contexts" not in sess:
        sess["sam_contexts"] = []
    sess["sam_contexts"].append({
        "type": type_, "nom": nom,
        "content": content_file, "consumed": False
    })
    return jsonify({"ok": True, "type": type_, "nom": nom, "size": len(content_file)})


@sam_bp.route("/api/sam/save", methods=["POST"])
def sam_save():
    sid, err = _sam_auth()
    if err: return err
    data         = request.json
    type_        = data.get("type", "").strip()
    nom          = data.get("nom", "").strip()
    content_save = data.get("content", "").strip()
    if type_ not in ("config", "projets", "docs", "skills", "memory"):
        return jsonify({"ok": False, "error": "Type invalide."})
    if not nom or not content_save:
        return jsonify({"ok": False, "error": "nom et content requis."})
    folder = os.path.join(SAM_DIR, type_)
    os.makedirs(folder, exist_ok=True)
    fpath = os.path.join(folder, nom)
    rel   = f"{type_}/{nom}"
    sam_cache_set(rel, content_save)
    def _write():
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content_save)
    threading.Thread(target=_write, daemon=True).start()
    return jsonify({"ok": True, "path": f".sam/{type_}/{nom}"})


@sam_bp.route("/api/sam/ctx")
def sam_ctx():
    sid, err = _sam_auth()
    if err: return err
    sess     = get_sess(sid)
    skill    = sess.get("sam_skill")
    contexts = sess.get("sam_contexts", [])
    return jsonify({
        "skill":    {"nom": skill["nom"]} if skill else None,
        "contexts": [{"type": c["type"], "nom": c["nom"], "consumed": c["consumed"]} for c in contexts]
    })


# ── Mémoire persistante ─────────────────────────────────

@sam_bp.route("/api/sam/memory/status")
def sam_memory_status():
    sid, err = _sam_auth()
    if err: return err
    sess = get_sess(sid)
    enabled = sess.get("memory_enabled", False)

    mem_path = os.path.join(SAM_DIR, "memory", "profile.txt")
    content = ""
    if os.path.exists(mem_path):
        with open(mem_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

    return jsonify({
        "ok": True,
        "enabled": enabled,
        "memory": content,
        "size": len(content),
    })


@sam_bp.route("/api/sam/memory/toggle", methods=["POST"])
def sam_memory_toggle():
    sid, err = _sam_auth()
    if err: return err
    sess = get_sess(sid)
    enabled = request.json.get("enabled", False)
    sess["memory_enabled"] = enabled
    set_sess(sid, sess)
    return jsonify({"ok": True, "enabled": enabled})


@sam_bp.route("/api/sam/memory/generate", methods=["POST"])
def sam_memory_generate():
    sid, err = _sam_auth()
    if err: return err
    sess = get_sess(sid)

    # Lire les conversations synchronisées
    email = sess.get("user_email", "")
    convs_data = {}
    if email:
        convs_path = email_to_conv_path(email)
        if os.path.exists(convs_path):
            try:
                with open(convs_path, "r", encoding="utf-8") as f:
                    convs_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                convs_data = {}

    # Analyser les conversations
    titles = []
    topics = []
    n_msgs = 0
    for cid, conv in convs_data.items():
        msgs = conv.get("messages", [])
        if msgs:
            n_msgs += len(msgs)
            titles.append(conv.get("title", "Sans titre"))
            # Dernier message assistant donne le sujet
            for m in reversed(msgs):
                if m.get("role") == "assistant":
                    first = m.get("content", "").split("\n")[0].strip()[:100]
                    if first:
                        topics.append(first)
                    break

    # Construire une mémoire concise
    parts = []
    if titles:
        unique_titles = list(dict.fromkeys(titles))  # déduplique sans perdre l'ordre
        parts.append(f"Conversations ({len(unique_titles)} actives) : {', '.join(unique_titles[-8:])}")
    if topics:
        # Garder les sujets les plus récents et pertinents
        recent_topics = topics[-15:]
        seen = set()
        unique_topics = []
        for t in recent_topics:
            if t not in seen:
                seen.add(t)
                unique_topics.append(t)
        parts.append(f"Sujets abordés : {' | '.join(unique_topics[:8])}")
    if n_msgs:
        parts.append(f"Total messages échangés : {n_msgs}")

    summary = "\n".join(parts) if parts else "Nouvel utilisateur — aucune conversation récente."

    # Sauvegarder
    mem_dir = os.path.join(SAM_DIR, "memory")
    os.makedirs(mem_dir, exist_ok=True)
    mem_path = os.path.join(mem_dir, "profile.txt")
    with open(mem_path, "w", encoding="utf-8") as f:
        f.write(summary)
    sam_cache_set("memory/profile.txt", summary)

    # Activer automatiquement
    sess["memory_enabled"] = True
    set_sess(sid, sess)

    return jsonify({"ok": True, "memory": summary, "size": len(summary), "convs": len(titles), "msgs": n_msgs})
