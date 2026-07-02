import os, json, uuid
from datetime import datetime
import requests as req
from flask import Blueprint, request, jsonify, session, Response

from core.config import PROVIDERS, HISTORY_DIR, SECRETS_FILE, get_sess, set_sess, del_sess
from core.crypto_utils import load_secrets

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
        del_sess(sid)
    session.pop("user_authenticated", None)
    session.pop("user_email", None)
    session.clear()
    return jsonify({"ok": True})


@session_bp.route("/api/stream", methods=["POST"])
def api_stream():
    sid = session.get("sid")
    sess = get_sess(sid) if sid else None
    if not sess:
        return Response("data: " + json.dumps({"error": "Non authentifié"}) + "\n\n",
                        mimetype="text/event-stream")

    data     = request.json
    provider = data.get("provider", "openrouter")
    model    = data.get("model", "")
    messages = data.get("messages", [])
    local_url = data.get("local_url", "http://localhost:11434")
    engine   = data.get("engine", "ollama")
    web_search_enabled = data.get("web_search", False)
    effort   = data.get("effort", "medium")

    # Map effort to temperature
    temp_map = {"low": 0.7, "medium": 0.3, "high": 0.1}
    temperature = temp_map.get(effort, 0.3)

    def generate():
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

        if provider not in PROVIDERS:
            yield "data: " + json.dumps({"error": f"Provider '{provider}' inconnu."}) + "\n\n"
            return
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
            "temperature": temperature,
            "top_p":       0.7,
            "max_tokens":  4096,
            "stream":      True,
        }
        # Detect effective model for auto-routing
        effective_model_name = model
        if provider == "freellm" and model == "auto":
            try:
                probe = {**payload, "messages": messages[-1:], "stream": False, "max_tokens": 1}
                with req.post(url, headers=headers, json=probe, timeout=10) as pr:
                    if pr.ok:
                        pd = pr.json()
                        if pd.get("model"):
                            effective_model_name = pd["model"]
            except:
                pass

        NO_KNOW = ("je ne sais pas", "je n'ai pas", "pas d'information",
                   "mes connaissances", "i don't know", "i'm not sure",
                   "connaissance", "coupure", "cutoff")

        def _stream_api(msgs):
            full = ""
            try:
                with req.post(url, headers=headers, json={**payload, "messages": msgs}, stream=True, timeout=90) as r:
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if line:
                            line = line.decode("utf-8")
                            if line.startswith("data: "):
                                d = line[6:]
                                if d.strip() == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(d)
                                    c2 = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                                    if c2:
                                        full += c2
                                except Exception:
                                    pass
            except req.exceptions.HTTPError as e:
                code = e.response.status_code
                try:   msg = e.response.json().get("error", {}).get("message", str(e))
                except: msg = str(e)
                return None, f"HTTP {code} — {msg}"
            except Exception as e:
                return None, str(e)
            return full, None

        first_response, err = _stream_api(messages)
        if err:
            yield "data: " + json.dumps({"error": err}) + "\n\n"
            return

        should_search = web_search_enabled or (first_response and any(k in first_response.lower() for k in NO_KNOW))

        if not should_search:
            if first_response:
                yield "data: " + json.dumps({"content": first_response}) + "\n\n"
            yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
            yield "data: [DONE]\n\n"
            return

        # Show initial response + search indicator
        if first_response:
            yield "data: " + json.dumps({"content": first_response}) + "\n\n"
        yield "data: " + json.dumps({"content": "\n\n🔍 *Recherche web en cours...*\n\n"}) + "\n\n"
        try:
            from agent_ia.search import web_search
            results = web_search(messages[-1].get("content", ""))
            if results:
                user_q = messages[-1].get("content", "")
                injected = (
                    f"L'utilisateur a demandé : {user_q}\n\n"
                    f"Voici des résultats web récents :\n{results}\n\n"
                    "Réponds en te basant sur ces résultats."
                )
                msgs2 = messages[:-1] + [{"role": "user", "content": injected}]
                second_response, err2 = _stream_api(msgs2)
                if err2:
                    yield "data: " + json.dumps({"error": err2}) + "\n\n"
                    return
                if second_response:
                    yield "data: " + json.dumps({"content": second_response}) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"content": f"[Search erreur: {e}]"}) + "\n\n"

        yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
        yield "data: [DONE]\n\n"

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


@session_bp.route("/api/upload", methods=["POST"])
def api_upload():
    import os
    from werkzeug.utils import secure_filename
    UPLOAD_DIR = "/tmp/samagent_uploads"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "Aucun fichier."}), 400
    fname = secure_filename(f.filename or "fichier")
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    text_exts = {"txt","md","csv","json","xml","yaml","yml","log","py","js","html","css","sh","conf","ini","cfg","env","toml","batch","ps1","sql","r","java","cpp","h","hpp","c","go","rs","ts","tsx","jsx","vue","php","rb","pl","lua","dart","kt","swift"}

    if ext == "pdf":
        # Extract text from PDF
        try:
            import PyPDF2
            pdf = PyPDF2.PdfReader(f)
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        except ImportError:
            try:
                import pdfminer
                from pdfminer.high_level import extract_text
                text = extract_text(f)
            except ImportError:
                text = "[PDF: installer PyPDF2 ou pdfminer pour extraire le texte]"
    elif ext in text_exts:
        text = f.read().decode("utf-8", errors="replace")
    else:
        # Save binary file, return name only
        path = os.path.join(UPLOAD_DIR, fname)
        f.save(path)
        return jsonify({"content": f"[Fichier binaire: {fname} — {os.path.getsize(path)} octets]"})

    return jsonify({"content": text.strip() or f"[Contenu vide: {fname}]"})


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
