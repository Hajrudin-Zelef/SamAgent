// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

// ── STATE ───────────────────────────────────────────────
let _effort = "medium";
let _searchMode = "standard";
let _showAllProviders = false;
let _thinking = false;

const _ALL_PROVIDERS = [
  ["nvidia","NVIDIA NIM"],["groq","Groq"],["openrouter","OpenRouter"],
  ["deepseek","DeepSeek"],["freellm","FreeLLMAPI"],["local","Local"],
];
const _HIDDEN_PROVIDER_IDS = new Set(["nvidia","groq","openrouter","deepseek"]);

// Modes : display alias → provider mapping
const _MODES = [
  { key: "auto",      alias: "Auto",      provider: "freellm" },
  { key: "flash",     alias: "Flash",     provider: "groq" },
  { key: "moyen",     alias: "Moyen",     provider: "openrouter" },
  { key: "raisonner", alias: "Raisonner", provider: "deepseek" },
  { key: "coder",     alias: "Coder",     provider: "local" },
];
let _currentMode = "auto";

const _ENGINE_URLS = {ollama:"http://localhost:11434", lmstudio:"http://localhost:1234", llamacpp:"http://localhost:8084"};
const _ENGINE_NAMES = {ollama:"Ollama", lmstudio:"LM Studio", llamacpp:"llama.cpp"};
const _EFFORT_NAMES = {low:"Faible", medium:"Moyen", high:"Haut"};
const _LOCAL_ENGINE_KEY = "sam_local_engine";

function getVisibleProviders() {
  return _showAllProviders ? _ALL_PROVIDERS : _ALL_PROVIDERS.filter(([id]) => !_HIDDEN_PROVIDER_IDS.has(id));
}

function _applyMode(key) {
  _currentMode = key;
  const mode = _MODES.find(m => m.key === key);
  if (!mode) return;

  const psel = document.getElementById("provider-sel");
  if (![...psel.options].some(o => o.value === mode.provider)) {
    const o = document.createElement("option");
    o.value = mode.provider; o.textContent = mode.provider;
    psel.appendChild(o);
  }
  psel.value = mode.provider;
  psel.dispatchEvent(new Event("change"));
  onProviderChange();

  // Forcer le modèle "auto" sauf pour local
  const msel = document.getElementById("model-sel");
  if (mode.provider === "local") {
    document.getElementById("local-engine").value = "llamacpp";
    document.getElementById("local-engine").dispatchEvent(new Event("change"));
    onEngineChange();
  } else {
    msel.value = "auto";
  }

  document.getElementById("cd-mode-label").textContent = mode.alias;
  buildModeSubmenu();
  updateThinkingVisibility();
}

function updateThinkingVisibility() {
  const item = document.getElementById("cd-thinking-item");
  if (!item) return;
  // Visible dans tous les modes, mais étiquette adaptée
  if (_thinking) showThinkingBadge(); else hideThinkingBadge();
}

function getCurrentMode() {
  return _currentMode;
}

function onModeClick() {
  const idx = _MODES.findIndex(m => m.key === _currentMode);
  const next = _MODES[(idx + 1) % _MODES.length];
  _applyMode(next.key);
  closeAllSubmenus();
}

// ── PROVIDER HELPERS ────────────────────────────────
function populateModels() {
  const psel = document.getElementById("provider-sel");
  const msel = document.getElementById("model-sel");
  msel.innerHTML = "";
  const models = PROVIDERS_MODELS[psel.value]?.models || {};
  Object.entries(models).forEach(([id, label]) => {
    const o = document.createElement("option"); o.value = id; o.textContent = label; msel.appendChild(o);
  });
}

function onProviderChange() {
  const psel = document.getElementById("provider-sel");
  if (psel.value === "local") {
    fetchLocalModels();
    return;
  }
  populateModels();
  const msel = document.getElementById("model-sel");
  if (msel.options.length) msel.selectedIndex = 0;
}

function onEngineChange() {
  const e = document.getElementById("local-engine").value;
  document.getElementById("local-url").value = _ENGINE_URLS[e] || "http://localhost:11434";
  if (document.getElementById("provider-sel").value === "local") fetchLocalModels();
}

async function fetchLocalModels() {
  const engine = document.getElementById("local-engine").value;
  const url = document.getElementById("local-url").value;
  const msel = document.getElementById("model-sel");
  msel.innerHTML = "";
  try {
    const r = await fetch("/api/local/models", {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({engine, url})
    });
    const d = await r.json();
    (d.models || []).forEach(m => {
      const o = document.createElement("option"); o.value = m; o.textContent = m; msel.appendChild(o);
    });
    if (!msel.options.length) {
      const o = document.createElement("option"); o.value=""; o.textContent="Aucun modèle trouvé"; msel.appendChild(o);
    }
  } catch(e) {
    const o = document.createElement("option"); o.value=""; o.textContent="Erreur connexion "+engine; msel.appendChild(o);
  }
}

// ── SUBMENU SYSTEM ─────────────────────────────────────
function selectEffort(val) {
  _effort = val;
  document.getElementById("cd-effort-label").textContent = _EFFORT_NAMES[val];
  document.querySelectorAll("#cd-sub-effort .cs-option").forEach(o => {
    o.toggleAttribute("data-selected", o.dataset.value === val);
  });
  document.getElementById("s-effort-label").textContent = _EFFORT_NAMES[val];
  document.querySelectorAll("#s-preferences [data-effort]").forEach(b => {
    b.classList.toggle("active", b.dataset.effort === val);
  });
  closeAllSubmenus();
}
function selectProfile(val, text) {
  const sel = document.getElementById("profile-sel");
  sel.value = val;
  sel.dispatchEvent(new Event("change"));
  document.getElementById("cd-profile-label").textContent = text;
  buildProfilesSubmenu();
  closeAllSubmenus();
}
function buildProfilesSubmenu() {
  const sub = document.getElementById("cd-sub-profiles");
  sub.innerHTML = "";
  const sel = document.getElementById("profile-sel");
  Array.from(sel.options).forEach(opt => {
    const d = document.createElement("div");
    d.className = "cs-option" + (opt.selected ? " data-selected" : "");
    d.dataset.value = opt.value;
    if (opt.selected) d.dataset.selected = "";
    d.textContent = opt.text;
    d.onclick = e => { e.stopPropagation(); selectProfile(opt.value, opt.text); };
    sub.appendChild(d);
  });
}
function selectSearchMode(val) {
  _searchMode = val;
  const label = val === "standard" ? "Standard" : "Approfondie";
  // label texte fixe geré en HTML, ici juste la valeur
  document.getElementById("cd-search-label").textContent = label;
  document.querySelectorAll("#cd-sub-search .cs-option").forEach(o => {
    o.toggleAttribute("data-selected", o.dataset.value === val);
  });
  document.getElementById("web-search-toggle").checked = val !== "standard";
  closeAllSubmenus();
}

// ── SUBMENU OPEN/CLOSE ─────────────────────────────────
function toggleSubmenu(triggerEl) {
  const item = triggerEl.closest(".cd-sub-wrap");
  if (!item) return;
  const sub = item.querySelector(".cd-submenu");
  if (!sub) return;
  const isOpen = sub.classList.contains("open");
  closeAllSubmenus();
  if (!isOpen) {
    const rect = item.getBoundingClientRect();
    const isMobile = window.innerWidth <= 680;
    if (isMobile) {
      // On mobile: open submenu below the parent item, full available width
      sub.style.position = "fixed";
      sub.style.left = "10px";
      sub.style.right = "10px";
      sub.style.width = "auto";
      sub.style.minWidth = "unset";
      sub.style.maxHeight = Math.min(window.innerHeight * 0.45, 300) + "px";
      sub.style.top = "-9999px";
      sub.classList.add("open");
      const realH = sub.offsetHeight;
      let top = rect.bottom + 4;
      if (top + realH > window.innerHeight - 8) top = Math.max(8, window.innerHeight - realH - 8);
      sub.style.top = top + "px";
    } else {
      sub.style.position = "fixed";
      sub.style.left = (rect.right + 6) + "px";
      sub.style.right = "auto";
      sub.style.width = "";
      sub.style.minWidth = "";
      const spaceRight = window.innerWidth - rect.right;
      if (spaceRight < 210) {
        sub.style.left = (rect.left - 200) + "px";
      }
      const maxH = Math.min(window.innerHeight * 0.5, 350);
      sub.style.maxHeight = maxH + "px";
      sub.style.top = "-9999px";
      sub.classList.add("open");
      const realH = sub.offsetHeight;
      let top = rect.top - 4;
      if (top + realH > window.innerHeight - 8) top = Math.max(8, window.innerHeight - realH - 8);
      sub.style.top = top + "px";
    }
  }
}
function closeAllSubmenus() {
  document.querySelectorAll(".cd-submenu.open").forEach(s => s.classList.remove("open"));
}

// ── THINKING MODE ─────────────────────────────────────
function toggleThinking() {
  _thinking = !_thinking;
  const toggle = document.getElementById("thinking-toggle");
  if (toggle) toggle.checked = _thinking;
  const item = document.getElementById("cd-thinking-item");
  if (item) item.classList.toggle("active", _thinking);
  if (_thinking) {
    showThinkingBadge();
  } else {
    hideThinkingBadge();
  }
  closeAllSubmenus();
}

function showThinkingBadge() {
  let badge = document.getElementById("thinking-badge");
  if (!badge) {
    badge = document.createElement("div");
    badge.id = "thinking-badge";
    badge.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" width="14" height="14"><path d="M12 2a5 5 0 0 0-5 5c0 2 1 3 1 3h8s1-1 1-3a5 5 0 0 0-5-5z"/><line x1="12" y1="10" x2="12" y2="14"/><line x1="9" y1="15" x2="15" y2="15"/></svg> Raisonnement étendu`;
    badge.style.cssText = "display:flex;align-items:center;gap:5px;padding:4px 10px;border-radius:20px;background:rgba(var(--accent-rgb),0.12);border:1px solid rgba(var(--accent-rgb),0.25);font-size:.7rem;color:var(--accent2);margin-left:8px;white-space:nowrap;";
    document.getElementById("cd-mode-label").after(badge);
  }
  badge.style.display = "flex";
}

function hideThinkingBadge() {
  const badge = document.getElementById("thinking-badge");
  if (badge) badge.style.display = "none";
}

// ── FILE UPLOAD ────────────────────────────────────────
// All image extensions supported for vision routing
const _IMAGE_EXTS = new Set(["jpg","jpeg","png","gif","webp","bmp","svg","avif","tiff","tif","heic","heif","ico"]);

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function uploadFile(input) {
  const file = input.files[0];
  if (!file) return;
  if (file.size > 10*1024*1024) { showToast("Fichier trop volumineux (max 10 Mo)"); input.value = ""; return; }

  const ext = file.name.split(".").pop().toLowerCase();

  // Image files → base64 + vision routing
  if (_IMAGE_EXTS.has(ext)) {
    try {
      const b64 = await fileToBase64(file);
      const conv = getConv();
      if (conv) {
        conv.messages.push({ role:"user", content: `[IMAGE_BASE64:${b64}]\n\nAnalyse cette image.` });
        appendMsg("user", `📷 **${file.name}** ajouté comme image.`);
        renderConvList(); persistConvs(); showToast(`📷 ${file.name} ajouté`);
      }
    } catch(e) { showToast("Erreur image: " + e.message); }
    input.value = "";
    return;
  }

  // Non-image files → upload to server for text extraction
  const form = new FormData(); form.append("file", file);
  try {
    const r = await fetch("/api/upload", { method:"POST", body: form });
    const d = await r.json();
    if (d.error) { showToast("Erreur: " + d.error); input.value = ""; return; }
    const conv = getConv();
    if (conv) {
      conv.messages.push({ role:"user", content:`[Contenu du fichier: ${file.name}]\n\n${d.content||d.text||""}` });
      appendMsg("user", `📎 **${file.name}** ajouté comme contexte.`);
      renderConvList(); persistConvs(); showToast(`📎 ${file.name} ajouté`);
    }
  } catch(e) { showToast("Erreur upload: " + e.message); }
  input.value = "";
}

// ── CONFIG DROPDOWN ────────────────────────────────────
function buildModeSubmenu() {
  const sub = document.getElementById("cd-sub-mode");
  if (!sub) return;
  sub.innerHTML = "";
  _MODES.forEach(m => {
    const d = document.createElement("div");
    d.className = "cs-option" + (m.key === _currentMode ? " data-selected" : "");
    d.dataset.value = m.key;
    if (m.key === _currentMode) d.dataset.selected = "";
    d.textContent = m.alias;
    d.onclick = e => { e.stopPropagation(); selectModeProvider(m.key); };
    sub.appendChild(d);
  });
}
function selectModeProvider(key) {
  _applyMode(key);
  closeAllSubmenus();
}

function toggleConfigPanel() {
  const drop = document.getElementById("config-dropdown");
  const btn = document.getElementById("config-btn");
  if (drop.classList.contains("open")) {
    drop.classList.remove("open"); btn.classList.remove("active");
    closeAllSubmenus(); return;
  }
  const rect = btn.getBoundingClientRect();
  const isMobile = window.innerWidth <= 680;
  if (isMobile) {
    drop.style.position = "fixed";
    drop.style.left = "10px";
    drop.style.right = "10px";
    drop.style.width = "auto";
    drop.style.minWidth = "unset";
    // Ouvrir vers le haut si pas assez de place en bas (bouton en bas de l'écran)
    const spaceBelow = window.innerHeight - rect.bottom;
    const dropHeight = 300;
    if (spaceBelow < dropHeight) {
      drop.style.bottom = (window.innerHeight - rect.top + 8) + "px";
      drop.style.top = "auto";
    } else {
      drop.style.top = (rect.bottom + 8) + "px";
      drop.style.bottom = "auto";
    }
  } else {
    drop.style.position = "fixed";
    drop.style.width = "";
    drop.style.minWidth = "";
    if (rect.top > 360) {
      drop.style.bottom = (window.innerHeight - rect.top + 8) + "px";
      drop.style.top = "auto";
    } else {
      drop.style.top = (rect.bottom + 8) + "px";
      drop.style.bottom = "auto";
    }
    drop.style.left = Math.max(8, rect.left + rect.width - 280) + "px";
    drop.style.right = "auto";
  }
  drop.classList.add("open");
  btn.classList.add("active");
  // Build dynamic submenus
  buildProfilesSubmenu();
  buildModeSubmenu();
}

// ── GLOBAL EVENT DELEGATION ───────────────────────────
document.addEventListener("pointerdown", e => {
  const drop = document.getElementById("config-dropdown");
  if (drop.classList.contains("open")) {
    if (!drop.contains(e.target) && !document.getElementById("config-btn").contains(e.target)) {
      toggleConfigPanel();
      return;
    }
    // Handle submenu toggle on pointerdown directly (not onclick)
    const subWrap = e.target.closest(".cd-sub-wrap");
    if (subWrap && !e.target.closest(".cd-submenu")) {
      e.preventDefault();
      toggleSubmenu(subWrap);
      return;
    }
    // Close open submenus when clicking elsewhere
    const openSub = drop.querySelector(".cd-submenu.open");
    if (openSub && !e.target.closest(".cd-submenu")) {
      closeAllSubmenus();
    }
  }
  const sm = document.getElementById("settings-modal");
  if (sm.classList.contains("open") && !sm.querySelector(".modal").contains(e.target))
    closeSettings();
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    closeAllSubmenus();
    if (document.getElementById("config-dropdown").classList.contains("open")) toggleConfigPanel();
    if (document.getElementById("settings-modal").classList.contains("open")) closeSettings();
  }
});

// ── CREDITS ────────────────────────────────────────────
async function fetchCredits() {
  const p = document.getElementById("provider-sel").value;
  document.getElementById("credit-modal").classList.add("open");
  document.getElementById("credit-content").innerHTML = `<p style="color:var(--text2);font-size:.85rem">Chargement…</p>`;
  const r = await fetch("/api/credits", { method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({provider:p}) });
  const d = await r.json();
  let html = "";
  if (d.error) html = `<div class="credit-row"><span class="credit-label" style="color:var(--danger)">${escHtml(d.error)}</span></div>`;
  else if (d.lines) d.lines.forEach(l => { html += `<div class="credit-row"><span class="credit-label">${l.label}</span><span class="credit-val">${l.value}</span></div>`; });
  else html = `<div class="credit-row"><span class="credit-label">${escHtml(d.message||"Non disponible")}</span></div>`;
  document.getElementById("credit-content").innerHTML = html;
}
function closeModal() { document.getElementById("credit-modal").classList.remove("open"); }

// ── SETTINGS ───────────────────────────────────────────
const _PALETTE_COLORS = [
  {name:"NVIDIA", hex:"#76b900"},
  {name:"Violet", hex:"#7c6af7"},
  {name:"Bleu", hex:"#3b82f6"},
  {name:"Rose", hex:"#ec4899"},
  {name:"Orange", hex:"#f97316"},
  {name:"Rouge", hex:"#ef4444"},
  {name:"Cyan", hex:"#06b6d4"},
  {name:"Jaune", hex:"#eab308"},
];

function openSettings() {
  closeAllSubmenus();
  if (document.getElementById("config-dropdown").classList.contains("open")) toggleConfigPanel();
  document.getElementById("settings-modal").classList.add("open");
  document.body.style.overflow = "hidden";
  buildProvidersList();
  syncSettingsLocal();
  loadAccountInfo();
  loadCustomInstructions();
  loadAppearancePrefs();
  loadPrivacyStats();
  loadMemoryState();
  loadPreferences();
  buildSettingsPalette();
  try { document.getElementById("memory-toggle").checked = localStorage.getItem("sam_memory_enabled") === "true"; } catch(e) {}
}
function closeSettings() {
  document.getElementById("settings-modal").classList.remove("open");
  document.body.style.overflow = "";
}
function switchSettings(section) {
  document.querySelectorAll(".s-nav-item").forEach(n => n.classList.toggle("active", n.dataset.section === section));
  document.querySelectorAll(".s-section").forEach(s => s.classList.toggle("active", s.id === "s-"+section));
}

// ── Général : compte ────────────────────────────────────
function loadAccountInfo() {
  let email = "";
  try { email = localStorage.getItem("sam_user_email") || ""; } catch(e) {}
  if (!email) {
    try {
      const raw = localStorage.getItem("sam_auth") || localStorage.getItem("sam_session");
      if (raw) { const d = JSON.parse(raw); email = d.email || ""; }
    } catch(e) {}
  }
  const emailEl = document.getElementById("s-account-email");
  const avatarEl = document.getElementById("s-account-avatar");
  emailEl.textContent = email || "Non connecté";
  avatarEl.textContent = email ? email[0].toUpperCase() : "?";

  let name = "";
  try { name = localStorage.getItem("sam_display_name") || ""; } catch(e) {}
  document.getElementById("s-display-name").value = name;
}
function saveDisplayName(val) {
  try { localStorage.setItem("sam_display_name", val); } catch(e) {}
  _syncPrefsToServer();
}

// ── Général : instructions personnalisées ───────────────
function loadCustomInstructions() {
  let val = "";
  try { val = localStorage.getItem("sam_custom_instructions") || ""; } catch(e) {}
  document.getElementById("s-instructions").value = val;
  updateInstructionsStatus(val);
  window._customInstructions = val || undefined;
}
function onInstructionsInput(val) {
  try { localStorage.setItem("sam_custom_instructions", val); } catch(e) {}
  _syncPrefsToServer();
  updateInstructionsStatus(val);
  window._customInstructions = val.trim() || undefined;
}
function updateInstructionsStatus(val) {
  const len = (val || "").length;
  document.getElementById("s-instructions-count").textContent = len + " caractères";
  const badge = document.getElementById("s-instructions-status");
  badge.textContent = len > 0 ? "Actif" : "Vide";
  badge.style.color = len > 0 ? "var(--accent2)" : "";
}
function clearCustomInstructions() {
  document.getElementById("s-instructions").value = "";
  onInstructionsInput("");
  showToast("Instructions effacées");
}

// ── Apparences ───────────────────────────────────────────
function loadAppearancePrefs() {
  const isLight = document.body.classList.contains("light");
  document.getElementById("s-mode-dark").classList.toggle("active", !isLight);
  document.getElementById("s-mode-light").classList.toggle("active", isLight);

  let fs = 100;
  try { fs = parseInt(localStorage.getItem("sam_font_size") || "100", 10); } catch(e) {}
  document.getElementById("s-fontsize").value = fs;
  document.getElementById("s-fontsize-label").textContent = fs + "%";

  let density = "comfortable";
  try { density = localStorage.getItem("sam_density") || "comfortable"; } catch(e) {}
  document.getElementById("s-density-compact").classList.toggle("active", density === "compact");
  document.getElementById("s-density-comfortable").classList.toggle("active", density === "comfortable");
}
function setThemeMode(mode) {
  const isLight = document.body.classList.contains("light");
  if ((mode === "light") !== isLight) toggleTheme();
  document.getElementById("s-mode-dark").classList.toggle("active", mode === "dark");
  document.getElementById("s-mode-light").classList.toggle("active", mode === "light");
}
function setFontSize(val) {
  document.getElementById("s-fontsize-label").textContent = val + "%";
  document.documentElement.style.setProperty("--user-font-scale", (val/100));
  document.body.style.fontSize = (17 * (val/100)) + "px";
  try { localStorage.setItem("sam_font_size", val); } catch(e) {}
  _syncPrefsToServer();
}
function setDensity(mode) {
  document.getElementById("s-density-compact").classList.toggle("active", mode === "compact");
  document.getElementById("s-density-comfortable").classList.toggle("active", mode === "comfortable");
  document.body.classList.toggle("density-compact", mode === "compact");
  try { localStorage.setItem("sam_density", mode); } catch(e) {}
  _syncPrefsToServer();
}
function buildSettingsPalette() {
  const grid = document.getElementById("s-palette-grid");
  if (!grid) return;
  grid.innerHTML = "";
  // Use same themes array as main palette when available
  const colors = typeof THEMES !== "undefined" ? THEMES : _PALETTE_COLORS;
  let current = "";
  try { current = localStorage.getItem("mt_theme") || localStorage.getItem("sam_accent") || ""; } catch(e) {}
  colors.forEach(c => {
    const hex = c.accent || c.hex;
    const name = c.name;
    const item = document.createElement("div");
    const isActive = hex.toLowerCase() === current.toLowerCase() || (c.id && c.id === current);
    item.className = "palette-item" + (isActive ? " active" : "");
    item.innerHTML = `<span class="palette-swatch" style="background:${hex}"></span><span>${name}</span>`;
    item.onclick = () => applySettingsAccent(hex, item);
    grid.appendChild(item);
  });
}
function applySettingsAccent(hex, el) {
  document.querySelectorAll("#s-palette-grid .palette-item").forEach(i => i.classList.remove("active"));
  el.classList.add("active");
  // Find matching theme object or apply raw hex
  if (typeof THEMES !== "undefined") {
    const t = THEMES.find(x => x.accent.toLowerCase() === hex.toLowerCase());
    if (t) { applyTheme(t); return; }
  }
  document.documentElement.style.setProperty("--accent", hex);
  try { localStorage.setItem("sam_accent", hex); } catch(e) {}
  _syncPrefsToServer();
}

// ── Fournisseurs ─────────────────────────────────────────
function buildProvidersList() {
  const el = document.getElementById("s-providers-list"); el.innerHTML = "";
  _ALL_PROVIDERS.forEach(([id,name]) => {
    const vis = getVisibleProviders().some(([vid]) => vid === id);
    const d = document.createElement("div"); d.className = "s-provider-item";
    d.innerHTML = `
      <div class="s-provider-dot ${vis ? "ok" : ""}"></div>
      <label for="sp-${id}" class="s-provider-name">${name}</label>
      <label class="s-toggle">
        <input type="checkbox" id="sp-${id}" ${vis?"checked":""} onchange="toggleProvider('${id}',this.checked)">
        <span class="s-toggle-track"></span>
      </label>`;
    el.appendChild(d);
  });
}
function toggleProvider(id, show) {
  if (show) _HIDDEN_PROVIDER_IDS.delete(id); else _HIDDEN_PROVIDER_IDS.add(id);
  const psel = document.getElementById("provider-sel"); psel.innerHTML = "";
  getVisibleProviders().forEach(([vid,label]) => {
    const o = document.createElement("option"); o.value = vid; o.textContent = label; psel.appendChild(o);
  });
  onProviderChange();
  buildProvidersList();
}
function syncSettingsLocal() {
  const e = document.getElementById("local-engine").value;
  document.getElementById("s-local-engine").value = e;
}
function applyLocalEngine() {
  const val = document.getElementById("s-local-engine").value;
  document.getElementById("local-engine").value = val;
  document.getElementById("local-engine").dispatchEvent(new Event("change"));
  onEngineChange();
  localStorage.setItem(_LOCAL_ENGINE_KEY, val);
  showToast("Moteur local : " + (_ENGINE_NAMES[val] || val));
}
function loadLocalEngine() {
  const saved = localStorage.getItem(_LOCAL_ENGINE_KEY);
  if (saved && ["ollama","lmstudio","llamacpp"].includes(saved)) {
    document.getElementById("s-local-engine").value = saved;
    document.getElementById("local-engine").value = saved;
    document.getElementById("local-url").value = _ENGINE_URLS[saved] || "http://localhost:11434";
  }
}
async function checkLocalConnection() {
  const engine = document.getElementById("local-engine").value;
  const url = document.getElementById("local-url").value;
  const dot = document.getElementById("s-local-dot");
  const text = document.getElementById("s-local-text");
  dot.className = "s-dot";
  text.textContent = "Vérification…";
  try {
    const r = await fetch("/api/local/models", {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({engine, url})
    });
    const d = await r.json();
    if (d.models && d.models.length > 0) {
      dot.className = "s-dot ok";
      text.textContent = "Connecté — " + d.models.length + " modèle(s) disponible(s)";
    } else if (d.models && d.models.length === 0) {
      dot.className = "s-dot ok";
      text.textContent = "Connecté — aucun modèle installé";
    } else {
      dot.className = "s-dot err";
      text.textContent = "Erreur de connexion";
    }
  } catch(e) {
    dot.className = "s-dot err";
    text.textContent = "Erreur de connexion";
  }
}

// ── Confidentialité ───────────────────────────────────────
function loadPrivacyStats() {
  let convCount = 0, msgCount = 0;
  try {
    const convs = typeof conversations === "object" ? conversations : {};
    convCount = Object.keys(convs).length;
    msgCount = Object.values(convs).reduce((a,c) => a + (c.messages ? c.messages.length : 0), 0);
  } catch(e) {}
  document.getElementById("s-stat-convs").textContent = convCount;
  document.getElementById("s-stat-msgs").textContent = msgCount;

  let bytes = 0;
  try {
    for (let k in localStorage) {
      if (Object.prototype.hasOwnProperty.call(localStorage, k)) {
        bytes += (localStorage[k]||"").length + k.length;
      }
    }
  } catch(e) {}
  const kb = (bytes/1024).toFixed(1);
  document.getElementById("s-stat-size").textContent = kb + " Ko";
}
function exportAllData() {
  try {
    const data = { conversations: typeof conversations === "object" ? conversations : {}, exported_at: new Date().toISOString() };
    const blob = new Blob([JSON.stringify(data, null, 2)], {type:"application/json"});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "samagent-export-" + Date.now() + ".json";
    a.click();
    showToast("Export terminé");
  } catch(e) { showToast("Erreur export: " + e.message); }
}
function clearAllHistory() {
  if (!confirm("Effacer toutes les conversations locales ? Cette action est irréversible.")) return;
  conversations = {}; newConv(); persistConvs(); renderConvList();
  loadPrivacyStats();
  showToast("Historique effacé");
}

// ── Mémoire (par conversation) ────────────────────────
function loadMemoryState() {
  const conv = getConv();
  const hasMemory = conv && conv.memory;
  document.getElementById("s-memory-preview").textContent = hasMemory
    ? conv.memory
    : "Aucune mémoire pour cette conversation.";
  document.getElementById("memory-toggle").checked = conv ? conv.memoryEnabled !== false : false;
}

function toggleMemoryEnabled(checked) {
  const conv = getConv();
  if (!conv) return;
  conv.memoryEnabled = checked;
  persistConvs();
}

async function generateMemory() {
  const conv = getConv();
  if (!conv || !conv.messages.length) {
    showToast("Aucun message dans cette conversation.");
    return;
  }
  showToast("Compactage en cours…");
  try {
    const r = await fetch("/api/sam/memory/compact", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({messages: conv.messages})
    });
    const d = await r.json();
    if (d.ok && d.memory) {
      conv.memory = d.memory;
      persistConvs();
      document.getElementById("s-memory-preview").textContent = d.memory;
      showToast("Mémoire mise à jour");
    } else {
      showToast("Erreur : " + (d.error || "Génération impossible"));
    }
  } catch(e) {
    showToast("Erreur réseau : " + e.message);
  }
}

// ── Préférences ───────────────────────────────────────────
function loadPreferences() {
  document.querySelectorAll("#s-preferences [data-effort]").forEach(b => {
    b.classList.toggle("active", b.dataset.effort === _effort);
  });
  let lang = "fr";
  try { lang = localStorage.getItem("sam_language") || "fr"; } catch(e) {}
  document.getElementById("s-language").value = lang;
  let sound = false, enterSend = true;
  try {
    sound = localStorage.getItem("sam_sound_enabled") === "true";
    enterSend = localStorage.getItem("sam_enter_send") !== "false";
  } catch(e) {}
  document.getElementById("s-sound-toggle").checked = sound;
  document.getElementById("s-enter-toggle").checked = enterSend;
}
function saveLanguagePref(val) {
  try { localStorage.setItem("sam_language", val); } catch(e) {}
  _syncPrefsToServer();
  showToast("Langue définie : " + (val === "fr" ? "Français" : val === "en" ? "English" : "Español"));
}
function toggleSound(checked) {
  try { localStorage.setItem("sam_sound_enabled", checked ? "true" : "false"); } catch(e) {}
  _syncPrefsToServer();
}
function toggleEnterSend(checked) {
  try { localStorage.setItem("sam_enter_send", checked ? "true" : "false"); } catch(e) {}
  _syncPrefsToServer();
}

// ── Préférences persistées (localStorage + serveur) ─────
const _PREFS_KEYS = ["sam_font_size","sam_density","sam_language","sam_sound_enabled","sam_enter_send","sam_display_name","sam_custom_instructions","sam_memory_enabled","sam_accent","mt_theme","sam_local_engine"];

function _collectPrefs() {
  const p = {};
  for (const k of _PREFS_KEYS) {
    try { const v = localStorage.getItem(k); if (v !== null) p[k] = v; } catch(e) {}
  }
  return p;
}
function _syncPrefsToServer() {
  const p = _collectPrefs();
  fetch('/api/prefs', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(p), signal:AbortSignal.timeout(3000)}).catch(()=>{});
}
function _loadPrefsFromServer() {
  fetch('/api/prefs', {signal:AbortSignal.timeout(3000)}).then(r=>r.json()).then(data => {
    if (!data || data.error) return;
    for (const [k, v] of Object.entries(data)) {
      if (v && _PREFS_KEYS.includes(k)) {
        try { localStorage.setItem(k, v); } catch(e) {}
      }
    }
  }).catch(()=>{});
}

// ── INIT ───────────────────────────────────────────────
function initApp() {
  loadLocalEngine();
  const psel = document.getElementById("provider-sel"); psel.innerHTML = "";
  getVisibleProviders().forEach(([id, label]) => {
    const o = document.createElement("option"); o.value = id; o.textContent = label; psel.appendChild(o);
  });
  _applyMode("auto");  // Start in Auto mode
  const sv = document.getElementById("profile-sel").options[document.getElementById("profile-sel").selectedIndex];
  document.getElementById("cd-profile-label").textContent = sv ? sv.text : "Assistant général";
  document.getElementById("cd-effort-label").textContent = _EFFORT_NAMES[_effort];
  document.getElementById("cd-search-label").textContent = "Standard";
  if (!document.body.classList.contains("light")) document.getElementById("config-dropdown").classList.add("dark");
  _loadPrefsFromServer();
  loadLocalConvs();
  // Don't create a blank conversation if conversations already exist
  const convIds = Object.keys(conversations);
  if (convIds.length > 0) {
    activeConvId = convIds[convIds.length - 1];
    renderConvList();
    renderChat();
  } else {
    newConv();
  }
  // Sync conversations from server (source of truth)
  fetchServerConvs().then(serverConvs => {
    if (serverConvs && Object.keys(serverConvs).length > 0) {
      let changed = false;
      for (const [id, srv] of Object.entries(serverConvs)) {
        const local = conversations[id];
        if (!local) {
          conversations[id] = srv;
          changed = true;
        } else {
          const srvMsgs = (srv.messages || []).length;
          const localMsgs = (local.messages || []).length;
          if (srvMsgs > localMsgs) {
            conversations[id] = srv;
            changed = true;
          }
        }
      }
      if (changed) {
        persistConvs();
        renderConvList();
        if (!activeConvId || !conversations[activeConvId]) {
          const ids = Object.keys(conversations);
          if (ids.length) switchConv(ids[ids.length - 1]);
        }
      }
    }
    updateStorageMeter();
  });
  autoResize(); buildPalette(); loadSavedTheme();

  // Prompt pending depuis page Compétences
  const pending = sessionStorage.getItem('samagent_pending_prompt');
  if (pending && !window._pendingPromptHandled) {
    window._pendingPromptHandled = true;
    sessionStorage.removeItem('samagent_pending_prompt');
    setTimeout(() => { quickPrompt(pending); }, 600);
  }
}
