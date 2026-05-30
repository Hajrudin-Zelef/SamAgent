import os, json, uuid
from datetime import datetime
import requests as req
from flask import Blueprint, request, jsonify, session, Response

from core.config import PROVIDERS, HISTORY_DIR, get_sess, set_sess, SESSIONS, SESSIONS_LOCK
from core.crypto_utils import load_secrets, save_secrets
from core.config import SECRETS_FILE

session_bp = Blueprint("session", __name__)


def _get_api_key(sid, provider_key):
    sess = get_sess(sid)
    if not sess:
        return None
    pname = PROVIDERS[provider_key]["name"]
    return sess["secrets"].get("api_keys", {}).get(pname)


@session_bp.route("/api/login", methods=["POST"])
def api_login():
    data = request.json
    pwd  = data.get("password", "")
    if not os.path.exists(SECRETS_FILE):
        return jsonify({"ok": False, "error": "Coffre introuvable. Lancez setup.py d'abord."})
    secrets = load_secrets(SECRETS_FILE, pwd)
    if secrets is None:
        return jsonify({"ok": False, "error": "Mot de passe incorrect."})
    sid = str(uuid.uuid4())
    session["sid"] = sid
    set_sess(sid, {"password": pwd, "secrets": secrets})
    return jsonify({"ok": True})


@session_bp.route("/api/logout", methods=["POST"])
def api_logout():
    sid = session.pop("sid", None)
    if sid:
        with SESSIONS_LOCK:
            SESSIONS.pop(sid, None)
    session.pop("user_authenticated", None)
    session.pop("user_email", None)
    session.clear()
    return jsonify({"ok": True})


@session_bp.route("/api/stream", methods=["POST"])
def api_stream():
    sid = session.get("sid")
    if not sid or not get_sess(sid):
        return Response("data: " + json.dumps({"error": "Non authentifié"}) + "\n\n",
                        mimetype="text/event-stream")

    data      = request.json
    provider  = data.get("provider", "openrouter")
    model     = data.get("model", "")
    messages  = data.get("messages", [])
    local_url = data.get("local_url", "http://localhost:11434")
    engine    = data.get("engine", "ollama")

    def generate():
        sess = get_sess(sid)

        # 1. Skill actif → injecté dans le system prompt
        sam_skill = sess.get("sam_skill") if sess else None
        if sam_skill and messages:
            skill_prompt = sam_skill["prompt"]
            sys_idx = next((i for i, m in enumerate(messages) if m.get("role") == "system"), None)
            if sys_idx is not None:
                messages[sys_idx]["content"] = skill_prompt + "\n\n" + messages[sys_idx]["content"]
            else:
                messages.insert(0, {"role": "system", "content": skill_prompt})

        # 2. Contexte one-shot → préfixé au dernier message user
        sam_contexts = sess.get("sam_contexts", []) if sess else []
        pending = [c for c in sam_contexts if not c["consumed"]]
        for c in pending:
            c["consumed"] = True
        if pending and messages:
            user_idx = next((i for i in range(len(messages)-1, -1, -1) if messages[i].get("role") == "user"), None)
            if user_idx is not None:
                prefix = "\n\n".join(
                    f"[Contexte {c['type']}/{c['nom']}]\n{c['content']}"
                    for c in pending
                )
                messages[user_idx]["content"] = prefix + "\n\n" + messages[user_idx]["content"]

        is_local = PROVIDERS[provider]["local"]

        if is_local:
            if engine == "ollama":
                url     = local_url.rstrip("/") + "/api/chat"
                payload = {"model": model, "messages": messages, "stream": True}
                try:
                    with req.post(url, json=payload, stream=True, timeout=120) as r:
                        r.raise_for_status()
                        for line in r.iter_lines():
                            if line:
                                try:
                                    chunk   = json.loads(line.decode("utf-8"))
                                    content = chunk.get("message", {}).get("content", "")
                                    if content:
                                        yield "data: " + json.dumps({"content": content}) + "\n\n"
                                    if chunk.get("done"):
                                        yield "data: [DONE]\n\n"
                                        break
                                except Exception:
                                    pass
                except Exception as e:
                    yield "data: " + json.dumps({"error": str(e)}) + "\n\n"
            else:
                url     = local_url.rstrip("/") + "/v1/chat/completions"
                headers = {"Content-Type": "application/json"}
                payload = {"model": model, "messages": messages, "stream": True}
                try:
                    with req.post(url, headers=headers, json=payload, stream=True, timeout=120) as r:
                        r.raise_for_status()
                        for line in r.iter_lines():
                            if line:
                                line = line.decode("utf-8")
                                if line.startswith("data: "):
                                    d = line[6:]
                                    if d.strip() == "[DONE]":
                                        yield "data: [DONE]\n\n"; break
                                    try:
                                        chunk   = json.loads(d)
                                        content = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                                        if content:
                                            yield "data: " + json.dumps({"content": content}) + "\n\n"
                                    except Exception:
                                        pass
                except Exception as e:
                    yield "data: " + json.dumps({"error": str(e)}) + "\n\n"
            return

        api_key = _get_api_key(sid, provider)
        if not api_key:
            yield "data: " + json.dumps({"error": f"Clé API {PROVIDERS[provider]['name']} non configurée dans le coffre."}) + "\n\n"
            return

        url     = PROVIDERS[provider]["url"]
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if provider == "freellm":
            headers["ngrok-skip-browser-warning"] = "true"
        if provider == "openrouter":
            headers["HTTP-Referer"] = "https://mediatec.ci"
            headers["X-Title"]      = "MEDIATEC Agent IA"

        payload = {
            "model":       model,
            "messages":    messages,
            "temperature": 0.3,
            "top_p":       0.7,
            "max_tokens":  2048,
            "stream":      True,
        }
        try:
            with req.post(url, headers=headers, json=payload, stream=True, timeout=90) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if line:
                        line = line.decode("utf-8")
                        if line.startswith("data: "):
                            d = line[6:]
                            if d.strip() == "[DONE]":
                                yield "data: [DONE]\n\n"; break
                            try:
                                chunk   = json.loads(d)
                                content = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                                if content:
                                    yield "data: " + json.dumps({"content": content}) + "\n\n"
                            except Exception:
                                pass
        except req.exceptions.HTTPError as e:
            code = e.response.status_code
            try:   msg = e.response.json().get("error", {}).get("message", str(e))
            except: msg = str(e)
            yield "data: " + json.dumps({"error": f"HTTP {code} — {msg}"}) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"error": str(e)}) + "\n\n"

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@session_bp.route("/api/credits", methods=["POST"])
def api_credits():
    sid      = session.get("sid")
    provider = request.json.get("provider", "")

    if provider == "deepseek":
        api_key = _get_api_key(sid, "deepseek")
        if not api_key:
            return jsonify({"error": "Clé DeepSeek non configurée."})
        try:
            r = req.get("https://api.deepseek.com/user/balance",
                        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                        timeout=10)
            r.raise_for_status()
            lines = []
            for item in r.json().get("balance_infos", []):
                cur = item.get("currency", "USD")
                lines.append({"label": "Total",     "value": f"{item.get('total_balance', '?')} {cur}"})
                lines.append({"label": "Offerts",   "value": f"{item.get('granted_balance', '?')} {cur}"})
                lines.append({"label": "Rechargés", "value": f"{item.get('topped_up_balance', '?')} {cur}"})
            return jsonify({"lines": lines})
        except Exception as e:
            return jsonify({"error": str(e)})

    elif provider == "openrouter":
        api_key = _get_api_key(sid, "openrouter")
        if not api_key:
            return jsonify({"error": "Clé OpenRouter non configurée."})
        try:
            r = req.get("https://openrouter.ai/api/v1/auth/key",
                        headers={"Authorization": f"Bearer {api_key}"},
                        timeout=10)
            r.raise_for_status()
            d     = r.json().get("data", {})
            limit = d.get("limit")
            usage = d.get("usage", 0)
            lines = [{"label": "Usage", "value": f"${usage:.4f}"}]
            if limit:
                remaining = limit - usage
                lines.append({"label": "Limite",  "value": f"${limit:.4f}"})
                lines.append({"label": "Restant", "value": f"${remaining:.4f}"})
            else:
                lines.append({"label": "Limite", "value": "Illimitée"})
            lines.append({"label": "Free tier", "value": "Oui" if d.get("is_free_tier") else "Non"})
            return jsonify({"lines": lines})
        except Exception as e:
            return jsonify({"error": str(e)})

    elif provider == "nvidia":
        return jsonify({"message": "NVIDIA n'expose pas de solde API. → build.nvidia.com/settings/billing"})
    elif provider == "groq":
        return jsonify({"message": "Groq = quota gratuit, pas de crédits €/$. → console.groq.com"})
    elif provider == "local":
        return jsonify({"message": "Provider local — aucun crédit."})
    return jsonify({"error": "Provider inconnu."})


@session_bp.route("/api/local/models", methods=["POST"])
def api_local_models():
    data   = request.json
    url    = data.get("url", "http://localhost:11434").rstrip("/")
    engine = data.get("engine", "ollama")
    try:
        if engine == "ollama":
            r = req.get(url + "/api/tags", timeout=5)
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
        else:
            r = req.get(url + "/v1/models", timeout=5)
            r.raise_for_status()
            models = [m["id"] for m in r.json().get("data", [])]
        return jsonify({"models": models})
    except Exception as e:
        return jsonify({"models": [], "error": str(e)})


@session_bp.route("/api/save", methods=["POST"])
def api_save():
    data  = request.json
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"conv_{data.get('provider', '?')}_{ts}.json"
    fpath = os.path.join(HISTORY_DIR, fname)
    with open(fpath, "w", encoding="utf-8") as f:
        json.dump({
            "date":     datetime.now().isoformat(),
            "title":    data.get("title", ""),
            "provider": data.get("provider", ""),
            "model":    data.get("model", ""),
            "profile":  data.get("profile", ""),
            "messages": data.get("messages", []),
        }, f, ensure_ascii=False, indent=2)
    return jsonify({"file": fname})
