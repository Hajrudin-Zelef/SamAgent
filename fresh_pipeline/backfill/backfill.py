#!/usr/bin/env python3
"""
Backfill historique — HackerNews + Wikipedia + ArXiv.
One-shot: lance une fois, peuple .sam/fresh_archive/ avec ~2000-3000 articles.
Stratégie: prend les meilleurs articles de chaque mois (jan 2025 → aujourd'hui).
"""
import os, sys, json, time, gzip, hashlib
from datetime import datetime, timedelta
from pathlib import Path
import requests

BASE = Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
ARCHIVE_DIR = BASE / ".sam" / "fresh_archive"
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(BASE))

USER_AGENT = "SamAgent/1.0 BackfillCollector (Marexsoft Corporation)"
TIMEOUT = 30
TOP_PER_MONTH = 80  # Meilleurs articles par mois
START_DATE = datetime(2025, 1, 1)
END_DATE = datetime.now()

# ── Source 1: HackerNews API (gratuit, depuis 2006) ────────

HN_TOP_STORIES = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"


def fetch_hn_top() -> list:
    """Récupère les top stories HN (actuelles + archives mensuelles via Algolia)."""
    items = []
    current = START_DATE
    while current < END_DATE:
        # Utiliser l'API Algolia HN pour chercher par mois
        month_start = int(current.timestamp())
        next_month = current.replace(day=28) + timedelta(days=4)
        next_month = next_month.replace(day=1)
        month_end = int(next_month.timestamp())

        url = (f"https://hn.algolia.com/api/v1/search_by_date?"
               f"query=technology&tags=story&numericFilters=points>10,"
               f"created_at_i>{month_start},created_at_i<{month_end}&hitsPerPage=50")

        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            r.raise_for_status()
            hits = r.json().get("hits", [])
            for hit in hits[:TOP_PER_MONTH // 2]:
                items.append({
                    "title": hit.get("title", ""),
                    "link": hit.get("url", f"https://news.ycombinator.com/item?id={hit.get('objectID')}"),
                    "desc": hit.get("story_text", "")[:300] if hit.get("story_text") else "",
                    "source": "HackerNews",
                    "collected": datetime.fromtimestamp(hit.get("created_at_i", 0)).isoformat() if hit.get("created_at_i") else current.isoformat(),
                    "score": min(10, (hit.get("points", 0) or 0) // 50 + 5),
                    "keywords": "tech, hackernews",
                    "urgency": 3,
                })
        except Exception:
            pass

        print(f"  HackerNews {current.strftime('%Y-%m')}: {len(items)} articles")
        current = next_month
        time.sleep(0.5)  # Rate limit

    return items[-2000:]  # Garder max 2000


# ── Source 2: Wikipedia — pages populaires ──────────────────

def fetch_wiki_popular(months: int = 18) -> list:
    """Récupère les pages Wikipedia les plus vues par mois."""
    items = []
    current = START_DATE

    while current < END_DATE:
        year, month = current.year, current.month
        # API Wikimedia: top articles par mois
        url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
               f"en.wikipedia/all-access/{year}/{month:02d}/all-days")

        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
            articles = data.get("items", [])[0].get("articles", []) if data.get("items") else []
            for art in articles[:TOP_PER_MONTH // 2]:
                title = art.get("article", "").replace("_", " ")
                if not title or title.startswith("Special:") or title.startswith("Wikipedia:"):
                    continue
                items.append({
                    "title": title,
                    "link": f"https://en.wikipedia.org/wiki/{art.get('article', '')}",
                    "desc": f"Article Wikipedia populaire ({art.get('views', 0)} vues)",
                    "source": "Wikipedia",
                    "collected": f"{year}-{month:02d}-15T00:00:00",
                    "score": min(10, art.get("views", 0) // 100000 + 3),
                    "keywords": title.lower().replace(" ", ", "),
                    "urgency": 2,
                })
        except Exception as e:
            pass

        print(f"  Wikipedia {current.strftime('%Y-%m')}: {len([i for i in items if current.strftime('%Y-%m') in i['collected']])} articles")
        current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
        time.sleep(0.3)

    return items


# ── Source 3: ArXiv AI/CS papers ────────────────────────────

def fetch_arxiv_recent() -> list:
    """Récupère les papiers ArXiv CS.AI populaires via l'API."""
    items = []
    topics = ["cs.AI", "cs.CL", "cs.CV"]

    for topic in topics:
        try:
            url = (f"http://export.arxiv.org/api/query?"
                   f"search_query=cat:{topic}&sortBy=submittedDate&sortOrder=descending&"
                   f"max_results=50&start=0")
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            r.raise_for_status()

            # Parse basique XML
            entries = r.text.split("<entry>")
            for entry in entries[1:]:
                title_start = entry.find("<title>") + 7
                title_end = entry.find("</title>")
                title = entry[title_start:title_end].strip() if title_start > 6 else ""

                summary_start = entry.find("<summary>") + 9
                summary_end = entry.find("</summary>")
                summary = entry[summary_start:summary_end].strip()[:300] if summary_start > 8 else ""

                id_start = entry.find("<id>") + 4
                id_end = entry.find("</id>")
                arxiv_id = entry[id_start:id_end].strip() if id_start > 3 else ""

                if title:
                    items.append({
                        "title": title,
                        "link": arxiv_id,
                        "desc": summary,
                        "source": f"ArXiv/{topic}",
                        "collected": datetime.now().isoformat(),
                        "score": 7,
                        "keywords": f"arxiv, {topic.replace('.', ' ').lower()}, research",
                        "urgency": 3,
                    })
        except Exception:
            pass

        print(f"  ArXiv {topic}: {len([i for i in items if i['source'] == f'ArXiv/{topic}'])} articles")
        time.sleep(0.5)

    return items


# ── Sauvegarde ──────────────────────────────────────────────

def save_backfill(items: list):
    """Sauvegarde dans fresh_archive/ (compressé)."""
    if not items:
        print("  ✗ Aucun article à sauvegarder")
        return

    # Déduplication
    seen = set()
    unique = []
    for item in items:
        h = hashlib.sha256(item["title"].encode()).hexdigest()
        if h not in seen:
            seen.add(h)
            unique.append(item)

    # Grouper par source
    by_source = {}
    for item in unique:
        src = item["source"].split("/")[0]
        by_source.setdefault(src, []).append(item)

    total = 0
    for src, arts in by_source.items():
        # Trier par score décroissant
        arts.sort(key=lambda x: x.get("score", 0), reverse=True)
        fpath = ARCHIVE_DIR / f"backfill_{src.lower()}.jsonl.gz"

        existing = []
        if fpath.exists():
            try:
                with gzip.open(fpath, "rt", encoding="utf-8") as f:
                    for line in f:
                        try:
                            existing.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
            except Exception:
                pass

        all_arts = arts + existing
        all_arts.sort(key=lambda x: x.get("score", 0), reverse=True)

        with gzip.open(fpath, "wt", encoding="utf-8", compresslevel=6) as f:
            for art in all_arts[:500]:  # Max 500 par source
                f.write(json.dumps(art, ensure_ascii=False) + "\n")

        count = min(len(all_arts), 500)
        size_kb = fpath.stat().st_size / 1024
        print(f"  ✓ {src}: {count} articles → {fpath.name} ({size_kb:.0f}KB)")
        total += count

    print(f"\n  ★ {total} articles backfill sauvegardés dans fresh_archive/")


# ── Main ────────────────────────────────────────────────────

def run_backfill():
    print(f"\n  ▸ Backfill historique — {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    print(f"  ▸ Période: {START_DATE.strftime('%b %Y')} → {END_DATE.strftime('%b %Y')}")
    print(f"  ▸ Cible: ~{TOP_PER_MONTH} articles/mois\n")

    all_items = []

    print("  [HackerNews — historique mensuel]")
    hn = fetch_hn_top()
    all_items.extend(hn)
    print(f"    Total: {len(hn)} articles\n")

    print("  [Wikipedia — pages populaires]")
    wiki = fetch_wiki_popular()
    all_items.extend(wiki)
    print(f"    Total: {len(wiki)} articles\n")

    print("  [ArXiv — papiers récents]")
    arxiv = fetch_arxiv_recent()
    all_items.extend(arxiv)
    print(f"    Total: {len(arxiv)} articles\n")

    save_backfill(all_items)
    print("  ✓ Backfill terminé\n")


if __name__ == "__main__":
    run_backfill()
