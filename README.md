<div align="center">
  <img src="static/img/logo.svg" alt="SamAgent Logo" width="120">

  # 🤖 SamAgent
  ### Agent IA multi-providers • WebUI

  [![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://python.org)
  [![Flask](https://img.shields.io/badge/Flask-3.0%2B-black?logo=flask)](https://flask.palletsprojects.com)
  [![License](https://img.shields.io/badge/License-Proprietary-red)]()
  [![Status](https://img.shields.io/badge/Status-Production%20Ready-brightgreen)]()

  <p><em>by <strong>Marexsoft Corporation</strong></em></p>
</div>

---

## 📖 Présentation

**SamAgent** est un agent IA conversationnel professionnel conçu par **Marexsoft Corporation**, propulsé par **Kouassi Marius**. Il intègre 5 modes de routage intelligents utilisant Groq, OpenRouter, DeepSeek, FreeLLMAPI et les modèles locaux.

> 🔐 **Coffre chiffré AES-256-GCM** — Toutes vos clés API sont stockées localement dans un coffre chiffré inviolable.

---

## ✨ Fonctionnalités

### 🧠 5 Modes de routage

| Mode | Provider | Description |
|------|----------|-------------|
| **Auto** | FreeLLMAPI | Routage automatique par tiers (light/medium/large) + vision + reasoning |
| **Flash** | Groq | 3 modèles ultra rapides en round-robin |
| **Moyen** | OpenRouter | 5 modèles économes en round-robin |
| **Raisonner** | DeepSeek | DeepSeek V4 Pro — raisonnement avancé |
| **Coder** | Local | llama.cpp — modèle local |

### 🎯 Profils IA spécialisés

- **Sysadmin / Réseau** — Linux, Cisco, Huawei, Fortinet
- **Développeur** — Fullstack Python, JS, Bash, SQL
- **Assistant général** — Polyvalent IT
- **NevOS Architect** — K8s, Kafka, Zero Trust, LLM
- **Cybersécurité** — SOC, SIEM, pentest, PKI

### 🎨 Interface Web Moderne

- Design sombre avec thème NVIDIA
- Mode sombre/clair + palette de couleurs personnalisable
- Streaming SSE temps réel
- Rendu Markdown avec callouts SVG premium, checkboxes, toolbar code
- Scroll-to-bottom automatique
- Upload fichiers (images → vision routing, PDF, code)
- PWA installable
- Sync conversations multi-appareils
- Raisonnement étendu (toggle)
- Mémoire persistante intelligente par conversation (injection automatique, compactage, rappel cross-session) 

### 🔒 Sécurité

- Coffre AES-256-GCM (PBKDF2-SHA256, 400k itérations)
- Sessions Redis (partagées entre 4 workers)
- Protection SSRF, XSS, CSRF, path traversal
- DOMPurify sur le rendu Markdown
- SameSite=Lax, HttpOnly

---

## 🚀 Démarrage Rapide

### Prérequis

- Python 3.10+
- Redis
- Clés API (Groq, OpenRouter, DeepSeek, FreeLLMAPI)

### Installation

```bash
git clone https://github.com/Hajrudin-Zelef/SamAgent.git
cd SamAgent
pip install -r requirements.txt
python3 setup.py
```

### Lancement (systemd)

```bash
systemctl restart samagent
# → http://192.168.10.75:5000
```

### Développement

```bash
python3 app.py
# → http://localhost:5000
```

---

## 🛠 Technologies

| Composant | Technologie |
|-----------|-------------|
| Backend | Python • Flask 3 • Gunicorn (4 workers) |
| Sessions | Redis (db=0 Flask, db=1 utilisateur) |
| Frontend | HTML5 • CSS3 • Vanilla JS |
| Markdown | marked.js • highlight.js • DOMPurify |
| Crypto | AES-256-GCM • PBKDF2-SHA256 |
| Base | SQLite (auth email) |
| Cache | Redis 512 Mo max |

---

## 📄 Licence

**Propriétaire** — Tous droits réservés © Marexsoft Corporation.

---

<div align="center">
  <sub>Built with ❤️ by <strong>Marexsoft Corporation</strong> — Kouassi Marius</sub>
</div>
