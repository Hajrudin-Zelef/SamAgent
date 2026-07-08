"""
Pipeline de recherche multi-niveaux — du plus rapide au plus large.
Priorité:
  1. RAG local  (.sam/fresh/)        → connaissances pré-collectées
  2. OpenSERP   (localhost:7000)     → recherche web locale gratuite
  3. SearxNG    (localhost:8100)     → méta-recherche auto-hébergée
  4. DuckDuckGo (API distante)       → fallback gratuit
"""
import requests
from ddgs import DDGS

# ── Niveau 1 : RAG Local ───────────────────────────────────

def fresh_rag_search(query: str) -> str:
    """Recherche dans la base de connaissances locale."""
    try:
        from agent_ia.fresh import search as fresh_search
        return fresh_search(query, max_results=5)
    except Exception:
        return ""


# ── Niveau 2 : OpenSERP (localhost:7000) ────────────────────

def openserp_search(query: str, max_results: int = 5) -> str:
    """Recherche via OpenSERP MCP (wrapper HTTP local)."""
    try:
        r = requests.get(
            "http://127.0.0.1:7000/search",
            params={"q": query},
            timeout=15,
        )
        if r.status_code == 200:
            data = r.json()
            results = data.get("results", "")
            if results:
                return f"[OpenSERP]\n{results}"
    except Exception:
        pass
    return ""


# ── Niveau 3 : SearxNG ─────────────────────────────────────

SEARXNG_URL = "http://localhost:8100"

def searxng_search(query: str, max_results: int = 5) -> str:
    try:
        r = requests.get(
            f"{SEARXNG_URL}/search",
            params={"q": query, "format": "json", "language": "fr"},
            timeout=10,
        )
        r.raise_for_status()
        results = r.json().get("results", [])[:max_results]
        if not results:
            return ""
        return "\n".join(
            f"[{i}] {r.get('title','')}\n{r.get('url','')}\n{r.get('content','')}\n"
            for i, r in enumerate(results, 1)
        )
    except Exception:
        return ""


# ── Niveau 4 : DuckDuckGo ──────────────────────────────────

def ddg_search(query: str, max_results: int = 5) -> str:
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return ""
        return "\n".join(
            f"[{i}] {r['title']}\n{r['href']}\n{r['body']}\n"
            for i, r in enumerate(results, 1)
        )
    except Exception:
        return ""


# ── Fonction principale — cascade multi-niveaux ────────────

def web_search(query: str, max_results: int = 5) -> str:
    """Recherche multi-niveaux. Retourne le premier résultat non vide."""
    # Niveau 1 : RAG local (toujours en premier — le plus rapide)
    result = fresh_rag_search(query)
    if result:
        return result

    # Niveau 2 : OpenSERP (local gratuit)
    result = openserp_search(query, max_results)
    if result:
        return result

    # Niveau 3 : SearxNG (méta-recherche locale)
    result = searxng_search(query, max_results)
    if result:
        return result

    # Niveau 4 : DuckDuckGo (fallback)
    return ddg_search(query, max_results)
