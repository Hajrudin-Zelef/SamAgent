#!/usr/bin/env python3
"""
Collecteur de connaissances fraîches — RSS, GitHub, Wikipedia.
Lancement : python3 scripts/collect_fresh.py
Cron     : 0 */6 * * * cd /home/sam/SamAgent && python3 scripts/collect_fresh.py
"""
import os, sys, json, re, time, hashlib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests

BASE = Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FRESH_DIR = BASE / ".sam" / "fresh"
FRESH_DIR.mkdir(parents=True, exist_ok=True)
MAX_AGE_DAYS = 7
REQUEST_TIMEOUT = 15
USER_AGENT = "SamAgent/1.0 FreshCollector (Marexsoft Corporation)"
MAX_ITEMS_PER_FEED = 15

# ══════════════════════════════════════════════════════════════
# SOURCES — RSS + endpoints
# ══════════════════════════════════════════════════════════════

RSS_FEEDS = {
    "tech": [
        # Tech FR
        ("Numerama",      "https://www.numerama.com/feed/"),
        ("Clubic",         "https://www.clubic.com/rss/news/"),
        ("01Net",          "https://www.01net.com/feed/"),
        ("PhonAndroid",    "https://www.phonandroid.com/feed/"),
        ("Frandroid",      "https://www.frandroid.com/feed/"),
        ("Cowcotland",     "https://www.cowcotland.com/feed"),
        ("PauseHardware",  "https://www.canardpc.com/feed/"),
        ("LesNumériques",  "https://www.lesnumeriques.com/rss.xml"),
        # Tech EN
        ("ArsTechnica",    "https://feeds.arstechnica.com/arstechnica/index"),
        ("TechCrunch",     "https://techcrunch.com/feed/"),
        ("TheVerge",       "https://www.theverge.com/rss/index.xml"),
        ("Wired",          "https://www.wired.com/feed/rss"),
        ("HackerNews",     "https://hnrss.org/frontpage"),
        ("TechRadar",      "https://www.techradar.com/feeds/news"),
        ("Tom's Hardware", "https://www.tomshardware.com/feeds/all"),
        ("LDLClab",        "https://www.ldlc.com/rss/news/"),
    ],
    "ia": [
        ("HuggingFace Blog", "https://huggingface.co/blog/feed.xml"),
        ("OpenAI Blog",      "https://openai.com/blog/rss.xml"),
        ("Anthropic Blog",   "https://www.anthropic.com/feed.xml"),
        ("DeepMind Blog",    "https://deepmind.google/blog/feed.xml"),
        ("Meta AI Blog",     "https://about.fb.com/feed/"),
        ("Stability AI",     "https://stability.ai/blog/rss.xml"),
        ("Mistral AI",       "https://mistral.ai/feed.xml"),
        ("ArXiv AI",         "https://rss.arxiv.org/rss/cs.AI"),
        ("VentureBeat AI",   "https://venturebeat.com/category/ai/feed/"),
        ("MIT Tech Review",  "https://www.technologyreview.com/feed/"),
    ],
    "cyber": [
        ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
        ("TheHackerNews",    "https://feeds.feedburner.com/TheHackersNews"),
        ("KrebsOnSecurity",  "https://krebsonsecurity.com/feed/"),
        ("DarkReading",      "https://www.darkreading.com/rss.xml"),
        ("Zataz",            "https://www.zataz.com/feed/"),
        ("CyberScoop",       "https://cyberscoop.com/feed/"),
        ("Schneier",         "https://www.schneier.com/feed/atom/"),
        ("CERT-FR",          "https://www.cert.ssi.gouv.fr/feed/"),
    ],
    "news": [
        ("France24 Tech",   "https://www.france24.com/fr/technologies/rss"),
        ("LeMonde Tech",    "https://www.lemonde.fr/pixels/rss_full.xml"),
        ("Reuters Tech",    "https://www.reutersagency.com/feed/?taxonomy=technology"),
        ("BBC Tech",        "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("Opera News Tech", "https://www.operanews.com/tech/feed"),
    ],
    "sport": [
        ("BasketUSA",       "https://www.basketusa.com/feed/"),
        ("L'Équipe NBA",    "https://www.lequipe.fr/rss"),
    ],
    "github": [
        # GitHub Trending — scrape (pas de RSS officiel)
        ("GitHubTrending",  "https://github.com/trending"),
    ],
    "wikipedia": [
        # Wikipedia — pages populaires récentes
        ("WikiTech",        "https://en.wikipedia.org/w/index.php?title=Special:NewPages&namespace=0"),
    ],
}

# ══════════════════════════════════════════════════════════════
# COLLECTE
# ══════════════════════════════════════════════════════════════

def fetch_rss(name, url):
    """Récupère et parse un flux RSS/Atom."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"}
    try:
        r = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
    except Exception as e:
        print(f"  ⚠ {name}: {e}")
        return []

    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        print(f"  ⚠ {name}: XML invalide")
        return []

    items = []
    # RSS 2.0
    for item in root.iter("item"):
        title = item.findtext("title", "").strip()
        link = item.findtext("link", "").strip()
        desc = item.findtext("description", "").strip()
        pub = item.findtext("pubDate", "")
        if title:
            items.append({"title": title, "link": link, "desc": clean_html(desc), "date": pub, "source": name})

    # Atom
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns) or root.findall("entry"):
            try:
                title_el = entry.find("atom:title", ns)
                if title_el is None:
                    title_el = entry.find("title")
                title = (title_el.text or "").strip() if title_el is not None else ""
                link_el = entry.find("atom:link", ns)
                if link_el is None:
                    link_el = entry.find("link")
                link = link_el.get("href", "").strip() if link_el is not None else ""
                desc_el = entry.find("atom:summary", ns)
                if desc_el is None:
                    desc_el = entry.find("summary")
                desc = clean_html((desc_el.text or "").strip()) if desc_el is not None else ""
                pub_el = entry.find("atom:updated", ns)
                if pub_el is None:
                    pub_el = entry.find("updated")
                pub = (pub_el.text or "").strip() if pub_el is not None else ""
                if title:
                    items.append({"title": title, "link": link, "desc": desc, "date": pub, "source": name})
            except Exception:
                continue

    return items[:MAX_ITEMS_PER_FEED]


def clean_html(text):
    """Nettoie le HTML basique d'une description."""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()[:800]


def scrape_github_trending():
    """Scrape GitHub Trending (pas de RSS officiel)."""
    try:
        r = requests.get("https://github.com/trending", headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
    except Exception as e:
        print(f"  ⚠ GitHub Trending: {e}")
        return []

    items = []
    # Extraction basique des repos
    for match in re.finditer(r'<h2[^>]*>\s*<a[^>]*href="/([^"]+)"[^>]*>([^<]+)</a>\s*</h2>', r.text):
        repo_path = match.group(1).strip()
        repo_name = repo_path.replace("/", " / ")
        desc_match = re.search(r'<p[^>]*>\s*([^<]{10,300})\s*</p>', r.text[match.end():match.end()+500])
        desc = desc_match.group(1).strip() if desc_match else ""
        items.append({
            "title": f"GitHub Trending: {repo_name}",
            "link": f"https://github.com/{repo_path}",
            "desc": desc,
            "date": datetime.now().isoformat(),
            "source": "GitHub Trending",
        })
    return items[:10]


# ══════════════════════════════════════════════════════════════
# SAUVEGARDE
# ══════════════════════════════════════════════════════════════

def save_knowledge(all_items):
    """Sauvegarde structurée dans .sam/fresh/ par catégorie et date."""
    now = datetime.now()
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    today_str = now.strftime("%Y-%m-%d")

    # Organiser par catégorie
    index = {}
    for cat, items in all_items.items():
        if not items:
            continue
        # Déduplication par hash du titre
        seen = set()
        unique = []
        for item in items:
            h = hashlib.md5(item["title"].encode()).hexdigest()
            if h not in seen:
                seen.add(h)
                unique.append(item)
        index[cat] = unique

        # Fichier par catégorie (cumulatif, nettoyé)
        cat_file = FRESH_DIR / f"{cat}.jsonl"
        existing = []
        if cat_file.exists():
            with open(cat_file) as f:
                for line in f:
                    try:
                        entry = json.loads(line)
                        ts = entry.get("collected", "")
                        if ts > cutoff.isoformat():
                            existing.append(entry)
                    except json.JSONDecodeError:
                        continue

        # Ajouter les nouveaux
        for item in unique:
            existing.append({
                "title": item["title"],
                "link": item.get("link", ""),
                "desc": item.get("desc", ""),
                "source": item["source"],
                "collected": now.isoformat(),
            })

        # Dédupliquer et sauver
        seen_titles = set()
        with open(cat_file, "w") as f:
            for entry in sorted(existing, key=lambda x: x.get("collected", ""), reverse=True)[:200]:
                if entry["title"] not in seen_titles:
                    seen_titles.add(entry["title"])
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        print(f"  ✓ {cat}: {len(unique)} nouveaux → {cat_file} ({len(seen_titles)} total)")

    # Index global
    total = sum(len(v) for v in index.values())
    print(f"\n  ★ {total} articles collectés dans .sam/fresh/")
    return index


# ══════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════

def collect():
    print(f"\n  ▸ Collecteur Fresh — {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    print(f"  ▸ Sources : {sum(len(v) for v in RSS_FEEDS.values())} flux RSS + GitHub\n")

    all_items = {}
    for cat, feeds in RSS_FEEDS.items():
        print(f"  [{cat}]")
        items = []
        for name, url in feeds:
            if "github.com/trending" in url:
                items.extend(scrape_github_trending())
            elif "wikipedia.org" in url:
                continue  # Wikipedia scraping plus complexe → à ajouter plus tard
            else:
                items.extend(fetch_rss(name, url))
            time.sleep(0.3)  # Politesse entre les requêtes
        all_items[cat] = items
        print()

    save_knowledge(all_items)

    # Nettoyage IA automatique après collecte
    try:
        from fresh_pipeline.cleaner.clean_fresh import clean_all
        clean_all()
    except Exception as e:
        print(f"  ⚠ Nettoyage IA ignoré: {e}")

    print(f"  ✓ Terminé — prochaine collecte dans 6h\n")


if __name__ == "__main__":
    collect()
