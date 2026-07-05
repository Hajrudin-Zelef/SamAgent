// ── Données ──
const _DETAILS = {
  'Word Documents': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Générez des documents professionnels (rapports, lettres ou propositions commerciales) à partir de zéro, ou lisez et modifiez vos fichiers Word existants. Marexsoft met en forme vos textes avec des titres, des listes à puces et des tableaux, applique un style cohérent et exporte des fichiers .docx impeccables, le tout sans aucune suite bureautique. Importez un brouillon pour le restructurer et le peaufiner, ou décrivez simplement vos besoins pour obtenir un document prêt à l'envoi en quelques secondes. Une solution idéale pour vos contrats, CV, procédures standardisées (SOP) et tous vos processus de rédaction structurée.",
    ex: [
      "Créer un CV professionnel d'une page pour un data scientist",
      'Créer une facture commerciale professionnelle',
      "Rédiger une proposition de projet pour la refonte du site web d'une entreprise automobile"
    ]
  },
  'PDFs': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Extrayez le texte et les données de fichiers PDF, fusionnez plusieurs documents en un seul, fractionnez des fichiers volumineux en sections ou créez de nouveaux PDF à partir de zéro. Marexsoft est capable de lire des documents numérisés, d'en extraire les chiffres clés et les tableaux, et de reformater le contenu pour en faciliter la lecture. Parfait pour le traitement des factures, contrats, articles de recherche et tous vos flux de travail PDF.",
    ex: [
      "Générer un rapport PDF au format LaTeX sur l'interprétabilité de l'IA",
      'Élaborer un itinéraire de 3 jours à Hawaï',
      'Réaliser une affiche pour un événement musical'
    ]
  },
  'Presentations': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Concevez des présentations professionnelles complètes — slides, mise en page, images, graphiques — le tout sans ouvrir PowerPoint. Marexsoft structure votre contenu en slides percutantes avec un design cohérent et professionnel. Idéal pour les pitch decks, présentations clients, supports de formation et rapports visuels.",
    ex: [
      'Créer un pitch deck de 10 slides pour une startup SaaS',
      'Générer une présentation de rapport trimestriel avec graphiques',
      'Concevoir un support de formation interactif pour nouveaux employés'
    ]
  },
  'Skill Creator': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Créez des compétences personnalisées permettant d'ajouter de nouvelles capacités à Marexsoft. Définissez le rôle de votre compétence, établissez des consignes comportementales et précisez les outils ou sources de données qu'elle doit utiliser. Marexsoft génère automatiquement le fichier d'instructions SKILL.md nécessaire afin que votre compétence soit immédiatement prête à l'emploi. Parfait pour créer des assistants spécialisés, automatiser des workflows répétitifs ou transformer votre expertise métier en ressource réutilisable.",
    ex: [
      'Créer une compétence qui aide à écrire et réviser des requêtes SQL',
      'Créer une compétence pour générer des rapports hebdomadaires d\'avancement projet',
      'Créer une compétence de révision de code pour des projets Python'
    ]
  },
  'Spreadsheets': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Manipulez des feuilles de calcul complètes — formules, tableaux croisés dynamiques, graphiques, mise en forme conditionnelle. Importez vos CSV ou créez des classeurs Excel structurés sans Excel. Marexsoft gère l'analyse de données, les rapports financiers, les inventaires et tous vos exports de données.",
    ex: [
      'Créer un tableau de bord financier avec formules et graphiques',
      'Générer un rapport de ventes mensuel avec mise en forme conditionnelle',
      'Convertir un CSV de 10 000 lignes en classeur Excel formaté'
    ]
  },
  'Code Files': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Générez des fichiers de code complets dans n'importe quel langage de programmation. Marexsoft suit les bonnes pratiques, gère les dépendances et structure le code de façon modulaire et maintenable. Prend en charge toutes les extensions : .py, .js, .ts, .html, .css, .java, .go, .rs, .php, .rb et bien d'autres.",
    ex: [
      'Créer un module Python de traitement de données avec pandas',
      'Générer un composant React TypeScript avec hooks et tests',
      'Écrire un script bash de déploiement multi-environnements'
    ]
  },
  'CLI / Switch / Router': {
    section: 'Compétences',
    addedBy: 'Marexsoft',
    type: 'Intégrées',
    desc: "Configurez des équipements réseau via des fichiers de configuration CLI. Marexsoft génère des configurations complètes pour Cisco, Juniper, Arista et autres constructeurs : VLANs, routage, ACLs, QoS — selon les standards de chaque marque. Automatisation réseau et templates de déploiement prêts à l'emploi.",
    ex: [
      'Générer une configuration Cisco IOS pour un réseau multi-VLAN',
      'Créer un script de provisioning Juniper JunOS',
      'Configurer un switch Arista avec ACLs et QoS'
    ]
  }
};

function esc(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

// ── État ──
let _activeTab = 'competences';
let _modalOpen = false;
const _searchInput = document.querySelector('.search');

// ── Créer l'overlay ──
function ensureOverlay() {
  if (document.getElementById('detail-overlay')) return;
  const overlay = document.createElement('div');
  overlay.id = 'detail-overlay';
  overlay.innerHTML = '<div id="detail-modal"></div>';
  overlay.addEventListener('click', function(e) {
    if (e.target === overlay) closeModal();
  });
  document.body.appendChild(overlay);
  // ESC → close
  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') closeModal();
  });
}
ensureOverlay();

// ── Onglets ──
document.querySelectorAll('.tab').forEach(t => {
  t.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x === t));
    _activeTab = t.textContent.trim().toLowerCase().includes('compétence') ? 'competences' : 'connecteurs';
    filterCards();
  });
});

// ── Recherche ──
if (_searchInput) {
  _searchInput.addEventListener('input', () => filterCards());
}

// ── Filtrage ──
function filterCards() {
  const q = (_searchInput?.value || '').toLowerCase().trim();
  const gridComp = document.getElementById('grid-competences');
  const gridConn = document.getElementById('grid-connecteurs');
  const gridAgent = document.getElementById('grid-agent');

  if (gridComp) gridComp.style.display = _activeTab === 'competences' ? '' : 'none';
  if (gridConn) gridConn.style.display = _activeTab === 'connecteurs' ? '' : 'none';
  if (gridAgent) gridAgent.style.display = _activeTab === 'competences' ? '' : 'none';

  const activeGrid = _activeTab === 'competences' ? gridComp : gridConn;
  if (!activeGrid) return;

  activeGrid.querySelectorAll('.card').forEach(c => {
    if (!q) { c.style.display = ''; return; }
    const name = c.querySelector('h3')?.textContent.trim() || '';
    const info = _DETAILS[name] || {};
    const match = name.toLowerCase().includes(q) || (info.desc || '').toLowerCase().includes(q);
    c.style.display = match ? '' : 'none';
  });
}

// ── Modal ──
function openModal(name) {
  if (_modalOpen) return;
  const d = _DETAILS[name];
  if (!d) return;
  const overlay = document.getElementById('detail-overlay');
  const modal = document.getElementById('detail-modal');
  if (!overlay || !modal) return;
  _modalOpen = true;

  modal.innerHTML =
    '<div class="dm-header">' +
      '<h2>' + esc(name) + '</h2>' +
      '<button class="dm-close" title="Fermer">&times;</button>' +
    '</div>' +
    '<div class="dm-meta">' +
      '<span class="dm-tag"><strong>Ajoutée par</strong> ' + esc(d.addedBy) + '</span>' +
      '<span class="dm-tag"><strong>Type</strong> ' + esc(d.type) + '</span>' +
    '</div>' +
    '<div class="dm-desc">' + esc(d.desc) + '</div>' +
    '<div class="dm-try-section">' +
      '<div class="dm-try-title">Essayez-le</div>' +
      '<div class="dm-try-list">' +
        d.ex.map(e =>
          '<div class="dm-try-item" data-prompt="' + esc(e) + '">' +
            '<span class="dm-try-icon">↗</span>' +
            '<span>' + esc(e) + '</span>' +
          '</div>'
        ).join('') +
      '</div>' +
    '</div>';

  // Close button
  modal.querySelector('.dm-close').addEventListener('click', closeModal);

  // Click on example → lancer la requête dans le chat
  const isCode = name === 'Code Files' || name === 'CLI / Switch / Router';
  const targetUrl = isCode ? '/agent-code' : '/';

  modal.querySelectorAll('.dm-try-item').forEach(item => {
    item.addEventListener('click', function(e) {
      e.stopPropagation();
      const prompt = this.getAttribute('data-prompt');
      const key = isCode ? 'samagent_pending_agentcode' : 'samagent_pending_prompt';
      sessionStorage.setItem(key, prompt);
      window.location.href = targetUrl;
    });
  });

  overlay.classList.add('show');
  document.body.style.overflow = 'hidden';
}

function closeModal() {
  _modalOpen = false;
  const overlay = document.getElementById('detail-overlay');
  if (overlay) overlay.classList.remove('show');
  document.body.style.overflow = '';
}

// ── Bouton Nouvelle compétence ──
document.getElementById('new-competence-btn')?.addEventListener('click', () => {
  sessionStorage.setItem('samagent_pending_prompt',
    "Crée une nouvelle compétence personnalisée. Demande-moi le nom, la description et les consignes.");
  window.location.href = '/';
});

// ── Clic cartes ──
function initCards() {
  document.querySelectorAll('.card').forEach(c => {
    c.addEventListener('click', () => {
      const name = c.querySelector('h3')?.textContent.trim();
      if (_DETAILS[name]) openModal(name);
    });
  });
}
initCards();
