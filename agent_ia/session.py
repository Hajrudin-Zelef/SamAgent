from .ui import c, choose_provider, choose_model
from .auth import get_api_key
from .local import choose_local_engine
from .api import build_headers
from .crypto import save as save_secrets


def setup_session(secrets, password):
    """Configure provider, cle, modele. Retourne tout le contexte de session."""
    provider_key, provider = choose_provider()
    is_local = provider["local"]

    api_key           = None
    local_engine_name = None
    local_api_style   = None

    if is_local:
        local_engine_name, url, model_id, local_api_style = choose_local_engine()
        model_label   = model_id
        provider_name = f"Local/{local_engine_name}"
        headers       = {}
    else:
        key, should_save = get_api_key(provider, secrets)
        api_key = key
        if should_save:
            secrets.setdefault("api_keys", {})[provider["name"]] = api_key
            save_secrets(password, secrets)
            print(c("green", "  Cle sauvegardee dans le coffre.\n"))
        model_id, model_label = choose_model(provider)
        provider_name = provider["name"]
        url     = provider["url"]
        headers = build_headers(api_key, provider_name)

    return {
        "provider":         provider,
        "provider_name":    provider_name,
        "is_local":         is_local,
        "local_api_style":  local_api_style,
        "api_key":          api_key,
        "model_id":         model_id,
        "model_label":      model_label,
        "url":              url,
        "headers":          headers,
    }
