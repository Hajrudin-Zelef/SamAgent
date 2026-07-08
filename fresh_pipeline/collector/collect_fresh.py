#!/usr/bin/env python3
"""
Collecteur de connaissances fraîches — RSS, GitHub, Wikipedia.
Lancement : python3 scripts/collect_fresh.py
Cron     : 0 */6 * * * cd /home/sam/SamAgent && python3 scripts/collect_fresh.py
"""
import os, sys, json, re, time, hashlib, gzip
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests

BASE = Path(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
FRESH_DIR = BASE / ".sam" / "fresh"
ARCHIVE_DIR = BASE / ".sam" / "fresh_archive"
FRESH_DIR.mkdir(parents=True, exist_ok=True)
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
MAX_AGE_DAYS = 30  # Rotation: archive après 30 jours
REQUEST_TIMEOUT = 15
USER_AGENT = "SamAgent/1.0 FreshCollector (Marexsoft Corporation)"
MAX_ITEMS_PER_FEED = 15

# ══════════════════════════════════════════════════════════════
# SOURCES — RSS + endpoints
# ══════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════
# TIERS DE QUALITÉ — A (toujours), B (1 run/2), C (1 run/4)
# ══════════════════════════════════════════════════════════════
TIER_A = {"HackerNews", "ArXiv AI", "BleepingComputer", "TheHackerNews",
          "CERT-FR", "KrebsOnSecurity", "Schneier", "OpenAI Blog",
          "Anthropic Blog", "HuggingFace Blog", "Mistral AI", "DeepMind Blog",
          "GitHubTrending"}
TIER_B = {"ArsTechnica", "TechCrunch", "TheVerge", "Wired", "MIT Tech Review",
          "DarkReading", "CyberScoop", "VentureBeat AI", "Stability AI",
          "Meta AI Blog", "BBC Tech", "LeMonde Tech"}
# Tout le reste = Tier C

RSS_FEEDS = {
    "tech": [
        ("Numerama",      "https://www.numerama.com/feed/",         "B"),
        ("Clubic",         "https://www.clubic.com/feed/technologies-d-avenir/intelligence-artificielle/rss", "C"),
        ("01Net",          "https://www.01net.com/feed/",            "C"),
        ("PhonAndroid",    "https://www.phonandroid.com/feed/",      "C"),
        ("Frandroid",      "https://www.frandroid.com/feed/",        "B"),
        ("PauseHardware",  "https://www.canardpc.com/feed/",         "B"),
        ("LesNumériques",  "https://www.lesnumeriques.com/rss.xml",  "C"),
        ("ArsTechnica",    "https://feeds.arstechnica.com/arstechnica/index", "A"),
        ("TechCrunch",     "https://techcrunch.com/feed/",           "B"),
        ("TheVerge",       "https://www.theverge.com/rss/index.xml",  "B"),
        ("Wired",          "https://www.wired.com/feed/rss",         "B"),
        ("HackerNews",     "https://hnrss.org/frontpage",            "A"),
        ("TechRadar",      "https://www.techradar.com/feeds/news",   "C"),
        ("Tom's Hardware", "https://www.tomshardware.com/feeds/all",  "C"),
        ("Presse-citron",  "https://www.presse-citron.net/feed",     "C"),
        ("Korben",         "https://korben.info/feed",               "C"),
    ],
    "ia": [
        ("HuggingFace Blog", "https://huggingface.co/blog/feed.xml", "A"),
        ("OpenAI Blog",      "https://openai.com/blog/rss.xml",      "A"),
        ("DeepMind Blog",    "https://deepmind.google/blog/rss.xml",  "A"),
        ("Meta AI Blog",     "https://about.fb.com/feed/",           "B"),
        ("ArXiv AI",         "https://rss.arxiv.org/rss/cs.AI",      "A"),
        ("VentureBeat AI",   "https://venturebeat.com/category/ai/feed/", "B"),
        ("MIT Tech Review",  "https://www.technologyreview.com/feed/", "B"),
        ("Anthropic Watch",  "https://hnrss.org/newest?q=Anthropic", "A"),
        ("Mistral Watch",    "https://hnrss.org/newest?q=Mistral+AI", "A"),
        ("MarkTechPost",     "https://www.marktechpost.com/feed/",   "B"),
    ],
    "cyber": [
        ("BleepingComputer", "https://www.bleepingcomputer.com/feed/", "A"),
        ("TheHackerNews",    "https://feeds.feedburner.com/TheHackersNews", "A"),
        ("KrebsOnSecurity",  "https://krebsonsecurity.com/feed/",     "A"),
        ("DarkReading",      "https://www.darkreading.com/rss.xml",   "B"),
        ("Zataz",            "https://www.zataz.com/feed/",           "C"),
        ("CyberScoop",       "https://cyberscoop.com/feed/",          "B"),
        ("Schneier",         "https://www.schneier.com/feed/atom/",   "A"),
        ("CERT-FR",          "https://www.cert.ssi.gouv.fr/feed/",    "A"),
    ],
    "news": [
        ("France24 Tech",   "https://www.france24.com/fr/%C3%A9co-tech/rss", "C"),
        ("LeMonde Tech",    "https://www.lemonde.fr/pixels/rss_full.xml",   "B"),
        ("BBC Tech",        "https://feeds.bbci.co.uk/news/technology/rss.xml", "B"),
        ("Opera News Tech", "https://www.operanews.com/tech/feed",  "C"),
        ("Guardian Tech",   "https://www.theguardian.com/technology/rss", "C"),
    ],
    "finance": [
        ("Reuters Business", "https://www.reuters.com/business/rss", "B"),
        ("Bloomberg Tech",   "https://feeds.bloomberg.com/technology/news.rss", "B"),
        ("WSJ Tech",         "https://feeds.a.dj.com/rss/RSSWSJD.xml", "C"),
        ("Les Echos Tech",   "https://www.lesechos.fr/tech-medias/rss.php", "C"),
    ],
    "science": [
        ("Nature",           "https://www.nature.com/nature.rss", "A"),
        ("Science.org",      "https://www.science.org/rss/news_current.xml", "A"),
        ("NewScientist",     "https://www.newscientist.com/feed/", "B"),
        ("Futura Sciences",  "https://www.futura-sciences.com/rss/actualites.xml", "C"),
    ],
    "geopolitique": [
        ("Le Monde International", "https://www.lemonde.fr/international/rss_full.xml", "B"),
        ("Foreign Affairs",  "https://www.foreignaffairs.com/feed", "A"),
        ("CFR",              "https://www.cfr.org/feed", "B"),
        ("France24 Monde",   "https://www.france24.com/fr/monde/rss", "C"),
    ],
    "sport": [
        ("BasketUSA",       "https://www.basketusa.com/feed/",       "C"),
        ("ESPN NBA",        "https://www.espn.com/espn/rss/nba/news","C"),
    ],
    "github": [
        ("GitHubTrending",  "https://github.com/trending",           "A"),
    ],
    "wikipedia": [
        ("WikiTech",        "https://en.wikipedia.org/w/index.php?title=Special:NewPages&namespace=0", "C"),
    ],
}

# ══════════════════════════════════════════════════════════════
# FILTRE DE PERTINENCE — mots-clés pondérés par catégorie
# ══════════════════════════════════════════════════════════════
RELEVANCE_KEYWORDS = {
    "tech": {
        "ia": 3, "intelligence artificielle": 3, "ai": 3, "llm": 3, "gpt": 3,
        "processeur": 3, "cpu": 3, "gpu": 3, "nvidia": 3, "amd": 2, "intel": 2,
        "carte graphique": 3, "rtx": 3, "radeon": 2,
        "smartphone": 2, "iphone": 2, "android": 2, "pixel": 2, "samsung": 2,
        "linux": 2, "windows": 2, "macos": 2, "apple": 2,
        "cybersécurité": 3, "sécurité": 2, "faille": 3, "vulnérabilité": 3,
        "open source": 2, "github": 2, "framework": 2, "api": 2,
        "cloud": 2, "aws": 2, "azure": 2, "devops": 2, "kubernetes": 2,
        "donnée": 1, "data": 1, "big data": 2,
    },
    "ia": {
        "llm": 3, "gpt": 3, "claude": 3, "gemini": 3, "mistral": 3, "llama": 3,
        "transformer": 3, "neural": 2, "deep learning": 3, "machine learning": 2,
        "rag": 2, "embedding": 2, "vector": 2, "token": 2, "prompt": 2,
        "fine-tuning": 3, "benchmark": 2, "dataset": 2, "open source": 2,
        "agent": 2, "tool calling": 2, "function calling": 2,
        "multimodal": 2, "vision": 2, "image generation": 2, "video": 2,
        "sécurité ia": 3, "alignment": 3, "safety": 3, "red teaming": 3,
        "inférence": 2, "training": 2, "gpu": 2, "nvidia": 2, "tpu": 2,
        "raisonnement": 3, "coding": 2, "code generation": 2,
    },
    "cyber": {
        "ransomware": 3, "malware": 3, "phishing": 3, "ddos": 3, "exploit": 3,
        "cve": 3, "zero day": 3, "vulnérabilité": 3, "faille": 3, "patch": 2,
        "apt": 3, "threat": 3, "intrusion": 3, "breach": 3, "data leak": 3,
        "chiffrement": 2, "crypto": 2, "authentification": 2, "mfa": 2,
        "firewall": 2, "vpn": 2, "zero trust": 3, "siem": 2, "soc": 2,
        "pentest": 2, "red team": 3, "bug bounty": 2, "responsible disclosure": 2,
        "rgpd": 2, "gdpr": 2, "compliance": 1, "iso 27001": 2,
    },
    "finance": {
        "bourse": 3, "marché": 3, "action": 3, "crypto": 3, "bitcoin": 3,
        "etf": 3, "fed": 3, "bce": 3, "inflation": 3, "taux": 3,
        "récession": 3, "croissance": 3, "pib": 2, "investissement": 2,
        "banque": 2, "fintech": 2, "wall street": 3, "nasdaq": 2,
        "sp500": 2, "dollar": 2, "euro": 2, "matière première": 2,
        "pétrole": 2, "or": 2, "énergie": 2, "startup": 2, "levée de fonds": 3,
        "introduction bourse": 3, "ipo": 3, "fusion": 2, "acquisition": 2,
    },
    "science": {
        "découverte": 3, "recherche": 3, "étude": 3, "publication": 3,
        "biologie": 2, "génétique": 3, "crispr": 3, "adn": 2, "arn": 2,
        "physique": 2, "quantique": 3, "astronomie": 2, "espace": 2, "nasa": 3,
        "climate": 3, "climat": 3, "réchauffement": 3, "biodiversité": 2,
        "médecine": 2, "vaccin": 3, "cancer": 3, "neuroscience": 3,
        "chimie": 2, "matériaux": 2, "énergie": 2, "fusion nucléaire": 3,
    },
    "geopolitique": {
        "guerre": 3, "conflit": 3, "diplomatie": 3, "sommet": 3,
        "otan": 3, "onu": 3, "union européenne": 3, "bresil": 2, "chine": 3,
        "russie": 3, "ukraine": 3, "taiwan": 3, "corée": 2, "iran": 3,
        "israël": 3, "palestine": 3, "élection": 3, "président": 3,
        "sanction": 3, "embargo": 3, "traité": 2, "accord": 2, "alliance": 2,
        "g20": 2, "g7": 2, "brics": 2, "défense": 2, "armée": 2,
        "cyber attaque": 3, "espionnage": 3, "renseignement": 2,
    },
}
# QUALITY_THRESHOLD défini plus bas (après _quality_score)

# ══════════════════════════════════════════════════════════════
# DÉDUPLICATION GLOBALE — hash SHA256 des titres (cross-catégorie)
# ══════════════════════════════════════════════════════════════
_GLOBAL_HASHES = set()  # Mémoire du run en cours
_GLOBAL_HASH_FILE = FRESH_DIR / ".global_hashes.json"


def _load_global_hashes():
    """Charge les hashes vus lors des runs précédents (30 jours)."""
    global _GLOBAL_HASHES
    cutoff = datetime.now() - timedelta(days=30)
    if _GLOBAL_HASH_FILE.exists():
        try:
            data = json.loads(_GLOBAL_HASH_FILE.read_text())
            _GLOBAL_HASHES = {h for h, ts in data.items() if ts > cutoff.isoformat()}
        except Exception:
            _GLOBAL_HASHES = set()


def _save_global_hashes():
    """Sauvegarde les hashes vus (limités à 50 000)."""
    now = datetime.now().isoformat()
    data = {h: now for h in list(_GLOBAL_HASHES)[:50000]}
    _GLOBAL_HASH_FILE.write_text(json.dumps(data))


def _is_duplicate(title: str) -> bool:
    """Vérifie si un titre (normalisé) a déjà été vu."""
    h = hashlib.sha256(title.lower().strip()[:300].encode()).hexdigest()
    if h in _GLOBAL_HASHES:
        return True
    _GLOBAL_HASHES.add(h)
    return False


def _source_authority(source_name: str) -> int:
    """Score d'autorité de la source (1-10)."""
    if source_name in TIER_A:
        return 10
    if source_name in {"ArsTechnica", "TechCrunch", "TheVerge", "Wired", "BBC Tech",
                       "LeMonde Tech", "DarkReading", "CyberScoop", "VentureBeat AI",
                       "Frandroid", "PauseHardware", "Stability AI", "Meta AI Blog",
                       "MIT Tech Review"}:
        return 7
    return 4


def _freshness_score(date_str: str) -> int:
    """Score de fraîcheur basé sur la date (1-10)."""
    if not date_str:
        return 5  # Date inconnue → neutre
    try:
        # Tenter plusieurs formats de date RSS/Atom
        for fmt in ["%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
                     "%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z",
                     "%Y-%m-%dT%H:%M:%SZ"]:
            try:
                dt = datetime.strptime(date_str.strip(), fmt)
                break
            except ValueError:
                continue
        else:
            return 5

        # Calculer l'âge en heures
        age_hours = (datetime.now() - dt.replace(tzinfo=None)).total_seconds() / 3600
        if age_hours <= 6:
            return 10
        if age_hours <= 24:
            return 9
        if age_hours <= 72:
            return 7
        if age_hours <= 168:  # 1 semaine
            return 5
        if age_hours <= 720:  # 1 mois
            return 3
        return 1
    except Exception:
        return 5


def _quality_score(title: str, desc: str, source: str, category: str, date_str: str = "") -> int:
    """Score composite de qualité (1-10).
    = autorité(30%) + fraîcheur(30%) + pertinence(40%)"""
    authority = _source_authority(source)
    freshness = _freshness_score(date_str)

    keywords = RELEVANCE_KEYWORDS.get(category, {})
    text = f"{title} {desc}".lower()
    kw_score = 0
    for kw, weight in keywords.items():
        if kw in text:
            kw_score += weight
    # Normaliser: max ~15 → 10
    relevance = min(10, int(kw_score * 10 / 15))

    final = int(authority * 0.3 + freshness * 0.3 + relevance * 0.4)
    return max(1, min(10, final))


QUALITY_THRESHOLD = 6  # Score minimum pour garder un article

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
    """Sauvegarde gzip + rotation 30j + index keywords/dates."""
    now = datetime.now()
    cutoff = now - timedelta(days=MAX_AGE_DAYS)

    _load_global_hashes()
    total_filtered = 0
    total_irrelevant = 0
    global_index = {}  # Index global: {kw: [(date, cat, title), ...]}

    for cat, items in all_items.items():
        if not items:
            continue

        unique = []
        for item in items:
            if _is_duplicate(item["title"]):
                total_filtered += 1
                continue
            score = _quality_score(
                item["title"], item.get("desc", ""),
                item.get("source", ""), cat,
                item.get("date", item.get("pub", ""))
            )
            if score >= QUALITY_THRESHOLD:
                item["_score"] = score
                unique.append(item)
            else:
                total_irrelevant += 1
        if not unique:
            continue

        # Charger existant
        cat_file = FRESH_DIR / f"{cat}.jsonl.gz"
        cat_file_raw = FRESH_DIR / f"{cat}.jsonl"
        existing = []

        # Lire depuis .gz (prioritaire) ou .jsonl (migration)
        for src in [cat_file, cat_file_raw]:
            if src.exists():
                try:
                    opener = gzip.open if src.suffix == ".gz" else open
                    with opener(src, "rt", encoding="utf-8") as f:
                        for line in f:
                            try:
                                entry = json.loads(line)
                                if entry.get("collected", "") > cutoff.isoformat():
                                    existing.append(entry)
                            except json.JSONDecodeError:
                                continue
                    break
                except Exception:
                    continue

        for item in unique:
            existing.append({
                "title": item["title"],
                "link": item.get("link", ""),
                "desc": item.get("desc", ""),
                "source": item["source"],
                "collected": now.isoformat(),
                "score": item.get("_score", 0),
            })

        # Dédupliquer + trier
        seen_titles = set()
        sorted_entries = sorted(existing, key=lambda x: (x.get("score", 0), x.get("collected", "")), reverse=True)[:200]

        # Sauver en .gz (compression 70-80%)
        with gzip.open(cat_file, "wt", encoding="utf-8", compresslevel=6) as f:
            for entry in sorted_entries:
                if entry["title"] not in seen_titles:
                    seen_titles.add(entry["title"])
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        # Nettoyer l'ancien .jsonl non compressé
        if cat_file_raw.exists():
            cat_file_raw.unlink()

        # Index keywords
        for entry in sorted_entries:
            kw = entry.get("keywords", entry.get("_kw", ""))
            date = entry.get("collected", "")[:10]
            for k in kw.split(",")[:3]:
                k = k.strip().lower()
                if k and len(k) > 2:
                    global_index.setdefault(k, []).append((date, cat, entry["title"][:100]))

        size_kb = cat_file.stat().st_size / 1024 if cat_file.exists() else 0
        print(f"  ✓ {cat}: {len(unique)} pertinents → {cat_file.name} ({len(seen_titles)} total, {size_kb:.0f}KB)")

    _save_global_hashes()

    # Sauver index global
    index_file = FRESH_DIR / "_index.json.gz"
    with gzip.open(index_file, "wt", encoding="utf-8") as f:
        json.dump(global_index, f, ensure_ascii=False)

    # Rotation: archiver articles > 30 jours
    archived = _rotate_old_articles(now)

    total = sum(len(v) for v in all_items.values() if v)
    print(f"\n  ★ {total} collectés | {total_filtered} doublons | {total_irrelevant} non pertinents | {archived} archivés")


def _rotate_old_articles(now):
    """Archive les articles de plus de MAX_AGE_DAYS jours dans fresh_archive/."""
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    archived = 0
    for cat_file in list(FRESH_DIR.glob("*.jsonl.gz")) + list(FRESH_DIR.glob("*.jsonl")):
        kept, old = [], []
        try:
            opener = gzip.open if cat_file.suffix == ".gz" else open
            with opener(cat_file, "rt", encoding="utf-8") as f:
                for line in f:
                    try:
                        entry = json.loads(line)
                        if entry.get("collected", "") > cutoff.isoformat():
                            kept.append(entry)
                        else:
                            old.append(entry)
                    except json.JSONDecodeError:
                        continue
        except Exception:
            continue

        if old:
            # Sauver les archivés
            archive_file = ARCHIVE_DIR / f"{cat_file.stem.replace('.jsonl','')}.jsonl.gz"
            existing_old = []
            if archive_file.exists():
                try:
                    with gzip.open(archive_file, "rt", encoding="utf-8") as f:
                        for line in f:
                            try:
                                existing_old.append(json.loads(line))
                            except json.JSONDecodeError:
                                continue
                except Exception:
                    pass
            with gzip.open(archive_file, "wt", encoding="utf-8") as f:
                for e in existing_old + old:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")

            # Réécrire le fichier sans les vieux
            with gzip.open(cat_file if cat_file.suffix == ".gz" else cat_file.with_suffix(".jsonl.gz"),
                          "wt", encoding="utf-8") as f:
                for e in kept:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            archived += len(old)

    return archived


# ══════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════

def collect():
    now = datetime.now()
    run_hour = now.hour
    # Tier C : collecté seulement à 00h et 12h (2×/jour)
    # Tier B : collecté 3 runs sur 4 (sauf 06h)
    collect_tier_c = run_hour in (0, 12)
    collect_tier_b = run_hour != 6

    total_sources = sum(len(v) for v in RSS_FEEDS.values())
    active_sources = 0
    for cat, feeds in RSS_FEEDS.items():
        for name, url, tier in feeds:
            if tier == "C" and not collect_tier_c:
                continue
            if tier == "B" and not collect_tier_b:
                continue
            active_sources += 1

    print(f"\n  ▸ Collecteur Fresh — {now.strftime('%d/%m/%Y %H:%M')}")
    print(f"  ▸ Sources actives : {active_sources}/{total_sources} (Tiers: A toujours, B {'✓' if collect_tier_b else '✗'}, C {'✓' if collect_tier_c else '✗'})\n")

    all_items = {}
    for cat, feeds in RSS_FEEDS.items():
        skipped = 0
        print(f"  [{cat}]")
        items = []
        for name, url, tier in feeds:
            if tier == "C" and not collect_tier_c:
                skipped += 1; continue
            if tier == "B" and not collect_tier_b:
                skipped += 1; continue
            if "github.com/trending" in url:
                items.extend(scrape_github_trending())
            elif "wikipedia.org" in url:
                continue
            else:
                items.extend(fetch_rss(name, url))
            time.sleep(0.3)
        all_items[cat] = items
        if skipped:
            print(f"    ({skipped} flux Tier {'B' if not collect_tier_b else 'C'} ignorés ce run)")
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
