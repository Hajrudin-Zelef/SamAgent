<div align="center">
  <img src="static/img/logo.png" alt="SamAgent Logo" width="120">
  
  # 🤖 SamAgent
  
  ### Agent IA multi-providers • CLI & WebUI
  
  [![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://python.org)
  [![Flask](https://img.shields.io/badge/Flask-3.0%2B-black?logo=flask)](https://flask.palletsprojects.com)
  [![License](https://img.shields.io/badge/License-Proprietary-red)]()
  [![Status](https://img.shields.io/badge/Status-Production%20Ready-brightgreen)]()
  
  <p><em>by <strong>Marexsoft Corporation</strong></em></p>
</div>

---

## 📖 Présentation

**SamAgent** est un agent IA conversationnel professionnel conçu par **Marexsoft Corporation**. Il permet d'interagir avec les meilleurs modèles de langage (LLM) du marché via une interface web élégante ou en ligne de commande.

> 🔐 **Coffre chiffré AES-256-GCM** — Toutes vos clés API sont stockées localement dans un coffre chiffré inviolable. Aucune donnée ne transite par des serveurs tiers.

---

## ✨ Fonctionnalités

### 🧠 Multi-Providers

| Provider | Type | Modèles notables |
|----------|------|------------------|
| **NVIDIA NIM** | Cloud | Llama 3.1/3.3, Nemotron 70B/120B, DeepSeek V4 |
| **Groq** | Cloud (gratuit) | Llama 3.1/3.3, Mixtral, Gemma2, DeepSeek R1 |
| **OpenRouter** | Cloud | GPT-4o Mini, Gemini Flash, Qwen3 235B, Llama 405B |
| **DeepSeek** | Cloud | DeepSeek V3, R1, V4 Flash/Pro |
| **Local** | Local | Ollama, LM Studio, vLLM |

### 🎯 Profils IA spécialisés

- **Sysadmin / Réseau** — Expert Linux, Cisco, Huawei, Fortinet
- **Développeur** — Fullstack Python, JS, Bash, SQL
- **Assistant général** — Polyvalent, clair et précis
- **NevOS Architect** — Architecte plateformes souveraines (K8s, Kafka, Zero Trust)
- **Cybersécurité** — Analyste SOC, SIEM, pentest, PKI

### 🎨 Interface Web Moderne

- Design split-screen avec image de fond
- Mode sombre/clair avec palettes de couleurs personnalisables
- Rendu Markdown avec coloration syntaxique (highlight.js)
- PWA — Installation sur mobile/desktop
- Gestions des conversations (historique, sauvegarde, effacement)

### 💻 Mode CLI (Terminal)

- Interface terminal riche avec couleurs
- Streaming des réponses en temps réel
- Commandes : /help, /clear, /model, /provider, /profil, /save, /credits, /info
- Fallback automatique en cascade (Provider -> Groq -> DeepSeek)

### 🔒 Sécurité

- **Coffre AES-256-GCM** avec dérivation PBKDF2-SHA256 (400 000 itérations)
- Sessions Redis chiffrées
- Authentification email avec vérification par lien magique
- Secrets Flask en hexadécimal (environnement)

---

## 🚀 Démarrage Rapide

### Prérequis

- Python 3.10+
- Redis (pour les sessions)
- Clés API (optionnel — le mode local fonctionne sans)

### Installation

    git clone https://github.com/votre-repo/SamAgent.git
    cd SamAgent
    pip install -r requirements.txt

### Lancement WebUI

    ./start_webui.sh
    # -> http://localhost:5000

### Lancement CLI

    ./start_cli.sh

---

## 🛠 Technologies

| Composant | Technologie |
|-----------|-------------|
| Backend | Python • Flask 3 • Gunicorn |
| Frontend | HTML5 • CSS3 • Vanilla JS |
| Markdown | marked.js • highlight.js |
| Sessions | Redis • Flask-Session |
| Crypto | AES-256-GCM • PBKDF2-SHA256 |
| Fonts | Geist (400/600/700) |

---

## 📄 Licence

**Propriétaire** — Tous droits réservés © Marexsoft Corporation.

Ce logiciel est la propriété exclusive de Marexsoft Corporation.  
Aucune utilisation, reproduction ou distribution n'est autorisée sans accord préalable.

---

<div align="center">
  <sub>Built with ❤️ by <strong>Marexsoft Corporation</strong></sub>
</div>
