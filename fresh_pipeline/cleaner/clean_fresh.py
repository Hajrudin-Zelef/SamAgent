#!/usr/bin/env python3
"""
Nettoyeur IA — DeepSeek (primaire) + OpenRouter (fallback).
Structure, trie et nettoie les données collectées.
Lancement automatique après collect_fresh.py
"""
import os, json, sys, time
from pathlib import Path
from datetime import datetime
import requests
from dotenv import load_dotenv

BASE = Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
load_dotenv(BASE / ".env")
FRESH_DIR = BASE / ".sam" / "fresh"
CLEAN_DIR = BASE / ".sam" / "fresh_clean"
CLEAN_DIR.mkdir(parents=True, exist_ok=True)

# ── Configuration API — 3 niveaux (primaire → fallback cloud → local) ──
DEEPSEEK_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OLLAMA_URL = "http://localhost:11434/api/chat"

DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Primaire: DeepSeek Chat
PRIMARY_MODEL = "deepseek-chat"
PRIMARY_KEY = DEEPSEEK_KEY
PRIMARY_URL = DEEPSEEK_URL

# Fallback 1: OpenRouter (cloud gratuit)
FALLBACK1_MODEL = "meta-llama/llama-3.1-8b-instruct"
FALLBACK1_KEY = OPENROUTER_KEY
FALLBACK1_URL = OPENROUTER_URL

# Fallback 2: llama.cpp local (OpenAI-compatible, port 8083)
FALLBACK2_MODEL = "local"  # llama.cpp ignore le model name
FALLBACK2_KEY = "not-needed"
FALLBACK2_URL = "http://localhost:8083/v1/chat/completions"

# Fallback 3: Ollama local (si pas de llama.cpp)
OLLAMA_URL = "http://localhost:11434/api/chat"
FALLBACK3_MODEL = "phi3:mini"
FALLBACK3_KEY = None
FALLBACK3_URL = OLLAMA_URL

BATCH_SIZE = 20
MAX_ARTICLES_PER_CAT = 80
MAX_DESC_LEN = 250

SYSTEM_PROMPT = """Tu es un curator de contenu expert. Nettoie cette liste d'articles.

RÈGLES STRICTES:
1. SUPPRIME: spam, pubs, contenu hors-sujet, articles sans titre valide, liens morts (URL ne commençant pas par http)
2. Pour chaque article GARDÉ, produis:
   - "summary": résumé de 2-3 phrases MAX en français, objectif et informatif
   - "keywords": 3-5 mots-clés principaux en français, séparés par des virgules
   - "urgency": niveau d'urgence de 1 à 5 (5=critique/immédiat, 3=important, 1=anecdotique)
   - "score": score de 1 à 10 (10=majeur/incontournable, 1=mineur)
3. TRIE par score décroissant
4. MAX 20 articles en sortie

Format JSON STRICT (pas de markdown, pas d'explication):
[{"title":"","link":"","source":"","summary":"","keywords":"","urgency":3,"score":8}]"""


def call_ollama(model: str, messages: list, timeout: int = 120) -> dict:
    """Appelle Ollama local (format OpenAI-like via /api/chat)."""
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 4096},
    }
    r = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    # Convertir format Ollama → format OpenAI
    content = data.get("message", {}).get("content", "")
    return {"choices": [{"message": {"content": content}}], "usage": {}}


def call_api(url: str, key: str, model: str, messages: list, timeout: int = 60) -> dict:
    """Appelle une API LLM (DeepSeek, OpenRouter ou Ollama)."""
    if "ollama" in url.lower() or "11434" in url:
        return call_ollama(model, messages, timeout)

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if "openrouter" in url:
        headers["HTTP-Referer"] = "https://mediatec.ci"
        headers["X-Title"] = "SamAgent Fresh Cleaner"

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 4096,
        "stream": False,
    }
    r = requests.post(url, headers=headers, json=payload, timeout=timeout)
    r.raise_for_status()
    return r.json()


def parse_response(resp: dict) -> list:
    """Parse la réponse JSON de l'API."""
    content = resp["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1]
        if content.endswith("```"):
            content = content[:-3]
    return json.loads(content)


def estimate_cost(resp: dict, input_price: float, output_price: float) -> float:
    """Estime le coût d'un appel API."""
    usage = resp.get("usage", {})
    inp = usage.get("prompt_tokens", 0)
    out = usage.get("completion_tokens", 0)
    return (inp / 1000) * input_price + (out / 1000) * output_price


def clean_batch(articles: list, batch_num: int) -> list:
    """Nettoie un batch — DeepSeek primaire, OpenRouter fallback."""
    input_lines = []
    for i, art in enumerate(articles):
        title = art.get("title", "")[:200]
        link = art.get("link", "")[:300]
        desc = art.get("desc", "")[:MAX_DESC_LEN]
        src = art.get("source", "")
        input_lines.append(f"[{i}] {title}\n    URL: {link}\n    Source: {src}\n    Description: {desc}")

    user_msg = "Articles à nettoyer:\n\n" + "\n\n".join(input_lines)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_msg}]

    # Cascade: DeepSeek → OpenRouter → llama.cpp → Ollama
    fallbacks = [
        (PRIMARY_URL, PRIMARY_KEY, PRIMARY_MODEL, "DeepSeek", 0.0002, 0.00088),
        (FALLBACK1_URL, FALLBACK1_KEY, FALLBACK1_MODEL, "OpenRouter", 0.0, 0.0),
        (FALLBACK2_URL, FALLBACK2_KEY, FALLBACK2_MODEL, "llama.cpp", 0.0, 0.0),
        (FALLBACK3_URL, FALLBACK3_KEY, FALLBACK3_MODEL, "Ollama", 0.0, 0.0),
    ]

    for attempt, (url, key, model, label, inp_cost, out_cost) in enumerate(fallbacks):
        if key is None:
            continue  # Skip Ollama si pas configuré

        # Vérifier dispo locale
        if label == "llama.cpp":
            try:
                requests.get("http://localhost:8083/health", timeout=2)
            except Exception:
                continue
        elif label == "Ollama":
            try:
                requests.get("http://localhost:11434/api/tags", timeout=2)
            except Exception:
                continue

        try:
            resp = call_api(url, key, model, messages)
            cleaned = parse_response(resp)
            if isinstance(cleaned, list) and cleaned:
                cost = estimate_cost(resp, inp_cost, out_cost)
                tags = ["✓", "⚠ cloud", "🏠 llama.cpp", "🏠 ollama"]
                tag = tags[min(attempt, 3)]
                print(f"  {tag} batch {batch_num} [{label}]: {len(articles)} → {len(cleaned)} articles (${cost:.4f})", flush=True)
                return cleaned
            else:
                print(f"  ⚠ batch {batch_num} [{label}]: format invalide")
        except json.JSONDecodeError:
            print(f"  ⚠ batch {batch_num} [{label}]: JSON invalide")
        except requests.exceptions.HTTPError as e:
            print(f"  ⚠ batch {batch_num} [{label}]: HTTP {e.response.status_code}")
        except requests.exceptions.ConnectionError:
            print(f"  ⚠ batch {batch_num} [{label}]: connexion refusée")
        except Exception as e:
            print(f"  ⚠ batch {batch_num} [{label}]: {e}")

        if attempt == 0:
            print(f"  → Fallback OpenRouter...", flush=True)
        elif attempt == 1:
            print(f"  → Fallback llama.cpp...", flush=True)
        elif attempt == 2:
            print(f"  → Fallback Ollama...", flush=True)

    print(f"  ✗ batch {batch_num}: échec total, gardé tel quel")
    return articles


def clean_category(cat_file: Path) -> tuple:
    """Nettoie une catégorie entière par batches."""
    if not cat_file.exists():
        return 0, 0

    with open(cat_file) as f:
        articles = [json.loads(line) for line in f if line.strip()]

    if not articles:
        return 0, 0

    articles = articles[:MAX_ARTICLES_PER_CAT]
    original_count = len(articles)
    cleaned_all = []

    for i in range(0, len(articles), BATCH_SIZE):
        batch = articles[i:i + BATCH_SIZE]
        cleaned = clean_batch(batch, i // BATCH_SIZE + 1)
        cleaned_all.extend(cleaned)
        if i + BATCH_SIZE < len(articles):
            time.sleep(0.5)

    cat_name = cat_file.stem
    clean_file = CLEAN_DIR / f"{cat_name}.jsonl"
    with open(clean_file, "w") as f:
        for art in sorted(cleaned_all, key=lambda x: x.get("score", 0), reverse=True):
            f.write(json.dumps(art, ensure_ascii=False) + "\n")

    return original_count, len(cleaned_all)


def clean_all():
    """Nettoie toutes les catégories."""
    primary_ok = bool(PRIMARY_KEY)
    fallback1_ok = bool(FALLBACK1_KEY)

    if not primary_ok and not fallback1_ok:
        print("  ✗ Aucune clé API configurée — ajoute DEEPSEEK_API_KEY et/ou OPENROUTER_API_KEY dans .env")
        return

    # Vérifier modèles locaux
    llama_ok = False
    try:
        r = requests.get("http://localhost:8083/health", timeout=2)
        llama_ok = r.status_code == 200
    except Exception:
        pass

    ollama_ok = False
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=2)
        ollama_ok = r.status_code == 200
    except Exception:
        pass

    mode = "DeepSeek"
    if fallback1_ok:
        mode += " → OpenRouter"
    if llama_ok:
        mode += " → llama.cpp"
    if ollama_ok:
        mode += " → Ollama"
    mode += " | batch 20"

    print(f"\n  ▸ Nettoyeur IA — {mode} — {datetime.now().strftime('%d/%m/%Y %H:%M')}", flush=True)
    print(f"  ▸ Batch: {BATCH_SIZE} articles | Max: {MAX_ARTICLES_PER_CAT}/catégorie\n", flush=True)

    total_before = 0
    total_after = 0

    for cat_file in sorted(FRESH_DIR.glob("*.jsonl")):
        cat = cat_file.stem
        print(f"  [{cat}]")
        before, after = clean_category(cat_file)
        total_before += before
        total_after += after
        print(f"    {before} → {after} articles\n")
        time.sleep(0.3)

    print(f"  ★ {total_before} articles → {total_after} après nettoyage")
    print(f"  ★ Données nettoyées: .sam/fresh_clean/\n")


if __name__ == "__main__":
    clean_all()
