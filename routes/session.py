# SamAgent — Marexsoft Corporation
# Créé par Kouassi Marius

import os, json, uuid, re, urllib.parse, time
from datetime import datetime
import requests as req
from flask import Blueprint, request, jsonify, session, Response

from core.config import PROVIDERS, HISTORY_DIR, SECRETS_FILE, get_sess, set_sess, del_sess
from core.crypto_utils import load_secrets

session_bp = Blueprint("session", __name__)


def _get_api_key(sid, provider_key, sess=None):
    if sess is None:
        sess = get_sess(sid)
    if not sess:
        return None
    pname = PROVIDERS[provider_key]["name"]
    return sess["secrets"].get("api_keys", {}).get(pname)


# ── FreeLLM auto-routing tiers ─────────────────────────────────
FRELLM_LIGHT = [
    "qwen/qwen3-coder:free",
    "qwen/qwen3-next-80b-a3b-instruct:free",
    "arcee-ai/trinity-large-thinking:free",
    "openai/gpt-oss-120b:free",
    "baidu/cobuddy:free",
    "z-ai/glm-4.5-air:free",
    "poolside/laguna-m.1:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "nousresearch/hermes-3-llama-3.1-405b:free",
    "openai/gpt-oss-20b:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3-super-120b-a12b:free",
    "nvidia/nemotron-3-nano-30b-a3b:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "google/gemma-4-26b-a4b-it:free",
    "poolside/laguna-xs.2:free",
    "nvidia/nemotron-nano-9b-v2:free",
    "liquid/lfm-2.5-1.2b-instruct:free",
    "liquid/lfm-2.5-1.2b-thinking:free",
    "minimax/minimax-m2.5:free",
    "llama-3.1-8b-instant",
]

FRELLM_MEDIUM = [
    "llama-3.3-70b-versatile",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "meta/llama-3.3-70b-instruct",
    "meta/llama-3.1-70b-instruct",
]

FRELLM_LARGE = [
    "qwen/qwen3-coder-480b-a35b-instruct",
    "deepseek-ai/deepseek-v4-pro",
    "moonshotai/kimi-k2.6",
    "z-ai/glm-5.1",
    "meta/llama-4-maverick-17b-128e-instruct",
    "nvidia/nemotron-3-super-120b-a12b",
]

FRELLM_TIERS = {
    "light": FRELLM_LIGHT,
    "medium": FRELLM_MEDIUM,
    "large": FRELLM_LARGE,
}

# Vision-capable models for image/document analysis
FRELLM_VISION = [
    "meta/llama-4-maverick-17b-128e-instruct",
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "qwen/qwen3-coder-480b-a35b-instruct",
    "deepseek-ai/deepseek-v4-flash",
    "deepseek-ai/deepseek-v4-pro",
    "mistralai/mistral-large-3-675b-instruct-2512",
    "moonshotai/kimi-k2.6",
    "z-ai/glm-5.1",
    "openrouter/owl-alpha",
]

# Reasoning/thinking models — top-tier reasoning from FreeLLM
FRELLM_REASONING = [
    "deepseek-ai/deepseek-v4-pro",
    "deepseek-ai/deepseek-v4-flash",
    "qwen/qwen3-coder-480b-a35b-instruct",
    "mistralai/mistral-large-3-675b-instruct-2512",
    "moonshotai/kimi-k2.6",
    "meta/llama-4-maverick-17b-128e-instruct",
    "nvidia/nemotron-3-super-120b-a12b",
    "arcee-ai/trinity-large-thinking:free",
    "nvidia/nemotron-3-nano-30b-a3b-reasoning:free",
    "liquid/lfm-2.5-1.2b-thinking:free",
    "z-ai/glm-5.1",
    "openrouter/owl-alpha",
    "meta-llama/llama-4-scout-17b-16e-instruct",
]

# Flash Pool — 6 modèles (3 Groq + 3 Google) pour le mode Flash
FLASH_POOL = [
    ("llama-3.1-8b-instant",    "groq"),
    ("gemma2-9b-it",            "groq"),
    ("llama-3.3-70b-versatile", "groq"),
    ("gemini-2.5-flash",        "google"),
    ("gemma-4-12b-it",         "google"),
    ("gemini-3.5-flash",       "google"),
]

# OpenRouter Moyen — 5 modèles les plus économes
OPENROUTER_MOYEN = [
    "qwen/qwen3-30b-a3b",
    "google/gemma-3-27b-it",
    "microsoft/phi-4",
    "mistralai/mistral-small-3.1",
    "qwen/qwq-32b",
]

# DeepSeek Raisonner
DEEPSEEK_RAISONNER = {
    "thinking": "deepseek-v4-pro",
    "normal": "deepseek-v4-flash",
}

# Keywords for search detection (module-level to avoid Python scoping issues)
NO_KNOW = ("je ne sais pas", "je n'ai pas", "pas d'information",
           "mes connaissances", "i don't know", "i'm not sure",
           "connaissance", "coupure", "cutoff")

def _has_uploaded_content(messages):
    """Check if any user message contains uploaded file/image content."""
    for m in messages:
        if m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, str):
                if content.startswith(("[Contenu du fichier:", "[Fichier binaire:", "[IMAGE_BASE64:")):
                    return True
    return False

def _needs_vision_format(messages):
    """Check if any user message contains image base64 data."""
    for m in messages:
        if m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, str) and "[IMAGE_BASE64:" in content:
                return True
    return False

def _format_vision_messages(messages):
    """Convert [IMAGE_BASE64:...] markers to OpenAI vision format."""
    pattern = r'\[IMAGE_BASE64:([^\]]+)\]'
    formatted = []
    for m in messages:
        content = m.get("content", "")
        if isinstance(content, str) and "[IMAGE_BASE64:" in content:
            parts = re.split(pattern, content)
            content_parts = []
            for i, part in enumerate(parts):
                if i % 2 == 0:
                    txt = part.strip()
                    if txt:
                        content_parts.append({"type": "text", "text": txt})
                else:
                    content_parts.append({"type": "image_url", "image_url": {"url": part}})
            if not content_parts:
                content_parts.append({"type": "text", "text": ""})
            formatted.append({"role": m["role"], "content": content_parts})
        else:
            formatted.append(m)
    return formatted

def _classify_query(messages):
    user_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_msg = str(m.get("content", ""))[:2000]
            break
    length = len(user_msg)
    if length < 80:
        return "light"
    code_kw = ("```", "def ", "function ", "class ", "import ", "const ",
               "implement", "cree un", "ecris un", "code", "programme", "algorithme")
    analysis_kw = ("analyse", "compare", "explique en detail", "raisonne", "pourquoi",
                   "comment fonctionne", "difference", "architecture", "conception")
    has_code = any(k in user_msg.lower() for k in code_kw)
    has_analysis = any(k in user_msg.lower() for k in analysis_kw)
    if length > 500 or (length > 200 and (has_code or has_analysis)):
        return "large"
    if length > 150 or has_code or has_analysis:
        return "medium"
    return "light"


def _validate_local_url(url, engine):
    """Validate local_url is a private/local IP (SSRF protection).
    Returns (is_valid, resolved_url) where resolved_url uses the IP to prevent TOCTOU/DNS rebinding."""
    import socket, ipaddress
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or "localhost"
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return (True, url)
    # Resolve DNS once, use IP to prevent TOCTOU/DNS rebinding
    try:
        ips = socket.getaddrinfo(host, parsed.port or 80)
    except Exception:
        return (False, url)
    for family, _, _, _, sockaddr in ips:
        ip = sockaddr[0]
        try:
            addr = ipaddress.ip_address(ip)
            if addr.is_private or addr.is_loopback:
                # Rebuild URL with IP instead of hostname
                netloc = ip
                if parsed.port:
                    netloc = f"{ip}:{parsed.port}"
                resolved = urllib.parse.urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment))
                return (True, resolved)
        except ValueError:
            continue
    return (False, url)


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
    session["user_authenticated"] = True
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
    thinking_mode = data.get("thinking", False)
    conv_memory = (data.get("conv_memory") or "")[:5000]

    def generate():
        nonlocal local_url
        import logging
        _log = logging.getLogger("samagent.stream")
        deadline = time.time() + 600  # 10 min max
        # Map effort to temperature
        temp_map = {"low": 0.7, "medium": 0.3, "high": 0.1}
        temperature = temp_map.get(effort, 0.3)
        # 1. Skill actif → injecté dans le system prompt
        sam_skill = sess.get("sam_skill") if sess else None
        if sam_skill and messages:
            skill_prompt = sam_skill["prompt"]
            sys_idx = next((i for i, m in enumerate(messages) if m.get("role") == "system"), None)
            if sys_idx is not None:
                messages[sys_idx]["content"] = skill_prompt + "\n\n" + messages[sys_idx]["content"]
            else:
                messages.insert(0, {"role": "system", "content": skill_prompt})

        # 1.5 Mémoire de cette conversation → injectée dans system prompt
        if conv_memory:
            sys_idx = next((i for i, m in enumerate(messages) if m.get("role") == "system"), None)
            mem_block = f"\n\n[Résumé de cette conversation]\n{conv_memory}"
            if sys_idx is not None:
                messages[sys_idx]["content"] += mem_block
            elif messages:
                messages[0]["content"] += mem_block

        # 2. Date actuelle → injectée dans le system prompt
        from datetime import datetime as _dt
        now_str = _dt.now().strftime("%d/%m/%Y à %H:%M")
        date_block = f"\n\n[Date actuelle : {now_str}. Tu es en 2026. Tes connaissances sont à jour jusqu'à mi-2026. Pour les questions d'actualité récente, appuie-toi sur les connaissances fraîches fournies ou les résultats de recherche web.]"
        sys_idx_d = next((i for i, m in enumerate(messages) if m.get("role") == "system"), None)
        if sys_idx_d is not None:
            messages[sys_idx_d]["content"] += date_block
        elif messages:
            messages[0]["content"] += date_block

        # 2.3 RAG Local — injecté seulement sur demande explicite de l'utilisateur
        # (le doute post-réponse est déjà géré par le mécanisme NO_KNOW → web_search,
        #  qui inclut le RAG local en premier niveau de sa cascade)
        FRESH_KEYWORDS = ("actualité", "actualités", "récent", "récente", "dernière",
                           "dernières", "aujourd'hui", "ce mois", "cette semaine",
                           "en ce moment", "nouveauté", "2026")
        fresh_knowledge = None
        last_user_msg = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        wants_fresh = any(k in str(last_user_msg).lower() for k in FRESH_KEYWORDS)
        if wants_fresh:
            try:
                from agent_ia.fresh import inject_fresh_knowledge
                fresh_knowledge = inject_fresh_knowledge(messages)
            except Exception:
                fresh_knowledge = None
        if fresh_knowledge:
            user_idx = next((i for i in range(len(messages)-1, -1, -1) if messages[i].get("role") == "user"), None)
            if user_idx is not None:
                messages[user_idx]["content"] = (
                    f"{fresh_knowledge}\n\n"
                    f"[Question de l'utilisateur]\n{messages[user_idx]['content']}"
                )

        # 2.5 Recherche web proactive (mode Fresh) → injectée AVANT l'appel LLM
        fresh_search_results = None
        if web_search_enabled and messages:
            yield "data: " + json.dumps({"content": "\n\n🔍 *Recherche web en cours...*\n\n"}) + "\n\n"
            try:
                from agent_ia.search import web_search
                user_q_fresh = ""
                for m in reversed(messages):
                    if m.get("role") == "user":
                        user_q_fresh = str(m.get("content", ""))[:3000]
                        break
                if user_q_fresh:
                    fresh_search_results = web_search(user_q_fresh)
            except Exception:
                fresh_search_results = None
            if fresh_search_results:
                user_idx = next((i for i in range(len(messages)-1, -1, -1) if messages[i].get("role") == "user"), None)
                if user_idx is not None:
                    messages[user_idx]["content"] = (
                        f"[Résultats de recherche web en direct]\n{fresh_search_results}\n\n"
                        f"[Question de l'utilisateur]\n{messages[user_idx]['content']}"
                    )

        # 3. Contexte one-shot → préfixé au dernier message user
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
        if not is_local and model != "auto" and model not in PROVIDERS[provider].get("models", {}):
            yield "data: " + json.dumps({"error": f"Modèle '{model}' inconnu pour {PROVIDERS[provider]['name']}."}) + "\n\n"
            return

        if is_local:
            valid, local_url = _validate_local_url(local_url, engine)
            if not valid:
                yield "data: " + json.dumps({"error": "URL locale invalide (refusée)"}) + "\n\n"
                return
            if thinking_mode:
                temperature = 0.0
            if engine == "ollama":
                url     = local_url.rstrip("/") + "/api/chat"
                payload = {
                    "model": model,
                    "messages": messages,
                    "stream": True,
                    "options": {
                        "num_ctx": 4096,
                        "num_predict": 2048,
                    },
                    "keep_alive": "5m",
                }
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
                    _log.error("Local Ollama error: %s", e)
                    yield "data: " + json.dumps({"error": "Erreur de connexion au modèle local (Ollama)"}) + "\n\n"
            else:
                url     = local_url.rstrip("/") + "/v1/chat/completions"
                headers = {"Content-Type": "application/json"}
                payload = {"model": model, "messages": messages, "stream": True, "max_tokens": 2048}
                if thinking_mode:
                    payload["temperature"] = 0.0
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
                    _log.error("Local API error: %s", e)
                    yield "data: " + json.dumps({"error": f"Erreur connexion modèle local ({url}): {e}"}) + "\n\n"
            return

        api_key = _get_api_key(sid, provider, sess)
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
        # Auto-routing FreeLLM
        if provider == "freellm" and model == "auto":
            if _has_uploaded_content(messages):
                model_list = FRELLM_VISION
                tier = "vision"
            elif thinking_mode:
                model_list = FRELLM_REASONING
                tier = "thinking"
                payload["max_tokens"] = 8192
            else:
                tier = _classify_query(messages)
                model_list = FRELLM_TIERS[tier]
            routing = sess.setdefault("freellm_routing", {})
            last_model = routing.get(f"{tier}_last")
            # Round-robin: start after the last used model
            if last_model and last_model in model_list:
                idx = (model_list.index(last_model) + 1) % len(model_list)
            else:
                idx = 0
            candidates = model_list[idx:] + model_list[:idx]
            chosen = None
            r = None
            for candidate in candidates:
                try:
                    api_msgs = _format_vision_messages(messages) if _needs_vision_format(messages) else messages
                    r = req.post(url, headers=headers,
                        json={**payload, "model": candidate, "messages": api_msgs},
                        stream=True, timeout=(5, 15))
                    r.raise_for_status()
                    chosen = candidate
                    break
                except Exception:
                    r = None
                    continue
            if not chosen:
                yield "data: " + json.dumps({"error": "Modele FreeLLMAPI indisponible (timeout)"}) + "\n\n"
                return
            # Persist routing state (async, non-bloquant)
            routing[f"{tier}_last"] = chosen
            sess["freellm_routing"] = routing
            effective_model_name = chosen
            # Stream first response in real-time
            full = ""
            for line in r.iter_lines():
                if line:
                    line = line.decode("utf-8")
                    if line.startswith("data: "):
                        d = line[6:]
                        if d.strip() == "[DONE]":
                            break
                        try:
                            chunk = json.loads(d)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            reasoning = delta.get("reasoning_content", "")
                            if reasoning:
                                yield "data: " + json.dumps({"type": "thinking", "content": reasoning}) + "\n\n"
                            c = delta.get("content", "")
                            if c:
                                full += c
                                yield "data: " + json.dumps({"content": c}) + "\n\n"
                        except Exception:
                            pass
            # Web search detection
            should_search = (web_search_enabled and not fresh_search_results) or (full and any(k in full.lower() for k in NO_KNOW))
            if not should_search:
                yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
                yield "data: [DONE]\n\n"
                return
            # Search follow-up with same model
            if full:
                yield "data: " + json.dumps({"content": full}) + "\n\n"
            yield "data: " + json.dumps({"content": "\n\n\U0001f50d *Recherche web en cours...*\n\n"}) + "\n\n"
            try:
                from agent_ia.search import web_search
                user_q = (messages[-1].get("content", "") or "")[:3000]
                results = web_search(user_q)
                if results:
                    user_q = messages[-1].get("content", "")
                    injected = (
                        f"L'utilisateur a demand\u00e9 : {user_q}\n\n"
                        f"Voici des r\u00e9sultats web r\u00e9cents :\n{results}\n\n"
                        "R\u00e9ponds en te basant sur ces r\u00e9sultats."
                    )
                    msgs2 = messages[:-1] + [{"role": "user", "content": injected}]
                    with req.post(url, headers=headers,
                        json={**payload, "model": chosen, "messages": msgs2},
                        stream=True, timeout=90) as r2:
                        r2.raise_for_status()
                        for line in r2.iter_lines():
                            if line:
                                line = line.decode("utf-8")
                                if line.startswith("data: "):
                                    d = line[6:]
                                    if d.strip() == "[DONE]":
                                        break
                                    try:
                                        chunk = json.loads(d)
                                        delta2 = chunk.get("choices", [{}])[0].get("delta", {})
                                        reasoning2 = delta2.get("reasoning_content", "")
                                        if reasoning2:
                                            yield "data: " + json.dumps({"type": "thinking", "content": reasoning2}) + "\n\n"
                                        c = delta2.get("content", "")
                                        if c:
                                            yield "data: " + json.dumps({"content": c}) + "\n\n"
                                    except Exception:
                                        pass
            except Exception as e:
                yield "data: " + json.dumps({"content": f"[Search erreur: {e}]"}) + "\n\n"
            yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
            yield "data: [DONE]\n\n"
            return

        # ── Flash auto-routing (Groq + Google) ──────────
        if provider == "groq" and model == "auto":
            import random
            groq_key = _get_api_key(sid, "groq", sess)
            google_key = _get_api_key(sid, "google", sess)

            available = [(m, p) for (m, p) in FLASH_POOL
                         if (p == "groq" and groq_key) or (p == "google" and google_key)]
            random.shuffle(available)
            chosen = None
            r = None
            for candidate_model, candidate_provider in available:
                if candidate_provider == "groq":
                    if not groq_key:
                        continue
                    c_url = PROVIDERS["groq"]["url"]
                    c_headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
                else:  # google
                    if not google_key:
                        continue
                    c_url = PROVIDERS["google"]["url"]
                    c_headers = {"Authorization": f"Bearer {google_key}", "Content-Type": "application/json"}
                fail_reason = None
                try:
                    r = req.post(c_url, headers=c_headers,
                        json={**payload, "model": candidate_model, "messages": messages},
                        stream=True, timeout=(5, 15))
                    r.raise_for_status()
                    chosen = candidate_model
                    url = c_url
                    headers = c_headers
                    break
                except req.exceptions.HTTPError as e:
                    fail_reason = f"{candidate_model}: HTTP {e.response.status_code if e.response is not None else '?'}"
                    _log.warning("[flash] %s", fail_reason)
                    r = None
                    continue
                except Exception as e:
                    fail_reason = f"{candidate_model}: {type(e).__name__} {e}"
                    _log.warning("[flash] %s", fail_reason)
                    r = None
                    continue
            if not chosen:
                if not groq_key and not google_key:
                    err_msg = "Aucune clé API Groq/Google configurée."
                else:
                    err_msg = "Aucun modèle Flash disponible (tous ont échoué — voir logs serveur)."
                yield "data: " + json.dumps({"error": err_msg}) + "\n\n"
                return
            effective_model_name = chosen
            full = ""
            for line in r.iter_lines():
                if line:
                    line = line.decode("utf-8")
                    if line.startswith("data: "):
                        d = line[6:]
                        if d.strip() == "[DONE]":
                            break
                        try:
                            chunk = json.loads(d)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            reasoning = delta.get("reasoning_content", "")
                            if reasoning:
                                yield "data: " + json.dumps({"type": "thinking", "content": reasoning}) + "\n\n"
                            c = delta.get("content", "")
                            if c:
                                full += c
                                yield "data: " + json.dumps({"content": c}) + "\n\n"
                        except Exception:
                            pass
            should_search = (web_search_enabled and not fresh_search_results) or (full and any(k in full.lower() for k in NO_KNOW))
            if not should_search:
                yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
                yield "data: [DONE]\n\n"
                return
            if full:
                yield "data: " + json.dumps({"content": full}) + "\n\n"
            yield "data: " + json.dumps({"content": "\n\n🔍 *Recherche web en cours...*\n\n"}) + "\n\n"
            try:
                from agent_ia.search import web_search
                user_q = (messages[-1].get("content", "") or "")[:3000]
                results = web_search(user_q)
                if results:
                    user_q = messages[-1].get("content", "")
                    injected = (
                        f"L'utilisateur a demandé : {user_q}\n\n"
                        f"Voici des résultats web récents :\n{results}\n\n"
                        "Réponds en te basant sur ces résultats."
                    )
                    msgs2 = messages[:-1] + [{"role": "user", "content": injected}]
                    with req.post(url, headers=headers,
                        json={**payload, "model": chosen, "messages": msgs2},
                        stream=True, timeout=90) as r2:
                        r2.raise_for_status()
                        for line in r2.iter_lines():
                            if line:
                                line = line.decode("utf-8")
                                if line.startswith("data: "):
                                    d = line[6:]
                                    if d.strip() == "[DONE]":
                                        break
                                    try:
                                        chunk = json.loads(d)
                                        delta2 = chunk.get("choices", [{}])[0].get("delta", {})
                                        reasoning2 = delta2.get("reasoning_content", "")
                                        if reasoning2:
                                            yield "data: " + json.dumps({"type": "thinking", "content": reasoning2}) + "\n\n"
                                        c = delta2.get("content", "")
                                        if c:
                                            yield "data: " + json.dumps({"content": c}) + "\n\n"
                                    except Exception:
                                        pass
            except Exception as e:
                yield "data: " + json.dumps({"content": f"[Search erreur: {e}]"}) + "\n\n"
            yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
            yield "data: [DONE]\n\n"
            return

        # ── OpenRouter Moyen auto-routing ──────────────
        if provider == "openrouter" and model == "auto":
            routing = sess.setdefault("openrouter_routing", {})
            last_model = routing.get("moyen_last")
            ml = OPENROUTER_MOYEN
            if last_model and last_model in ml:
                idx = (ml.index(last_model) + 1) % len(ml)
            else:
                idx = 0
            candidates = ml[idx:] + ml[:idx]
            chosen = None
            r = None
            for candidate in candidates:
                try:
                    r = req.post(url, headers=headers,
                        json={**payload, "model": candidate, "messages": messages},
                        stream=True, timeout=(5, 15))
                    r.raise_for_status()
                    chosen = candidate
                    break
                except Exception:
                    r = None
                    continue
            if not chosen:
                yield "data: " + json.dumps({"error": "Aucun modèle OpenRouter disponible (timeout)"}) + "\n\n"
                return
            routing["moyen_last"] = chosen
            sess["openrouter_routing"] = routing
            effective_model_name = chosen
            full = ""
            for line in r.iter_lines():
                if line:
                    line = line.decode("utf-8")
                    if line.startswith("data: "):
                        d = line[6:]
                        if d.strip() == "[DONE]":
                            break
                        try:
                            chunk = json.loads(d)
                            delta = chunk.get("choices", [{}])[0].get("delta", {})
                            reasoning = delta.get("reasoning_content", "")
                            if reasoning:
                                yield "data: " + json.dumps({"type": "thinking", "content": reasoning}) + "\n\n"
                            c = delta.get("content", "")
                            if c:
                                full += c
                                yield "data: " + json.dumps({"content": c}) + "\n\n"
                        except Exception:
                            pass
            should_search = (web_search_enabled and not fresh_search_results) or (full and any(k in full.lower() for k in NO_KNOW))
            if not should_search:
                yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
                yield "data: [DONE]\n\n"
                return
            if full:
                yield "data: " + json.dumps({"content": full}) + "\n\n"
            yield "data: " + json.dumps({"content": "\n\n🔍 *Recherche web en cours...*\n\n"}) + "\n\n"
            try:
                from agent_ia.search import web_search
                user_q = (messages[-1].get("content", "") or "")[:3000]
                results = web_search(user_q)
                if results:
                    user_q = messages[-1].get("content", "")
                    injected = (
                        f"L'utilisateur a demandé : {user_q}\n\n"
                        f"Voici des résultats web récents :\n{results}\n\n"
                        "Réponds en te basant sur ces résultats."
                    )
                    msgs2 = messages[:-1] + [{"role": "user", "content": injected}]
                    with req.post(url, headers=headers,
                        json={**payload, "model": chosen, "messages": msgs2},
                        stream=True, timeout=90) as r2:
                        r2.raise_for_status()
                        for line in r2.iter_lines():
                            if line:
                                line = line.decode("utf-8")
                                if line.startswith("data: "):
                                    d = line[6:]
                                    if d.strip() == "[DONE]":
                                        break
                                    try:
                                        chunk = json.loads(d)
                                        delta2 = chunk.get("choices", [{}])[0].get("delta", {})
                                        reasoning2 = delta2.get("reasoning_content", "")
                                        if reasoning2:
                                            yield "data: " + json.dumps({"type": "thinking", "content": reasoning2}) + "\n\n"
                                        c = delta2.get("content", "")
                                        if c:
                                            yield "data: " + json.dumps({"content": c}) + "\n\n"
                                    except Exception:
                                        pass
            except Exception as e:
                yield "data: " + json.dumps({"content": f"[Search erreur: {e}]"}) + "\n\n"
            yield "data: " + json.dumps({"_model": effective_model_name}) + "\n\n"
            yield "data: [DONE]\n\n"
            return

        # ── DeepSeek Raisonner ──────────────────────────
        if provider == "deepseek":
            if model == "auto":
                payload["model"] = "deepseek-v4-pro"
            # Paramètre officiel DeepSeek V4 pour activer/désactiver le raisonnement
            # (par défaut l'API renvoie thinking=enabled si non précisé — on force explicitement)
            payload["thinking"] = {"type": "enabled" if thinking_mode else "disabled"}
            if thinking_mode:
                payload["reasoning_effort"] = effort if effort in ("low", "medium", "high") else "high"
                payload["max_tokens"] = 8192

        effective_model_name = payload.get("model", model)


        def _stream_api(msgs):
            """Stream API call — yields (type, content) tuples en temps réel.
            type: 'thinking' (raisonnement DeepThink) ou 'content' (réponse normale)."""
            try:
                with req.post(url, headers=headers, json={**payload, "messages": msgs}, stream=True, timeout=(10, 60)) as r:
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
                                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                                    # DeepThink: raisonnement du modèle (gris)
                                    reasoning = delta.get("reasoning_content", "")
                                    if reasoning:
                                        yield ("thinking", reasoning)
                                    # Réponse normale
                                    c2 = delta.get("content", "")
                                    if c2:
                                        yield ("content", c2)
                                except Exception:
                                    pass
            except req.exceptions.HTTPError as e:
                code = e.response.status_code
                try:   msg = e.response.json().get("error", {}).get("message", str(e))
                except: msg = str(e)
                yield ("error", f"HTTP {code} — {msg}")
            except Exception as e:
                yield ("error", str(e))

        # Stream real-time: thinking puis réponse
        full, think_full = "", ""
        stream_error = None
        for ev_type, ev_content in _stream_api(messages):
            if ev_type == "error":
                stream_error = ev_content
                break
            elif ev_type == "thinking":
                think_full += ev_content
                yield "data: " + json.dumps({"type": "thinking", "content": ev_content}) + "\n\n"
            elif ev_type == "content":
                full += ev_content
                yield "data: " + json.dumps({"content": ev_content}) + "\n\n"

        if stream_error:
            yield "data: " + json.dumps({"error": stream_error}) + "\n\n"
            return

        first_response = full
        err = None
        if err:
            yield "data: " + json.dumps({"error": err}) + "\n\n"
            return

        if time.time() > deadline:
            yield "data: " + json.dumps({"error": "Timeout — la requête a dépassé 10 minutes"}) + "\n\n"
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
            user_q = (messages[-1].get("content", "") or "")[:3000]
            results = web_search(user_q)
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
    sid = session.get("sid")
    if not sid or not get_sess(sid):
        return jsonify({"models": [], "error": "Non authentifié"})
    data   = request.json
    url    = data.get("url", "http://localhost:11434").rstrip("/")
    engine = data.get("engine", "ollama")
    valid, url = _validate_local_url(url, engine)
    if not valid:
        return jsonify({"models": [], "error": "URL non autorisée"})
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
    conv_data = {
        "date":     datetime.now().isoformat(),
        "title":    data.get("title", ""),
        "provider": data.get("provider", ""),
        "model":    data.get("model", ""),
        "profile":  data.get("profile", ""),
        "messages": data.get("messages", []),
    }
    from core.crypto_utils import encrypt_file_data
    with open(fpath + ".enc", "wb") as f:
        f.write(encrypt_file_data(conv_data))
    return jsonify({"file": fname})
