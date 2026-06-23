#!/usr/bin/env python3
import sys
from .ui import c, print_banner, choose_system, print_help, print_info, save_history
from .auth import authenticate
from .session import setup_session
from .api import stream_response, check_credits
from .local import stream_local_ollama, choose_local_engine
from .search import web_search

def run():
    print_banner()
    password, secrets = authenticate()
    sess = setup_session(secrets, password)
    profile_name, system_prompt = choose_system()
    print(c("gray",   "  -" * 25))
    print(c("yellow", "  Agent pret. Tape /help pour les commandes."))
    print(c("gray",   "  -" * 25))
    print()
    conversation = [{"role": "system", "content": system_prompt}]
    while True:
        try:
            user_input = input(c("green", "  Vous > ")).strip()
        except (KeyboardInterrupt, EOFError):
            print(c("gray", "\n\n  Au revoir.\n"))
            break
        if not user_input:
            continue
        if user_input == "/exit":
            print(c("gray", "\n  Au revoir.\n"))
            break
        elif user_input == "/help":
            print_help()
        elif user_input == "/clear":
            conversation = [{"role": "system", "content": system_prompt}]
            print(c("green", "\n  Historique efface.\n"))
        elif user_input == "/model":
            if sess["is_local"]:
                _, sess["url"], sess["model_id"], sess["local_api_style"] = choose_local_engine()
                sess["model_label"] = sess["model_id"]
            else:
                from .ui import choose_model
                sess["model_id"], sess["model_label"] = choose_model(sess["provider"])
        elif user_input == "/provider":
            sess = setup_session(secrets, password)
            profile_name, system_prompt = choose_system()
            conversation = [{"role": "system", "content": system_prompt}]
            print(c("yellow", "  (Historique reinitialise)\n"))
        elif user_input == "/profil":
            profile_name, system_prompt = choose_system()
            conversation = [{"role": "system", "content": system_prompt}]
            print(c("yellow", "  (Historique reinitialise)\n"))
        elif user_input == "/save":
            save_history(conversation, sess["provider_name"], sess["model_label"], profile_name)
        elif user_input in ("/credits", "/credit"):
            check_credits(sess["provider_name"], sess["api_key"] or "")
        elif user_input == "/info":
            print_info(sess["provider_name"], sess["model_label"], profile_name, conversation)
        else:
            conversation.append({"role": "user", "content": user_input})
            print()
            print(c("blue", f"  [{sess['provider_name']}] > "), end="", flush=True)
            if sess["is_local"] and sess["local_api_style"] == "ollama":
                response = stream_local_ollama(sess["url"], conversation, sess["model_id"])
            else:
                response = stream_response(
                    sess["url"], sess["headers"], conversation,
                    sess["model_id"], sess["provider_name"],
                    secrets_ref=secrets
                )
            NO_KNOW = ("je ne sais pas", "je n'ai pas", "pas d'information",
                       "mes connaissances", "i don't know", "i'm not sure",
                       "connaissance", "coupure", "cutoff")
            if response and any(k in response.lower() for k in NO_KNOW):
                print(c("yellow", "\n  [Recherche web en cours...]"))
                results = web_search(user_input)
                if results:
                    injected = (
                        f"L'utilisateur a demande : {user_input}\n\n"
                        f"Voici des resultats web recents :\n{results}\n\n"
                        "Reponds en te basant sur ces resultats."
                    )
                    tmp_conv = conversation[:-1] + [{"role": "user", "content": injected}]
                    print(c("blue", f"  [{sess['provider_name']}] > "), end="", flush=True)
                    if sess["is_local"] and sess["local_api_style"] == "ollama":
                        response = stream_local_ollama(sess["url"], tmp_conv, sess["model_id"])
                    else:
                        response = stream_response(
                            sess["url"], sess["headers"], tmp_conv,
                            sess["model_id"], sess["provider_name"],
                            secrets_ref=secrets
                        )
            print("\n")
            if response:
                conversation.append({"role": "assistant", "content": response})

if __name__ == "__main__":
    run()
