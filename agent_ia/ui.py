import sys
from datetime import datetime
from .constants import COLORS, PROVIDERS, SYSTEM_PROMPTS


def c(color, text):
    return f"{COLORS.get(color,'')}{text}{COLORS['reset']}"


def print_banner():
    print()
    print(c("cyan",  "╔══════════════════════════════════════════════════╗"))
    print(c("cyan",  "║") + c("bold",    "       AGENT IA MULTI-PROVIDER — MEDIATEC         ") + c("cyan", "║"))
    print(c("cyan",  "║") + c("magenta", "   NVIDIA · Groq · OpenRouter · DeepSeek · Local     ") + c("cyan", "║"))
    print(c("cyan",  "╚══════════════════════════════════════════════════╝"))
    print()


def print_help():
    print()
    print(c("yellow", "  Commandes :"))
    for cmd, desc in [
        ("/help",     "afficher cette aide"),
        ("/model",    "changer de modele"),
        ("/provider", "changer de provider"),
        ("/profil",   "changer de profil systeme"),
        ("/clear",    "effacer l'historique"),
        ("/save",     "sauvegarder la conversation"),
        ("/credit",   "voir les credits restants (OpenRouter & DeepSeek uniquement)"),
        ("/info",     "infos session"),
        ("/exit",     "quitter"),
    ]:
        print(f"  {c('cyan', cmd):<25} {desc}")
    print()


def print_info(provider_name, model_label, profile_name, history):
    n = sum(1 for m in history if m["role"] == "user")
    print()
    print(c("yellow", "  Session :"))
    print(f"  Provider : {c('magenta', provider_name)}")
    print(f"  Modele   : {c('cyan', model_label)}")
    print(f"  Profil   : {c('cyan', profile_name)}")
    print(f"  Echanges : {c('cyan', str(n))}")
    print()


def choose_provider():
    print(c("yellow", "  Choisir un provider :"))
    print()
    for k, p in PROVIDERS.items():
        tag = c("magenta", " [local]") if p["local"] else ""
        print(f"  {c('cyan', k+'.')} {p['name']}{tag}")
    print()
    while True:
        choice = input(c("white", f"  Provider [1-{len(PROVIDERS)}] (defaut: 1) : ")).strip() or "1"
        if choice in PROVIDERS:
            provider = PROVIDERS[choice]
            print(c("green", f"\n  Provider : {provider['name']}\n"))
            return choice, provider
        print(c("red", "  Choix invalide."))


def choose_model(provider):
    models = provider["models"]
    print(c("yellow", f"  Modeles disponibles ({provider['name']}) :"))
    print()
    for k, (mid, label) in models.items():
        print(f"  {c('cyan', k+'.')} {label}")
    print()
    while True:
        choice = input(c("white", f"  Modele [1-{len(models)}] (defaut: 1) : ")).strip() or "1"
        if choice in models:
            model_id, model_label = models[choice]
            print(c("green", f"\n  Modele : {model_label}\n"))
            return model_id, model_label
        print(c("red", "  Choix invalide."))


def choose_system():
    print(c("yellow", "  Choisir un profil systeme :"))
    print()
    for k, (name, _) in SYSTEM_PROMPTS.items():
        print(f"  {c('cyan', k+'.')} {name}")
    print()
    while True:
        choice = input(c("white", f"  Profil [1-{len(SYSTEM_PROMPTS)}] (defaut: 1) : ")).strip() or "1"
        if choice in SYSTEM_PROMPTS:
            name, prompt = SYSTEM_PROMPTS[choice]
            print(c("green", f"\n  Profil : {name}\n"))
            return name, prompt
        print(c("red", "  Choix invalide."))


def save_history(history, provider_name, model_label, profile_name):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"conv_{provider_name.replace(' ','_')}_{ts}.json"
    import json
    with open(filename, "w", encoding="utf-8") as f:
        json.dump({
            "date": datetime.now().isoformat(),
            "provider": provider_name,
            "modele": model_label,
            "profil": profile_name,
            "messages": history,
        }, f, ensure_ascii=False, indent=2)
    print(c("green", f"\n  Sauvegarde : {filename}"))
