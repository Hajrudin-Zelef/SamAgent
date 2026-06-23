import os, sys, getpass
from .crypto import load as load_secrets, SECRETS_FILE
from .ui import c


def authenticate() -> tuple:
    attempts = 0
    while attempts < 3:
        pwd = getpass.getpass(c("yellow", "  Mot de passe : "))
        if not os.path.exists(SECRETS_FILE):
            print(c("red", "\n  Coffre introuvable. Lance setup_secrets.py d'abord.\n"))
            sys.exit(1)
        secrets = load_secrets(pwd)
        if secrets is None:
            attempts += 1
            remaining = 3 - attempts
            if remaining > 0:
                print(c("red", f"  Mot de passe incorrect. {remaining} tentative(s) restante(s).\n"))
            else:
                print(c("red", "\n  Acces refuse. Fermeture.\n"))
        else:
            print(c("green", "\n  Acces autorise.\n"))
            return pwd, secrets
    sys.exit(1)


def get_api_key(provider, secrets: dict):
    pname = provider["name"]
    key_store = secrets.get("api_keys", {})
    if pname in key_store and key_store[pname]:
        use_stored = input(c("cyan", f"  Cle {pname} deja enregistree. Utiliser ? [O/n] : ")).strip().lower()
        if use_stored != "n":
            print(c("green", "  Cle chargee depuis le coffre.\n"))
            return key_store[pname], False
    print(c("yellow", f"  Entrer {provider['key_label']} :"))
    key = getpass.getpass(c("white", "  Cle API : ")).strip()
    if not key:
        print(c("red", "  Cle vide — abandon."))
        sys.exit(1)
    save_q = input(c("cyan", "  Sauvegarder dans le coffre ? [O/n] : ")).strip().lower()
    return key, (save_q != "n")
