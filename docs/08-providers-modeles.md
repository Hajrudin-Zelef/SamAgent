# 8. Providers et modèles

## Configuration

Tous les providers sont définis dans `core/config.py` → dictionnaire `PROVIDERS`.
Les listes de routage (tiers, vision, reasoning, flash, moyen) sont dans `routes/session.py`.

## FreeLLMAPI (Mode Auto)

**URL :** `https://uncurled-turtle-crazed.ngrok-free.dev/v1/chat/completions`
**Header obligatoire :** `ngrok-skip-browser-warning: true`

### Routage automatique

3 tiers + vision + reasoning :

| Tiers | Déclencheur | Nb modèles | Exemples |
|-------|-------------|------------|----------|
| **light** | longueur < 80 | 21 | Qwen3 Coder:free, Llama 3.3 70B:free, Gemma 4 |
| **medium** | > 150 ou code/analyse | 13 | GPT-OSS 120B, Llama 4 Scout, Compound |
| **large** | > 500 ou > 200+code | 9 | Qwen3 Coder 480B, DeepSeek V4 Pro, Mistral Large 3 |
| **vision** | Image/document uploadé | 9 | Llama 4 Maverick, DeepSeek V4 Flash, Kimi K2.6 |
| **reasoning** | Toggle Raisonnement ON | 13 | Nemotron Super 120B, Trinity Large, Liquid Thinking |

### Round-robin

Chaque requête commence après le dernier modèle utilisé du même tiers. Persistance Redis : `freellm_routing.{tier}_last`. Timeout connexion 5s, si aucun modèle ne répond → erreur.

## Google Gemini + Groq (Mode Flash)

Piscine de 6 modèles couplés (Groq + Google Gemini) en **tirage aléatoire pur** :

| Provider | Modèle | Qualité |
|----------|--------|---------|
| **Groq** | `llama-3.1-8b-instant` | Ultra rapide |
| **Groq** | `gemma2-9b-it` | Léger & précis |
| **Groq** | `llama-3.3-70b-versatile` | Meilleur Q/P |
| **Google** | `gemini-2.5-flash` | Multimodal rapide |
| **Google** | `gemma-4-12b-it` | Léger & précis |
| **Google** | `gemini-3.5-flash` | Multimodal performant |

**Fonctionnement :**
- `random.shuffle()` sur les 6 modèles à chaque requête → aucun état, pas de round-robin
- Seuls les modèles dont la clé API est disponible participent au tirage
- Si un modèle timeout, passage au suivant dans l'ordre aléatoire
- Auth : `Authorization: Bearer` pour Groq, idem pour Google (compat OpenAI)
- URL Google : `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`

**Configuration setup.py :** `PROVIDERS["6"] = ("Google Gemini", "AIza...")`

## OpenRouter (Mode Moyen)

**URL :** `https://openrouter.ai/api/v1/chat/completions`
**Headers :** `HTTP-Referer: https://mediatec.ci`, `X-Title: MEDIATEC Agent IA`

5 modèles économes en round-robin : `qwen/qwen3-30b-a3b`, `gemma-3-27b-it`, `phi-4`, `mistral-small-3.1`, `qwq-32b`.
Persistance Redis : `openrouter_routing.moyen_last`.

## DeepSeek (Mode Raisonner)

**URL :** `https://api.deepseek.com/v1/chat/completions`

Modèle fixe : `deepseek-v4-pro`. max_tokens = 8192 si toggle Raisonnement activé.

## Local (Mode Coder)

**Moteur par défaut :** llama.cpp (port 8084)
**URL :** `http://localhost:8084/v1/chat/completions`

Paramètres : `max_tokens: 2048`, timeout 120s. Température 0.0 si Raisonnement activé.

## Ajouter un modèle

1. Ajouter l'ID dans la liste de routage dans `routes/session.py`
2. Ajouter dans `core/config.py` → `PROVIDERS[provider]["models"]`
3. `systemctl restart samagent`

## Ajouter un nouveau provider

1. `core/config.py` → dictionnaire `PROVIDERS` (name, url, local, models)
2. `routes/session.py` → bloc de routage (si mode auto) + headers
3. `static/js/providers.js` → entrée dans `_MODES` + `_ALL_PROVIDERS`

---

> Chapitre précédent : [API interne](./07-api.md)
> Chapitre suivant : [Base de données](./09-base-de-donnees.md)
