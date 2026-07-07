"""
Moteur RAG local — recherche dans .sam/fresh/ par mots-clés.
Injection automatique dans le contexte LLM avant chaque réponse.
"""
import json
from pathlib import Path
from typing import Optional

BASE = Path(__file__).resolve().parent.parent
FRESH_DIR = BASE / ".sam" / "fresh"
CLEAN_DIR = BASE / ".sam" / "fresh_clean"

# Catégories avec leurs mots-clés de matching
CATEGORY_KEYWORDS = {
    "tech": [
        "ordinateur", "pc", "laptop", "smartphone", "android", "iphone", "ios",
        "processeur", "cpu", "gpu", "carte graphique", "ram", "ssd", "nvme",
        "écran", "moniteur", "clavier", "souris", "imprimante", "routeur",
        "wifi", "bluetooth", "usb", "hdmi", "linux", "windows", "macos",
        "tech", "technologie", "hardware", "composant", "ldlc", "newegg",
        "phonedroid", "frandroid", "numerama", "clubic", "01net",
        "les numériques", "cowcotland", "pause hardware", "nvidia",
        "amd", "intel", "apple", "samsung", "xiaomi", "google pixel",
    ],
    "ia": [
        "ia", "intelligence artificielle", "ai", "machine learning", "ml",
        "deep learning", "llm", "gpt", "chatgpt", "claude", "gemini",
        "mistral", "llama", "openai", "anthropic", "deepmind", "hugging face",
        "stable diffusion", "midjourney", "dalle", "copilot", "cursor",
        "rag", "embedding", "vector", "transformer", "neural network",
        "fine-tuning", "prompt", "token", "agent ia", "tool calling",
        "fonction calling", "open source ai", "local ai", "ollama",
        "vllm", "lm studio", "modèle", "dataset", "benchmark",
    ],
    "cyber": [
        "cybersécurité", "cyber", "sécurité", "hack", "piratage", "ransomware",
        "malware", "virus", "antivirus", "firewall", "vpn", "zero trust",
        "faille", "vulnérabilité", "cve", "exploit", "phishing", "ddos",
        "pentest", "red team", "blue team", "soc", "siem", "iso 27001",
        "rgpd", "gdpr", "chiffrement", "cert-fr", "anssi", "nist",
        "crowdstrike", "sentinelone", "darktrace", "palo alto",
    ],
    "news": [
        "actualité", "actualités", "news", "info", "information",
        "france", "monde", "politique", "économie", "société",
        "france24", "le monde", "reuters", "bbc", "opera news",
        "breaking", "dernière", "aujourd'hui", "crise", "guerre",
    ],
    "sport": [
        "sport", "basket", "nba", "basketusa", "nba news",
        "lebron", "curry", "durant", "jokic", "wembanyama",
        "lakers", "celtics", "warriors", "bulls", "spurs",
        "football", "soccer", "ligue 1", "psg", "om", "real madrid",
    ],
    "github": [
        "github", "repo", "repository", "open source", "projet github",
        "trending", "stars", "fork", "pull request", "commit",
        "python library", "js library", "framework", "tool",
    ],
}

# Cache simple pour éviter de relire les fichiers à chaque requête
_cache = {}
_cache_ts = 0.0
_CACHE_TTL = 300  # 5 minutes


def _load_category(cat: str) -> list:
    """Charge les articles d'une catégorie — préfère la version nettoyée."""
    global _cache, _cache_ts
    import time as _time

    now = _time.time()
    if now - _cache_ts > _CACHE_TTL:
        _cache.clear()
        _cache_ts = now

    if cat in _cache:
        return _cache[cat]

    # Préférer fresh_clean/ (nettoyé par DeepSeek), fallback fresh/
    for data_dir in [CLEAN_DIR, FRESH_DIR]:
        fpath = data_dir / f"{cat}.jsonl"
        if fpath.exists():
            articles = []
            try:
                with open(fpath) as f:
                    for line in f:
                        try:
                            articles.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
            except OSError:
                pass
            if articles:
                _cache[cat] = articles
                return articles

    _cache[cat] = []
    return []


def search(query: str, max_results: int = 8) -> str:
    """Recherche les articles pertinents dans la base de connaissances locale.
    Retourne un texte formaté à injecter dans le prompt LLM, ou '' si rien trouvé."""
    if not query:
        return ""

    query_lower = query.lower()

    # 1. Identifier les catégories pertinentes
    relevant_cats = []
    for cat, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in query_lower)
        if score > 0:
            relevant_cats.append((cat, score))

    # Si aucune catégorie trouvée, chercher dans toutes
    if not relevant_cats:
        relevant_cats = [(cat, 1) for cat in CATEGORY_KEYWORDS]

    # Trier par pertinence
    relevant_cats.sort(key=lambda x: x[1], reverse=True)

    # 2. Charger et scorer les articles
    scored = []
    seen = set()
    for cat, cat_score in relevant_cats[:4]:  # Max 4 catégories
        articles = _load_category(cat)
        for art in articles:
            title = art.get("title", "")
            desc = art.get("desc", "")
            text = f"{title} {desc}".lower()

            # Score simple : nombre de mots de la requête présents dans l'article
            query_words = [w for w in query_lower.split() if len(w) > 2]
            match_score = sum(1 for w in query_words if w in text)
            if match_score == 0:
                continue

            # Boost catégorie + boost titre
            final_score = match_score + cat_score + (2 if any(w in title.lower() for w in query_words) else 0)
            key = art["title"]
            if key not in seen:
                seen.add(key)
                scored.append((final_score, art))

    # 3. Top résultats
    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:max_results]

    if not top:
        return ""

    # 4. Formater
    lines = ["[Connaissances fraîches — Sources récentes]"]
    for score, art in top:
        src = art.get("source", "")
        title = art.get("title", "")
        link = art.get("link", "")
        desc = art.get("desc", "")[:250]
        lines.append(f"• {title}")
        if desc:
            lines.append(f"  {desc}")
        lines.append(f"  Source: {src} ({link})")

    return "\n".join(lines)


def list_categories() -> dict:
    """Liste les catégories disponibles avec leur nombre d'articles."""
    cats = {}
    for cat in CATEGORY_KEYWORDS:
        articles = _load_category(cat)
        if articles:
            cats[cat] = len(articles)
    return cats


def inject_fresh_knowledge(messages: list) -> Optional[str]:
    """Analyse les messages et injecte les connaissances fraîches si pertinentes.
    À appeler depuis le stream endpoint AVANT l'appel LLM."""
    # Extraire la dernière question utilisateur
    user_query = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_query = str(m.get("content", ""))[:3000]
            break

    if not user_query:
        return None

    return search(user_query)
