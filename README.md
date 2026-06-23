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
| **FreeLLMAPI** | Cloud (agrégateur) | 50+ modèles : Llama 4, Qwen3, Gemma 4, Nemotron, DeepSeek V4, Kimi K2, GPT-OSS, Mistral Large 3... |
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
- Interface responsive (mobile, tablette, desktop)
- Session persistante — pas de reconnexion à chaque actualisation
- Gestion des conversations (historique, sauvegarde, effacement)

### 💻 Mode CLI (Terminal)

- Interface terminal riche avec couleurs
- Streaming des réponses en temps réel
- Commandes : /help, /clear, /model, /provider, /profil, /save, /credits, /info
- Fallback automatique en cascade (Provider → Groq → DeepSeek)

### 🔒 Sécurité

- **Coffre AES-256-GCM** avec dérivation PBKDF2-SHA256 (400 000 itérations)
- Sessions Flask avec clé secrète fixe (pas de déconnexion au redémarrage)
- Authentification par mot de passe coffre

### ⚙️ Gestion du coffre (setup.py)

Le script `setup.py` propose un menu interactif complet au lancement :

- **1.** Ajouter / Modifier une clé API
- **2.** Supprimer une clé API
- **3.** Voir les clés enregistrées (masquées)
- **4.** Changer le mot de passe du coffre
- **5.** Remplacer le coffre (reset complet)
- **6.** Changer l'email SMTP maître
- **0.** Quitter

---

## 🚀 Démarrage Rapide

### Prérequis

- Python 3.10+
- Clés API (optionnel — le mode local fonctionne sans)

### Installation

```bash
git clone https://github.com/votre-repo/SamAgent.git
cd SamAgent
pip install -r requirements.txt
python3 setup.py
```

### Lancement WebUI

```bash
./start_webui.sh
# -> http://localhost:5000
```

### Lancement CLI

```bash
./start_cli.sh
```

---

## 🛠 Technologies

| Composant | Technologie |
|-----------|-------------|
| Backend | Python • Flask 3 • Gunicorn |
| Frontend | HTML5 • CSS3 • Vanilla JS |
| Markdown | marked.js • highlight.js |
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
