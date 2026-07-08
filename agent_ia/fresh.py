"""
Moteur RAG sémantique — TF-IDF + cosine similarity + cache LRU.
Recherche dans .sam/fresh_clean/ ou .sam/fresh/.
Injection automatique dans le contexte LLM avant chaque réponse.
"""
import json, math, gzip, time as _time
from collections import OrderedDict
from pathlib import Path
from typing import Optional

BASE = Path(__file__).resolve().parent.parent
FRESH_DIR = BASE / ".sam" / "fresh"
CLEAN_DIR = BASE / ".sam" / "fresh_clean"
ARCHIVE_DIR = BASE / ".sam" / "fresh_archive"

# ── Cache LRU (50 dernières requêtes) ──────────────────────
_QUERY_CACHE = OrderedDict()
_CACHE_MAX = 50

# ── Cache articles (5 min TTL) ────────────────────────────
_articles_cache = {}
_articles_ts = 0.0
_ARTICLES_TTL = 300

# ── Index BM25 (recalculé quand le cache expire) ───────────
_bm25_docs = []      # [(article, {term: bm25_weight}, doc_length)]
_index_ready = False


def _tokenize(text: str) -> list:
    """Tokenisation simple: mots >= 2 chars, minuscules, sans accents basiques."""
    # Nettoyage léger
    cleaned = ""
    for c in text.lower():
        if c.isalnum() or c in "éèêëàâîïôöùûç- ":
            cleaned += c
        else:
            cleaned += " "
    return [w for w in cleaned.split() if len(w) >= 2]


def _build_index():
    """Construit l'index TF-IDF sur tous les articles."""
    global _bm25_docs, _index_ready, _articles_cache, _articles_ts

    # Charger: clean (prioritaire) + archives (historique)
    all_articles = []
    # D'abord le contenu frais (clean ou raw)
    for data_dir in [CLEAN_DIR, FRESH_DIR]:
        for pattern in ["*.jsonl.gz", "*.jsonl"]:
            for fpath in sorted(data_dir.glob(pattern)):
                if fpath.name.startswith("_"):
                    continue
                try:
                    opener = gzip.open if fpath.suffix == ".gz" else open
                    with opener(fpath, "rt", encoding="utf-8") as f:
                        for line in f:
                            try:
                                all_articles.append(json.loads(line))
                            except json.JSONDecodeError:
                                continue
                except Exception:
                    continue
        if all_articles:
            break  # Prend clean en priorité, ignore raw si clean dispo
    # Puis les archives (toujours)
    for pattern in ["*.jsonl.gz", "*.jsonl"]:
        for fpath in sorted(ARCHIVE_DIR.glob(pattern)):
            if fpath.name.startswith("_"):
                continue
            try:
                opener = gzip.open if fpath.suffix == ".gz" else open
                with opener(fpath, "rt", encoding="utf-8") as f:
                    for line in f:
                        try:
                            all_articles.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
            except Exception:
                continue

    _articles_cache["__all__"] = all_articles
    _articles_ts = _time.time()

    if not all_articles:
        _index_ready = True
        return

    # BM25: k1=1.5 (saturation), b=0.75 (length normalization)
    k1, b = 1.5, 0.75

    # 1. Tokeniser chaque document
    docs = []
    doc_lengths = []
    for art in all_articles:
        title = art.get("title", "")
        summary = art.get("summary", art.get("desc", ""))
        tokens = _tokenize(f"{title} {summary}")
        docs.append(tokens)
        doc_lengths.append(len(tokens))

    N = len(docs)
    avgdl = sum(doc_lengths) / N if N > 0 else 1

    # 2. Calculer IDF
    df = {}
    for tokens in docs:
        for term in set(tokens):
            df[term] = df.get(term, 0) + 1
    idf = {term: math.log((N - df[term] + 0.5) / (df[term] + 0.5) + 1) for term in df}

    # 3. Calculer vecteurs TF pour BM25
    _bm25_docs = []
    for i, tokens in enumerate(docs):
        tf = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        dl = doc_lengths[i]
        vec = {}
        for t, freq in tf.items():
            idf_val = idf.get(t, 0)
            # BM25 term weight
            numerator = freq * (k1 + 1)
            denominator = freq + k1 * (1 - b + b * dl / avgdl)
            vec[t] = idf_val * numerator / denominator
        _bm25_docs.append((all_articles[i], vec, dl))

    _index_ready = True


def _bm25_score(query_tokens: list, doc_vec: dict) -> float:
    """Score BM25 entre une requête et un document."""
    score = 0.0
    for t in query_tokens:
        if t in doc_vec:
            score += doc_vec[t]
    return score


def _cosine_similarity(vec1: dict, vec2: dict) -> float:
    """Cosine similarity entre deux vecteurs sparse (dicts)."""
    dot = sum(vec1.get(k, 0) * vec2.get(k, 0) for k in set(vec1) | set(vec2))
    norm1 = math.sqrt(sum(v ** 2 for v in vec1.values()))
    norm2 = math.sqrt(sum(v ** 2 for v in vec2.values()))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


def _ensure_index():
    """Vérifie que l'index est à jour."""
    global _index_ready, _articles_ts
    if not _index_ready or (_time.time() - _articles_ts > _ARTICLES_TTL):
        _build_index()


def search(query: str, max_results: int = 8) -> str:
    """Recherche sémantique TF-IDF + cosine similarity + cache LRU."""
    if not query:
        return ""

    # Cache LRU
    cache_key = query.lower().strip()[:200]
    if cache_key in _QUERY_CACHE:
        _QUERY_CACHE.move_to_end(cache_key)
        return _QUERY_CACHE[cache_key]

    _ensure_index()
    articles = _articles_cache.get("__all__", [])
    if not articles:
        return ""

    # Tokeniser la requête (garder termes uniques pour BM25)
    query_tokens = list(set(_tokenize(query)))
    if not query_tokens:
        return ""

    # BM25 score pour chaque document
    scored = []
    for art, doc_vec, doc_len in _bm25_docs:
        score = _bm25_score(query_tokens, doc_vec)
        if score > 0.01:
            boost = art.get("score", 5) / 10.0
            final_score = score * 0.7 + boost * 0.3
            scored.append((final_score, art))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:max_results]

    if not top:
        # Fallback: keyword matching simple
        query_lower = query.lower()
        for art in articles:
            text = f"{art.get('title','')} {art.get('summary', art.get('desc',''))}".lower()
            words_in = sum(1 for w in query_tokens if w in text)
            if words_in >= 2:
                scored.append((words_in * 0.5, art))
        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:max_results]

    if not top:
        _QUERY_CACHE[cache_key] = ""
        _evict_lru()
        return ""

    # Formater
    lines = ["[Connaissances fraîches — Recherche sémantique]"]
    for score, art in top:
        src = art.get("source", "")
        title = art.get("title", "")
        link = art.get("link", "")
        summary = art.get("summary", art.get("desc", ""))[:250]
        urgency = art.get("urgency", "")
        kw = art.get("keywords", "")
        lines.append(f"• {title}")
        if summary:
            lines.append(f"  {summary}")
        extra = []
        if kw:
            extra.append(f"Mots-clés: {kw}")
        if urgency:
            extra.append(f"Urgence: {urgency}/5")
        if extra:
            lines.append(f"  {' | '.join(extra)}")
        lines.append(f"  Source: {src} ({link})")

    result = "\n".join(lines)

    # Stocker dans le cache LRU
    _QUERY_CACHE[cache_key] = result
    _evict_lru()

    return result


def _evict_lru():
    """Évince les entrées les plus anciennes si le cache dépasse la limite."""
    while len(_QUERY_CACHE) > _CACHE_MAX:
        _QUERY_CACHE.popitem(last=False)


def list_categories() -> dict:
    """Liste les catégories disponibles avec leur nombre d'articles."""
    _ensure_index()
    articles = _articles_cache.get("__all__", [])
    cats = {}
    for art in articles:
        src = art.get("source", "inconnu")
        cats[src] = cats.get(src, 0) + 1
    # Regrouper par catégorie connue
    result = {}
    for src, count in sorted(cats.items(), key=lambda x: x[1], reverse=True):
        result[src] = count
    return result


def inject_fresh_knowledge(messages: list) -> Optional[str]:
    """Analyse les messages et injecte les connaissances fraîches si pertinentes."""
    user_query = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_query = str(m.get("content", ""))[:3000]
            break

    if not user_query:
        return None

    return search(user_query)
