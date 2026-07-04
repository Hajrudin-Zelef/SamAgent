# 5. Interface Web (WebUI)

## 5.1 Présentation

SPA en HTML5/CSS3/Vanilla JS. Pas de framework frontend.

## 5.2 Écrans

### Écran de connexion (Login Split)

- Split gauche : Formulaire déverrouillage coffre (mot de passe)
- Split droit : Image de fond + branding Marexsoft

### Écran d'authentification (Auth Screen)

Trois vues : Register (email + mot de passe + force), Login (email + mot de passe), Verify (attente vérification email avec compteur Gmail).

### Interface principale

#### Barre de configuration (config bar)

| Élément | Description |
|---------|-------------|
| Mode | Auto / Flash / Moyen / Raisonner / Coder |
| Raisonnement | Toggle ON/OFF → max_tokens 8192 |
| Effort | Faible / Moyen / Haut |
| Compétences | Sysadmin / Développeur / Général / Architecte / Cyber |
| Recherche web | Standard / Approfondie |
| Crédits | Solde API cliquable |
| Fichiers | Upload (images → vision, code, PDF) |

#### Zone de chat

- Messages utilisateur (droite) / IA (gauche) avec avatars SVG
- Rendu Markdown avec highlight.js + DOMPurify
- **Callouts premium SVG** : 🛡️⚠️ → warning, ✨🏆 → success, 🗝️🔐 → lock, 💎🌟 → info
- **Checkboxes** : `[x]` et `[ ]` rendus visuellement
- **Toolbar code** : label langage + copier + télécharger
- **Scroll-to-bottom** : flèche fixe en bas à droite, apparaît au scroll haut
- Écran de bienvenue avec pills de suggestions

#### Barre de saisie

- Textarea auto-redimensionnable (max 180px)
- Bouton envoi (avion / carré stop pendant streaming)
- File d'attente : si un message est envoyé pendant le streaming, il est mis en file
- Entrée = envoyer, Shift+Entrée = nouvelle ligne

## 5.3 Modes

Défini dans `static/js/providers.js` :

```js
_MODES = [
  { key: "auto",      alias: "Auto",      provider: "freellm" },
  { key: "flash",     alias: "Flash",     provider: "groq" },
  { key: "moyen",     alias: "Moyen",     provider: "openrouter" },
  { key: "raisonner", alias: "Raisonner", provider: "deepseek" },
  { key: "coder",     alias: "Coder",     provider: "local" },
]
```

Le clic sur Mode en barre de config cycle entre les 5. Le sous-menu "Mode" dans le dropdown permet la sélection directe.

## 5.4 PWA

- Manifest : standalone, theme_color #76b900
- Service Worker : network-first, cache v12, exclut `/api/`
- Bumper la version (`sw.js`) pour forcer le rechargement client

## 5.5 Thèmes

Modes sombre (défaut) / clair.
8 palettes : Violet, Rouge, Bleu, Vert, Vert pur, Orange, Rose, Gris.

Les thèmes sont définis dans `static/js/theme.js` (tableau `THEMES`).
Sauvegarde : `localStorage.setItem("mt_theme", themeId)`.
La fonction `applyTheme(t)` définit les variables CSS `--accent`, `--accent2`, `--accent3`, `--teal`, `--teal2`, `--accent-rgb`, `--teal-rgb` sur `:root`.

### DevSpace — thème synchronisé

DevSpace lit automatiquement le thème choisi dans SamAgent :
- Un script inline dans `dev.html` lit `localStorage.getItem("mt_theme")` au chargement
- Mappe l'ID du thème vers la couleur d'accent
- Définit `--color-brand`, `--color-brand-rgb`, `--color-brand-light` sur `:root`
- Les boutons de navigation utilisent les classes CSS `.dv-nav-btn` / `.dv-nav-active` avec `rgba(var(--color-brand-rgb), ...)` → suivent le thème sans code inline

## 5.6 DevSpace — IDE intégré

DevSpace est un IDE complet accessible via `/dev` :
- **Monaco Editor** (VS Code) avec coloration syntaxique
- **Terminal local** via xterm.js + endpoint `/api/dev/terminal/*`
- **Terminal SSH** via paramiko + xterm.js avec polling 200ms
- **Explorateur de fichiers** avec arborescence, clic-droit (créer/renommer/supprimer)
- **Chat IA** utilisant les mêmes providers et modes que SamAgent (`/api/stream`)
- **Diff viewer**, **TODO scanner**, **Regex tester**, **Stats**, **Preview MD**, **Git**, **Run**

### Modes dans DevSpace

Mêmes 5 modes que SamAgent définis dans `static/js/dev.js` :
```js
_MODES = [
  { key: "auto",      alias: "Auto",      provider: "freellm" },
  { key: "flash",     alias: "Flash",     provider: "groq" },
  { key: "moyen",     alias: "Moyen",     provider: "openrouter" },
  { key: "raisonner", alias: "Raisonner", provider: "deepseek" },
  { key: "coder",     alias: "Coder",     provider: "local" },
]
```

### Optimisations performance (v2.0)

- CSS minifié (commentaires et espaces supprimés)
- JS minifié (commentaires supprimés, espaces compressés)
- HTML compressé (commentaires HTML supprimés, espaces redondants éliminés)
- Styles inline remplacés par classes CSS pour les boutons de navigation
- Polling réduit : terminal 200ms, quota 30s, arborescence 60s

## 5.6 Upload fichiers

| Type | Détection | Traitement |
|------|-----------|------------|
| Images (14 formats) | Extension | Base64 → `[IMAGE_BASE64:...]` → vision routing |
| Texte/Code | Extension | Lecture UTF-8 → contexte |
| PDF | `.pdf` | Extraction PyPDF2 → texte |
| Autres | - | Nom fichier seulement |

Limite : 10 Mo par fichier.

## 5.7 Synchronisation conversations

- Local : `localStorage["mt_convs"]`
- Serveur : `.sam/convs/<sha256(email)>/convs.json`
- Merge au login : locales priorité, serveur apporte les conversations des autres appareils
- Silencieux si réseau indisponible

## 5.8 Mémoire par conversation

Chaque conversation a sa **propre mémoire compacte**. Aucune pollution entre sessions.

| Fonction | Déclencheur | Action |
|----------|-------------|--------|
| Auto-compactage | > 35 messages | LLM résume → `conv.memory` + troncature à 15 messages |
| Toggle mémoire | Settings → Mémoire | Active/désactive l'injection du résumé |
| `/recall <question>` | Commande slash | Cherche dans TOUTES les conversations |

Le résumé est injecté dans le system prompt sous forme `[Résumé de cette conversation]\n...`. Paramètre `conv_memory` envoyé dans chaque requête SSE.

## 5.9 JavaScript

| Fichier | Lignes | Rôle |
|---------|--------|------|
| chat.js | 360+ | Streaming SSE, envoi, file d'attente, scroll, auto-compact, recall |
| providers.js | 750+ | Modes, config, upload, settings, init, mémoire |
| auth.js | 310 | Login coffre, auth email, commandes SAM, /recall |
| convs.js | 190+ | Sync localStorage ↔ serveur, champ memory |

---

> Chapitre précédent : [Coffre chiffré et sécurité](./04-coffre-securite.md)
> Chapitre suivant : [Interface Terminal (CLI)](./06-cli.md)
