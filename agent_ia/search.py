"""
Pipeline de recherche multi-niveaux — du plus rapide au plus large.
Priorité:
  1. RAG local  (.sam/fresh/)        → connaissances pré-collectées
  2. OpenSERP   (localhost:7000)     → recherche web locale gratuite
  3. TrendsMCP  (API distante)       → tendances 25+ sources
  4. SearxNG    (localhost:8080)     → méta-recherche auto-hébergée
  5. DuckDuckGo (API distante)       → fallback gratuit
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


# ── Niveau 3 : TrendsMCP ──────────────────────────────────

TRENDSMCP_KEY = ""  # Mettre ta clé API ici ou dans .env

def trendsmcp_search(query: str) -> str:
    """Tendances via TrendsMCP API."""
    if not TRENDSMCP_KEY:
        try:
            import os as _os
            key = _os.environ.get("TRENDSMCP_KEY", "")
        except Exception:
            key = ""
        if not key:
            return ""

    try:
        r = requests.post(
            "https://api.trendsmcp.ai/mcp",
            headers={
                "Authorization": f"Bearer {TRENDSMCP_KEY or key}",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "search_trends",
                    "arguments": {"query": query},
                },
            },
            timeout=10,
        )
        if r.status_code == 200:
            content = r.json().get("result", {}).get("content", [])
            if content:
                texts = [c.get("text", "") for c in content if isinstance(c, dict)]
                result = "\n".join(texts)
                if result:
                    return f"[TrendsMCP]\n{result}"
    except Exception:
        pass
    return ""


# ── Niveau 4 : SearxNG ─────────────────────────────────────

SEARXNG_URL = "http://localhost:8080"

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


# ── Niveau 5 : DuckDuckGo ──────────────────────────────────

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

    # Niveau 3 : TrendsMCP (tendances)
    result = trendsmcp_search(query)
    if result:
        return result

    # Niveau 4 : SearxNG (méta-recherche)
    result = searxng_search(query, max_results)
    if result:
        return result

    # Niveau 5 : DuckDuckGo (fallback)
    return ddg_search(query, max_results)
