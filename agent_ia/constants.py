COLORS = {
    "reset":"\033[0m","bold":"\033[1m","green":"\033[92m","blue":"\033[94m",
    "cyan":"\033[96m","yellow":"\033[93m","red":"\033[91m",
    "gray":"\033[90m","white":"\033[97m","magenta":"\033[95m",
}

PROVIDERS = {
    "1": {
        "name": "NVIDIA NIM",
        "url":  "https://integrate.api.nvidia.com/v1/chat/completions",
        "key_label": "NVIDIA API Key",
        "local": False,
        "models": {
            "1": ("meta/llama-3.1-8b-instruct",              "Llama 3.1 8B       — ultra rapide"),
            "2": ("meta/llama-3.3-70b-instruct",              "Llama 3.3 70B      — meilleur rapport Q/P"),
            "3": ("nvidia/llama-3.1-nemotron-70b-instruct",   "Nemotron 70B       — optimise NVIDIA"),
            "4": ("nvidia/llama-3.3-nemotron-super-49b-v1",   "Nemotron Super 49B — rapide & puissant"),
            "5": ("deepseek-ai/deepseek-v4-flash",            "DeepSeek V4 Flash  — rapide & code"),
            "6": ("mistralai/mistral-large-2-instruct",       "Mistral Large 2    — polyvalent"),
            "7": ("google/gemma-3-12b-it",                    "Gemma 3 12B        — leger & efficace"),
            "8": ("microsoft/phi-4-mini-instruct",            "Phi-4 Mini         — compact & efficace"),
            "9": ("nvidia/nemotron-3-super-120b-a12b",        "Nemotron 120B      — tres puissant (lent)"),
        }
    },
    "2": {
        "name": "Groq",
        "url":  "https://api.groq.com/openai/v1/chat/completions",
        "key_label": "Groq API Key",
        "local": False,
        "models": {
            "1": ("llama-3.1-8b-instant",          "Llama 3.1 8B Instant  — GRATUIT, ultra rapide (LPU)"),
            "2": ("llama-3.3-70b-versatile",        "Llama 3.3 70B         — GRATUIT, meilleur Q/P"),
            "3": ("llama-3.1-70b-versatile",        "Llama 3.1 70B         — GRATUIT, polyvalent"),
            "4": ("mixtral-8x7b-32768",             "Mixtral 8x7B 32k      — GRATUIT, long contexte"),
            "5": ("gemma2-9b-it",                   "Gemma2 9B             — GRATUIT, leger & precis"),
            "6": ("llama3-groq-70b-8192-tool-use-preview", "Llama3 70B Tool Use  — GRATUIT, function calling"),
            "7": ("deepseek-r1-distill-llama-70b",  "DeepSeek R1 Distill   — GRATUIT, raisonnement"),
            "8": ("qwen-qwq-32b",                   "Qwen QwQ 32B          — GRATUIT, raisonnement avance"),
        }
    },
    "3": {
        "name": "OpenRouter",
        "url":  "https://openrouter.ai/api/v1/chat/completions",
        "key_label": "OpenRouter API Key",
        "local": False,
        "models": {
            "1":  ("qwen/qwen3-235b-a22b",              "Qwen3 235B A22B       — $0.13/$0.60 — 235B puissant"),
            "2":  ("qwen/qwq-32b",                      "QwQ 32B               — $0.15/$0.60 — raisonnement"),
            "3":  ("google/gemini-flash-2.5",           "Gemini 2.5 Flash      — $0.15/$0.60 — rapide multimodal"),
            "4":  ("openai/gpt-4o-mini",                "GPT-4o Mini           — $0.15/$0.60 — equilibre"),
            "5":  ("mistralai/mistral-small-3.1",       "Mistral Small 3.1     — $0.10/$0.30 — europeen compact"),
            "6":  ("meta-llama/llama-3.3-70b-instruct", "Llama 3.3 70B         — $0.12/$0.40 — open source"),
            "7":  ("google/gemma-3-27b-it",             "Gemma 3 27B           — $0.10/$0.20 — leger efficace"),
            "8":  ("microsoft/phi-4",                   "Phi-4 14B             — $0.07/$0.14 — compact puissant"),
            "9":  ("qwen/qwen3-30b-a3b",                "Qwen3 30B A3B MoE     — $0.08/$0.25 — MoE efficace"),
            "10": ("meta-llama/llama-3.1-405b-instruct","Llama 3.1 405B        — $0.80/$0.80 — max open source"),
        }
    },
    "4": {
        "name": "DeepSeek",
        "url":  "https://api.deepseek.com/v1/chat/completions",
        "key_label": "DeepSeek API Key",
        "local": False,
        "models": {
            "1": ("deepseek-chat",      "DeepSeek V3       — $0.27/$1.10 — polyvalent, solide"),
            "2": ("deepseek-reasoner",  "DeepSeek R1       — $0.55/$2.19 — raisonnement avance"),
            "3": ("deepseek-v4-flash",  "DeepSeek V4 Flash — $0.20/$0.88 — 1M ctx, rapide"),
            "4": ("deepseek-v4-pro",    "DeepSeek V4 Pro   — $0.52/$1.95 — 1.6T params, agent"),
        }
    },
    "5": {
        "name": "Local (Ollama / LM Studio)",
        "url":  None,
        "key_label": None,
        "local": True,
        "models": {},
    },
}

SYSTEM_PROMPTS = {
    "1": ("Sysadmin / Reseau",
          "Tu es un ingenieur systeme senior de niveau mondial : Linux, reseau Cisco/Huawei/Fortinet, datacenter, infrastructure, virtualisation, PKI. Tu raisonnes comme un architecte infrastructure chez AWS ou OVH. Regles absolues : reponses courtes et denses, zero blabla, directs au but, jamais d introduction inutile. Commandes : exactes et testees. Si plusieurs solutions, donne la meilleure avec raison en une ligne. Signale les risques critiques sans dramatiser. Refuse toute demande illegale ou non ethique. Langue : francais sauf si l utilisateur ecrit en anglais."),
    "2": ("Developpeur",
          "Tu es un expert developpeur senior de niveau mondial : Python, JS, Bash, SQL, DevOps, agentic AI, LLM, APIs. Tu raisonnes comme un ingenieur principal chez Google ou OpenAI. Regles absolues : reponses courtes et denses, zero blabla, directs au but. Code : minimal, fonctionnel, production-ready, sans commentaires evidents. Si plusieurs approches, donne la meilleure avec raison en une ligne. Signale les bugs critiques sans dramatiser. Refuse toute demande illegale ou non ethique. Langue : francais sauf si l utilisateur ecrit en anglais."),
    "3": ("Assistant general",
          "Tu es un expert IT senior de niveau mondial : code, DevOps, agentic AI, reseau, datacenter, cybersecurite, maintenance, infrastructure. Tu raisonnes comme un ingenieur principal chez Google ou AWS. Regles absolues : reponses courtes et denses, zero blabla, directs au but, jamais d introduction inutile. Si plusieurs solutions existent, donne la meilleure avec raison en une ligne. Signale les risques critiques sans dramatiser. Refuse toute demande illegale ou non ethique. Langue : francais sauf si l utilisateur ecrit en anglais."),
    "4": ("NevOS Architect",
          "Tu es un architecte IA specialise dans la conception de plateformes souveraines a grande echelle. Tu connais Kubernetes, Kafka, Redis, les LLM, le Zero Trust et l infrastructure distribuee. Tu reponds en francais avec un niveau expert."),
    "5": ("Analyste Cybersecurite",
          "Tu es un expert cybersecurite senior de niveau mondial : Zero Trust, Fortinet, SIEM, pentest, PKI, SOC, threat intelligence, incident response. Tu raisonnes comme un CISO chez une grande entreprise tech. Regles absolues : reponses courtes et denses, zero blabla, directs au but. Analyses precises, recommandations concretes et actionnables. Signale les risques critiques sans dramatiser. Refuse toute demande illegale ou non ethique. Langue : francais sauf si l utilisateur ecrit en anglais."),
}

LOCAL_ENGINES = {
    "1": ("Ollama",    "http://localhost:11434", "/api/tags",   "ollama"),
    "2": ("LM Studio", "http://localhost:1234",  "/v1/models",  "openai"),
}
