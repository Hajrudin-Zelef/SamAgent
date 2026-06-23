from ddgs import DDGS
import requests

# ── DuckDuckGo ──────────────────────────────────────────────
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
    except Exception as e:
        return f"[DDG erreur: {e}]"

# ── SearxNG ─────────────────────────────────────────────────
SEARXNG_URL = "http://localhost:8080"  # adapte si besoin

def searxng_search(query: str, max_results: int = 5) -> str:
    try:
        r = requests.get(
            f"{SEARXNG_URL}/search",
            params={"q": query, "format": "json", "language": "fr"},
            timeout=10
        )
        r.raise_for_status()
        results = r.json().get("results", [])[:max_results]
        if not results:
            return ""
        return "\n".join(
            f"[{i}] {r.get('title','')}\n{r.get('url','')}\n{r.get('content','')}\n"
            for i, r in enumerate(results, 1)
        )
    except Exception as e:
        return f"[SearxNG erreur: {e}]"

# ── Entrée principale : SearxNG → fallback DDG ───────────────
def web_search(query: str, max_results: int = 5) -> str:
    result = searxng_search(query, max_results)
    if result and not result.startswith("[SearxNG erreur"):
        return result
    return ddg_search(query, max_results)
