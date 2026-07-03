#!/usr/bin/env python3
"""Configuration : providers, modèles, prompts système, sessions."""
import os, json, threading, hashlib

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS_FILE = os.path.join(BASE_DIR, ".vault", ".enc")
HISTORY_DIR  = os.path.join(BASE_DIR, "historique")
os.makedirs(HISTORY_DIR, exist_ok=True)
SAM_DIR = os.path.join(BASE_DIR, ".sam")
os.makedirs(SAM_DIR, exist_ok=True)
CONVS_DIR = os.path.join(SAM_DIR, "convs")
os.makedirs(CONVS_DIR, exist_ok=True)


def email_to_conv_path(email):
    h = hashlib.sha256(email.encode()).hexdigest()
    d = os.path.join(CONVS_DIR, h)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "convs.json")


PROVIDERS = {
    "nvidia": {
        "name": "NVIDIA NIM",
        "url":  "https://integrate.api.nvidia.com/v1/chat/completions",
        "local": False,
        "models": {
            "meta/llama-3.1-8b-instruct":            "Llama 3.1 8B — ultra rapide",
            "meta/llama-3.3-70b-instruct":            "Llama 3.3 70B — meilleur Q/P",
            "nvidia/llama-3.1-nemotron-70b-instruct": "Nemotron 70B — optimisé NVIDIA",
            "nvidia/llama-3.3-nemotron-super-49b-v1": "Nemotron Super 49B",
            "deepseek-ai/deepseek-v4-flash":          "DeepSeek V4 Flash — code",
            "mistralai/mistral-large-2-instruct":     "Mistral Large 2",
            "google/gemma-3-12b-it":                  "Gemma 3 12B",
            "microsoft/phi-4-mini-instruct":          "Phi-4 Mini",
            "nvidia/nemotron-3-super-120b-a12b":      "Nemotron 120B — puissant",
        }
    },
    "groq": {
        "name": "Groq",
        "url":  "https://api.groq.com/openai/v1/chat/completions",
        "local": False,
        "models": {
            "auto":                                          "Auto — routage automatique",
            "llama-3.1-8b-instant":                    "Llama 3.1 8B Instant — GRATUIT, ultra rapide (LPU)",
            "llama-3.3-70b-versatile":                 "Llama 3.3 70B — GRATUIT, meilleur Q/P",
            "llama-3.1-70b-versatile":                 "Llama 3.1 70B — GRATUIT, polyvalent",
            "mixtral-8x7b-32768":                      "Mixtral 8x7B 32k — GRATUIT, long contexte",
            "gemma2-9b-it":                            "Gemma2 9B — GRATUIT, leger & precis",
            "llama3-groq-70b-8192-tool-use-preview":   "Llama3 70B Tool Use — GRATUIT, function calling",
            "deepseek-r1-distill-llama-70b":           "DeepSeek R1 Distill — GRATUIT, raisonnement",
            "qwen-qwq-32b":                            "Qwen QwQ 32B — GRATUIT, raisonnement avance",
        }
    },
    "openrouter": {
        "name": "OpenRouter",
        "url":  "https://openrouter.ai/api/v1/chat/completions",
        "local": False,
        "models": {
            "auto":                                          "Auto — routage automatique",
            "qwen/qwen3-235b-a22b":               "Qwen3 235B — $0.13/$0.60",
            "qwen/qwq-32b":                       "QwQ 32B — $0.15/$0.60 raisonnement",
            "google/gemini-flash-2.5":            "Gemini 2.5 Flash — $0.15/$0.60",
            "openai/gpt-4o-mini":                 "GPT-4o Mini — $0.15/$0.60",
            "mistralai/mistral-small-3.1":        "Mistral Small 3.1 — $0.10/$0.30",
            "meta-llama/llama-3.3-70b-instruct":  "Llama 3.3 70B — $0.12/$0.40",
            "google/gemma-3-27b-it":              "Gemma 3 27B — $0.10/$0.20",
            "microsoft/phi-4":                    "Phi-4 14B — $0.07/$0.14",
            "qwen/qwen3-30b-a3b":                 "Qwen3 30B MoE — $0.08/$0.25",
            "meta-llama/llama-3.1-405b-instruct": "Llama 3.1 405B — $0.80/$0.80",
        }
    },
    "deepseek": {
        "name": "DeepSeek",
        "url":  "https://api.deepseek.com/v1/chat/completions",
        "local": False,
        "models": {
            "auto":                                          "Auto — routage automatique",
            "deepseek-chat":     "DeepSeek V3 — $0.27/$1.10",
            "deepseek-reasoner": "DeepSeek R1 — raisonnement",
            "deepseek-v4-flash": "DeepSeek V4 Flash — $0.20/$0.88",
            "deepseek-v4-pro":   "DeepSeek V4 Pro — $0.52/$1.95",
        }
    },
    "freellm": {
        "name": "FreeLLMAPI",
        "url":  "https://uncurled-turtle-crazed.ngrok-free.dev/v1/chat/completions",
        "local": False,
        "models": {
            "auto":                                          "Auto — routage automatique",
            "qwen/qwen3-coder:free":                        "Qwen3 Coder (free)",
            "qwen/qwen3-next-80b-a3b-instruct:free":        "Qwen3-Next 80B (free)",
            "qwen/qwen3-coder-480b-a35b-instruct":          "Qwen3-Coder 480B (NV)",
            "deepseek-ai/deepseek-v4-flash":                "DeepSeek V4 Flash (NV)",
            "deepseek-ai/deepseek-v4-pro":                  "DeepSeek V4 Pro (NV)",
            "mistralai/mistral-large-3-675b-instruct-2512": "Mistral Large 3 675B (NV)",
            "moonshotai/kimi-k2.6":                         "Kimi K2.6 (NV)",
            "arcee-ai/trinity-large-thinking:free":         "Trinity Large Thinking (free)",
            "openrouter/owl-alpha":                         "Owl Alpha (OR-house)",
            "z-ai/glm-5.1":                                 "GLM-5.1 (NV)",
            "openai/gpt-oss-120b:free":                     "GPT-OSS 120B (free)",
            "openai/gpt-oss-120b":                          "GPT-OSS 120B (Groq)",
            "groq/compound":                                "Compound (Groq)",
            "baidu/cobuddy:free":                           "CoBuddy (free)",
            "z-ai/glm-4.5-air:free":                        "GLM-4.5 Air (free)",
            "meta/llama-4-maverick-17b-128e-instruct":      "Llama 4 Maverick (NV)",
            "meta-llama/llama-4-scout-17b-16e-instruct":    "Llama 4 Scout",
            "poolside/laguna-m.1:free":                     "Poolside Laguna M.1 (free)",
            "llama-3.3-70b-versatile":                      "Llama 3.3 70B (Groq)",
            "meta/llama-3.3-70b-instruct":                  "Llama 3.3 70B (NV)",
            "meta-llama/llama-3.3-70b-instruct:free":       "Llama 3.3 70B (free)",
            "meta/llama-3.1-70b-instruct":                  "Llama 3.1 70B (NV)",
            "nousresearch/hermes-3-llama-3.1-405b:free":    "Hermes 3 405B (free)",
            "openai/gpt-oss-20b:free":                      "GPT-OSS 20B (free)",
            "openai/gpt-oss-20b":                           "GPT-OSS 20B (Groq)",
            "groq/compound-mini":                           "Compound Mini (Groq)",
            "openai/gpt-oss-safeguard-20b":                 "GPT-OSS Safeguard 20B (Groq)",
            "qwen/qwen3-32b":                               "Qwen3 32B (Groq)",
            "google/gemma-4-31b-it":                        "Gemma 4 31B (NV)",
            "google/gemma-4-31b-it:free":                   "Gemma 4 31B (free)",
            "nvidia/nemotron-3-super-120b-a12b:free":       "Nemotron 3 Super 120B (free)",
            "nvidia/nemotron-3-super-120b-a12b":            "Nemotron 3 Super 120B (NV)",
            "nvidia/nemotron-3-nano-30b-a3b":               "Nemotron 3 Nano 30B (NV)",
            "nvidia/nemotron-3-nano-30b-a3b:free":          "Nemotron 3 Nano 30B (free)",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free": "Nemotron 3 Nano 30B Reasoning (free)",
            "google/gemma-4-26b-a4b-it:free":               "Gemma 4 26B-A4B (free)",
            "poolside/laguna-xs.2:free":                    "Poolside Laguna XS.2 (free)",
            "llama-3.1-8b-instant":                         "Llama 3.1 8B Instant (Groq)",
            "nvidia/nemotron-nano-9b-v2:free":              "Nemotron Nano 9B v2 (free)",
            "liquid/lfm-2.5-1.2b-instruct:free":            "Liquid LFM 2.5 1.2B (free)",
            "liquid/lfm-2.5-1.2b-thinking:free":            "Liquid LFM 2.5 1.2B Thinking (free)",
            "minimax/minimax-m2.5:free":                    "MiniMax M2.5 (free)",
            "minimaxai/minimax-m2.7":                       "MiniMax M2.7 (NV)",
        }
    },
    "local": {
        "name": "Local",
        "url":  None,
        "local": True,
        "models": {}
    },
}

SYSTEM_PROMPTS = {
    "sysadmin":  ("Sysadmin / Réseau",     "Tu es un ingenieur systeme expert en administration Linux, reseau Cisco/Huawei/Fortinet et infrastructure. Tes reponses sont claires, techniques et en francais."),
    "dev":       ("Développeur",           "Tu es un expert developpeur fullstack (Python, JS, Bash, SQL). Tu fournis du code propre, commente et fonctionnel en francais."),
    "general":   ("Assistant général",     "Tu es un assistant IA polyvalent. Tu reponds de maniere claire, precise et utile en francais."),
    "architect": ("NevOS Architect",       "Tu es un architecte IA specialise dans la conception de plateformes souveraines a grande echelle. Tu connais Kubernetes, Kafka, Redis, les LLM, le Zero Trust et l'infrastructure distribuee. Tu reponds en francais avec un niveau expert."),
    "cyber":     ("Analyste Cybersécurité","Tu es un expert en cybersecurite (Zero Trust, Fortinet, SIEM, pentest, PKI). Tu analyses les menaces et proposes des solutions concretes en francais."),
}


# ── SAM Cache RAM ─────────────────────────────────────────────
SAM_CACHE = {}          # {path_relatif: contenu_str}
SAM_CACHE_LOCK = threading.Lock()

def sam_cache_get(rel_path):
    with SAM_CACHE_LOCK:
        return SAM_CACHE.get(rel_path)

def sam_cache_set(rel_path, content):
    with SAM_CACHE_LOCK:
        SAM_CACHE[rel_path] = content

# ── SESSIONS persistantes (fichier) ──────────────────────────
SESSION_FILE = os.path.join(SAM_DIR, "sessions.json")
SESSIONS_LOCK = threading.Lock()
_sessions_cache = {}

def _sessions_save(data):
    with open(SESSION_FILE, "w") as f:
        json.dump(data, f)

def _sessions_load():
    try:
        with open(SESSION_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def get_sess(sid):
    with SESSIONS_LOCK:
        if sid in _sessions_cache:
            return _sessions_cache.get(sid)
        data = _sessions_load()
        _sessions_cache.update(data)
        return data.get(sid)

def set_sess(sid, sess_data):
    with SESSIONS_LOCK:
        _sessions_cache[sid] = sess_data
        _sessions_save(_sessions_cache)

def del_sess(sid):
    with SESSIONS_LOCK:
        _sessions_cache.pop(sid, None)
        _sessions_save(_sessions_cache)
