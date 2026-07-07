#!/usr/bin/env python3
"""
Nettoyeur IA — DeepSeek V4 Flash structure, trie et nettoie les données collectées.
Lancement: python3 scripts/clean_fresh.py
Appelé automatiquement après collect_fresh.py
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

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
API_URL = "https://api.deepseek.com/v1/chat/completions"
MODEL = "deepseek-chat"  # Plus rapide pour structuration, moins cher

BATCH_SIZE = 50  # Articles par batch
MAX_ARTICLES_PER_CAT = 80  # Garder max 80 articles par catégorie avant nettoyage
MAX_DESC_LEN = 250  # Tronquer les descriptions longues
COST_PER_1K_INPUT = 0.0002   # $0.20/1M tokens
COST_PER_1K_OUTPUT = 0.00088  # $0.88/1M tokens

SYSTEM_PROMPT = """Nettoie cette liste d'articles. SUPPRIME spam, pubs, doublons, liens morts. Pour chaque article gardé: résumé 1 phrase FR (max 120 chars), score 1-10. Trie par score décroissant. Max 25 articles. Format JSON strict: [{"title":"","link":"","source":"","summary":"","score":8}]"""


def clean_batch(articles: list, batch_num: int) -> list:
    """Envoie un batch d'articles à DeepSeek pour nettoyage."""
    if not API_KEY:
        print("  ⚠ DEEPSEEK_API_KEY non définie dans .env")
        return articles

    # Préparer l'input (tronqué)
    input_lines = []
    for i, art in enumerate(articles):
        title = art.get("title", "")[:200]
        link = art.get("link", "")[:300]
        desc = art.get("desc", "")[:MAX_DESC_LEN]
        src = art.get("source", "")
        input_lines.append(f"[{i}] {title}\n    URL: {link}\n    Source: {src}\n    Description: {desc}")

    user_msg = "Articles à nettoyer:\n\n" + "\n\n".join(input_lines)

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.1,
        "max_tokens": 4096,
        "stream": False,
    }

    try:
        r = requests.post(API_URL, headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        resp = r.json()
        content = resp["choices"][0]["message"]["content"].strip()

        # Extraire le JSON de la réponse (parfois entouré de ```json)
        if content.startswith("```"):
            content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content[:-3]
        cleaned = json.loads(content)
        if isinstance(cleaned, list):
            # Estimer le coût
            usage = resp.get("usage", {})
            input_tokens = usage.get("prompt_tokens", 0)
            output_tokens = usage.get("completion_tokens", 0)
            cost = (input_tokens / 1000) * COST_PER_1K_INPUT + (output_tokens / 1000) * COST_PER_1K_OUTPUT
            print(f"  ✓ batch {batch_num}: {len(articles)} → {len(cleaned)} articles (${cost:.4f})", flush=True)
            return cleaned
        else:
            print(f"  ⚠ batch {batch_num}: format invalide, gardé tel quel")
            return articles
    except json.JSONDecodeError:
        print(f"  ⚠ batch {batch_num}: JSON invalide dans la réponse, gardé tel quel")
        return articles
    except requests.exceptions.HTTPError as e:
        print(f"  ⚠ batch {batch_num}: HTTP {e.response.status_code} — {e.response.text[:100]}")
    except Exception as e:
        print(f"  ⚠ batch {batch_num}: {e}")

    return articles


def clean_category(cat_file: Path) -> tuple:
    """Nettoie une catégorie entière par batches."""
    if not cat_file.exists():
        return 0, 0

    with open(cat_file) as f:
        articles = [json.loads(line) for line in f if line.strip()]

    if not articles:
        return 0, 0

    # Garder les MAX_ARTICLES_PER_CAT plus récents
    articles = articles[:MAX_ARTICLES_PER_CAT]
    original_count = len(articles)
    cleaned_all = []

    # Traiter par batches
    for i in range(0, len(articles), BATCH_SIZE):
        batch = articles[i:i + BATCH_SIZE]
        cleaned = clean_batch(batch, i // BATCH_SIZE + 1)
        cleaned_all.extend(cleaned)
        if i + BATCH_SIZE < len(articles):
            time.sleep(0.5)  # Rate limit politesse

    # Sauvegarder version nettoyée
    cat_name = cat_file.stem
    clean_file = CLEAN_DIR / f"{cat_name}.jsonl"
    with open(clean_file, "w") as f:
        for art in sorted(cleaned_all, key=lambda x: x.get("score", 0), reverse=True):
            f.write(json.dumps(art, ensure_ascii=False) + "\n")

    return original_count, len(cleaned_all)


def clean_all():
    """Nettoie toutes les catégories."""
    if not API_KEY:
        print("  ✗ DEEPSEEK_API_KEY non définie dans .env — ajoute ta clé DeepSeek")
        print("    echo 'DEEPSEEK_API_KEY=sk-...' >> .env")
        return

    print(f"\n  ▸ Nettoyeur IA — DeepSeek Chat — {datetime.now().strftime('%d/%m/%Y %H:%M')}", flush=True)
    print(f"  ▸ Modèle: {MODEL} | Max {MAX_ARTICLES_PER_CAT} articles/catégorie\n", flush=True)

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
