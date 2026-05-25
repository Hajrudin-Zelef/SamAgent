#!/usr/bin/env python3
"""Configuration : providers, modèles, prompts système, sessions."""
import os, threading

BASE_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS_FILE = os.path.join(BASE_DIR, ".vault", ".enc")
HISTORY_DIR  = os.path.join(BASE_DIR, "historique")
os.makedirs(HISTORY_DIR, exist_ok=True)
SAM_DIR = os.path.join(BASE_DIR, ".sam")
os.makedirs(SAM_DIR, exist_ok=True)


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
            "deepseek-chat":     "DeepSeek V3 — $0.27/$1.10",
            "deepseek-reasoner": "DeepSeek R1 — raisonnement",
            "deepseek-v4-flash": "DeepSeek V4 Flash — $0.20/$0.88",
            "deepseek-v4-pro":   "DeepSeek V4 Pro — $0.52/$1.95",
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

SESSIONS = {}
SESSIONS_LOCK = threading.Lock()

def get_sess(sid):
    with SESSIONS_LOCK:
        return SESSIONS.get(sid)

def set_sess(sid, data):
    with SESSIONS_LOCK:
        SESSIONS[sid] = data
