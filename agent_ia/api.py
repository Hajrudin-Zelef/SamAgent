import sys, json, requests
from .ui import c


def build_headers(api_key, provider_name):
    h = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider_name == "OpenRouter":
        h["HTTP-Referer"] = "https://mediatec.ci"
        h["X-Title"] = "MEDIATEC Agent IA"
    if provider_name == "FreeLLMAPI":
        h["ngrok-skip-browser-warning"] = "true"
    return h


def _fallback_deepseek(messages, secrets_ref):
    if not secrets_ref:
        return ""
    ds_key = secrets_ref.get("api_keys", {}).get("DeepSeek")
    if not ds_key:
        print(c("red", "  [Fallback DeepSeek indisponible — cle manquante]"))
        return ""
    print(c("yellow", "\n  [Fallback → DeepSeek V4 Flash]"))
    return stream_response(
        "https://api.deepseek.com/v1/chat/completions",
        {"Authorization": f"Bearer {ds_key}", "Content-Type": "application/json"},
        messages, "deepseek-v4-flash", "DeepSeek [fallback]",
        secrets_ref=None
    )


def _fallback_groq(messages, secrets_ref):
    if not secrets_ref:
        return ""
    groq_key = secrets_ref.get("api_keys", {}).get("Groq")
    if not groq_key:
        print(c("yellow", "  [Fallback Groq indisponible — cle manquante]"))
        return _fallback_deepseek(messages, secrets_ref)
    print(c("yellow", "\n  [Fallback → Groq llama-3.3-70b]"))
    result = stream_response(
        "https://api.groq.com/openai/v1/chat/completions",
        {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
        messages, "llama-3.3-70b-versatile", "Groq [fallback]",
        secrets_ref=None
    )
    if not result:
        return _fallback_deepseek(messages, secrets_ref)
    return result


def stream_response(url, headers, messages, model_id, provider_name, secrets_ref=None):
    payload = {
        "model": model_id,
        "messages": messages,
        "temperature": 0.3,
        "top_p": 0.7,
        "max_tokens": 1024,
        "stream": True,
    }
    full_response = ""
    try:
        with requests.post(url, headers=headers, json=payload, stream=True, timeout=90) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line:
                    line = line.decode("utf-8")
                    if line.startswith("data: "):
                        data = line[6:]
                        if data.strip() == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk.get("choices", [])
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        content = delta.get("content")
                        if content:
                            sys.stdout.write(c("white", content))
                            sys.stdout.flush()
                            full_response += content
    except requests.exceptions.Timeout:
        print(c("red", "\n  [Timeout — modele trop lent]"))
        return _fallback_groq(messages, secrets_ref)
    except requests.exceptions.HTTPError as e:
        code = e.response.status_code
        try:
            msg = e.response.json().get("error", {}).get("message", str(e))
        except Exception:
            msg = str(e)
        print(c("red", f"\n  [Erreur HTTP {code} : {msg}]"))
        if code == 403:
            print(c("yellow", "  Ce modele necessite une activation : https://build.nvidia.com"))
        return _fallback_groq(messages, secrets_ref)
    except Exception as e:
        print(c("red", f"\n  [Erreur : {e}]"))
        return _fallback_groq(messages, secrets_ref)
    return full_response


def check_credits(provider_name, api_key):
    print()
    if provider_name == "DeepSeek":
        try:
            r = requests.get(
                "https://api.deepseek.com/user/balance",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                timeout=10)
            r.raise_for_status()
            for item in r.json().get("balance_infos", []):
                cur = item.get("currency","USD")
                print(c("yellow", "  Credits DeepSeek :"))
                print(f"  Total     : {c('green', str(item.get('total_balance','?')))} {cur}")
                print(f"  Offerts   : {c('cyan',  str(item.get('granted_balance','?')))} {cur}")
                print(f"  Recharges : {c('cyan',  str(item.get('topped_up_balance','?')))} {cur}")
        except Exception as e:
            print(c("red", f"  Erreur : {e}"))
    elif provider_name == "Groq":
        print(c("yellow", "  Groq — modeles gratuits, pas de credits monetaires."))
        print(c("cyan",   "  Consulte limites : https://console.groq.com/settings/limits"))
    elif provider_name == "OpenRouter":
        try:
            r = requests.get(
                "https://openrouter.ai/api/v1/auth/key",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10)
            r.raise_for_status()
            d = r.json().get("data", {})
            limit = d.get("limit")
            usage = d.get("usage", 0)
            remaining = (limit - usage) if limit else None
            print(c("yellow", "  Credits OpenRouter :"))
            print(f"  Usage     : {c('white', f'${usage:.4f}')}")
            if limit:
                col = "green" if remaining > 1 else "red"
                print(f"  Limite    : {c('white', f'${limit:.4f}')}")
                print(f"  Restant   : {c(col, f'${remaining:.4f}')}")
            else:
                print(f"  Limite    : {c('cyan', 'Illimitee')}")
            print(f"  Free tier : {c('green','Oui') if d.get('is_free_tier') else c('yellow','Non')}")
        except Exception as e:
            print(c("red", f"  Erreur : {e}"))
    elif provider_name == "NVIDIA NIM":
        print(c("yellow", "  NVIDIA n'expose pas de solde via API."))
        print(c("cyan",   "  Consulte : https://build.nvidia.com/settings/billing"))
    elif provider_name.startswith("Local"):
        print(c("cyan", "  Provider local — pas de credits."))
    print()
