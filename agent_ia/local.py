import sys, json, requests
from .constants import LOCAL_ENGINES
from .ui import c


def choose_local_engine():
    """Choisit Ollama ou LM Studio, detecte les modeles, retourne (url, model_id, model_label)."""
    print(c("yellow", "  Moteur local :"))
    print()
    for k, (name, default_url, _, _) in LOCAL_ENGINES.items():
        print(f"  {c('cyan', k+'.')} {name}  {c('gray', '(defaut: '+default_url+')')}")
    print()
    while True:
        choice = input(c("white", "  Moteur [1-2] (defaut: 1) : ")).strip() or "1"
        if choice in LOCAL_ENGINES:
            break
        print(c("red", "  Choix invalide."))

    name, default_url, list_path, api_style = LOCAL_ENGINES[choice]

    custom = input(c("white", f"  URL base [{default_url}] : ")).strip()
    base_url = custom if custom else default_url

    print(c("gray", f"\n  Detection des modeles sur {base_url} ..."))
    models = []
    try:
        r = requests.get(base_url + list_path, timeout=5)
        r.raise_for_status()
        data = r.json()
        if api_style == "ollama":
            models = [m["name"] for m in data.get("models", [])]
        else:
            models = [m["id"] for m in data.get("data", [])]
    except Exception as e:
        print(c("yellow", f"  Impossible de lister les modeles : {e}"))

    if models:
        print(c("green", f"  {len(models)} modele(s) detecte(s) :\n"))
        for i, m in enumerate(models, 1):
            print(f"  {c('cyan', str(i)+'.')} {m}")
        print(f"  {c('cyan', str(len(models)+1)+'.')} Saisir manuellement")
        print()
        while True:
            sel = input(c("white", f"  Modele [1-{len(models)+1}] (defaut: 1) : ")).strip() or "1"
            if sel.isdigit():
                idx = int(sel)
                if 1 <= idx <= len(models):
                    model_id = models[idx - 1]
                    break
                elif idx == len(models) + 1:
                    model_id = input(c("white", "  Nom du modele : ")).strip()
                    break
            print(c("red", "  Choix invalide."))
    else:
        print(c("yellow", "  Aucun modele detecte."))
        model_id = input(c("white", "  Nom du modele (ex: llama3, mistral) : ")).strip()
        if not model_id:
            print(c("red", "  Nom vide — abandon."))
            sys.exit(1)

    if api_style == "ollama":
        url = base_url + "/api/chat"
    else:
        url = base_url + "/v1/chat/completions"

    print(c("green", f"\n  Moteur : {name} | Modele : {model_id}\n"))
    return name, url, model_id, api_style


def stream_local_ollama(url, messages, model_id):
    """Stream natif Ollama (/api/chat format)."""
    payload = {"model": model_id, "messages": messages, "stream": True}
    full_response = ""
    try:
        with requests.post(url, json=payload, stream=True, timeout=120) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line:
                    try:
                        chunk = json.loads(line.decode("utf-8"))
                    except Exception:
                        continue
                    content = chunk.get("message", {}).get("content", "")
                    if content:
                        sys.stdout.write(c("white", content))
                        sys.stdout.flush()
                        full_response += content
                    if chunk.get("done"):
                        break
    except requests.exceptions.ConnectionError:
        print(c("red", "\n  [Erreur : Ollama non accessible. Lance 'ollama serve' d'abord.]"))
    except Exception as e:
        print(c("red", f"\n  [Erreur : {e}]"))
    return full_response
