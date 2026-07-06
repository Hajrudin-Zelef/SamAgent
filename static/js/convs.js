// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

// ── CONVERSATIONS ──────────────────────────────────────────────
function newConv() {
  purgeEmptyConvs();
  const id = "c" + Date.now();
  conversations[id] = {title:"Nouvelle conversation", messages:[], favorited:false, memory:"", memoryEnabled:true};
  activeConvId = id; renderConvList(); renderChat(); if(typeof hideInputBar==='function') hideInputBar(false);
}
function purgeEmptyConvs() {
  Object.keys(conversations).forEach(id => {
    const c = conversations[id];
    if (c && (!c.messages || c.messages.length === 0) && !c.favorited && id !== activeConvId) {
      delete conversations[id];
    }
  });
  persistConvs();
}
function switchConv(id) {
  if (id === activeConvId) return;
  closeAllConvMenus();
  activeConvId = id; renderConvList(); renderChat(); if(typeof hideInputBar==='function') hideInputBar(false);
}
function toggleFavorite(id) {
  const c = conversations[id];
  if (!c) return;
  c.favorited = !c.favorited;
  persistConvs(); renderConvList();
  showToast(c.favorited ? "⭐ Ajouté aux favoris" : "Retiré des favoris");
}
function renameConv(id) {
  closeAllConvMenus();
  const c = conversations[id];
  if (!c) return;
  const newTitle = prompt("Nouveau nom :", c.title);
  if (newTitle && newTitle.trim()) {
    c.title = newTitle.trim();
    persistConvs(); renderConvList();
  }
}
function deleteConv(id, e) {
  e.stopPropagation(); closeAllConvMenus();
  if (!confirm(`Supprimer "${conversations[id]?.title || 'cette conversation'}" ?`)) return;
  delete conversations[id];
  persistConvs();
  const ids = Object.keys(conversations);
  if (ids.length) activeConvId = ids[ids.length-1];
  else { newConv(); return; }
  renderConvList(); renderChat();
}
function toggleConvMenu(id, btn) {
  // Close all other menus first
  document.querySelectorAll('.conv-menu-dropdown.open').forEach(d => {
    if (d.dataset.convId !== id) d.classList.remove('open');
  });
  const drop = document.getElementById("conv-menu-" + id);
  if (!drop) return;
  const isOpen = drop.classList.contains('open');
  closeAllConvMenus();
  if (!isOpen) {
    drop.classList.add('open');
    // Position the dropdown above or below
    const rect = btn.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom;
    drop.style.position = 'fixed';
    drop.style.left = Math.min(rect.left + rect.width - 160, window.innerWidth - 170) + 'px';
    if (spaceBelow > 200) {
      drop.style.top = rect.bottom + 'px';
      drop.style.bottom = 'auto';
    } else {
      drop.style.top = 'auto';
      drop.style.bottom = (window.innerHeight - rect.top) + 'px';
    }
  }
}
function closeAllConvMenus() {
  document.querySelectorAll('.conv-menu-dropdown.open').forEach(d => d.classList.remove('open'));
}
document.addEventListener('pointerdown', e => {
  if (!e.target.closest('.conv-menu-btn') && !e.target.closest('.conv-menu-dropdown'))
    closeAllConvMenus();
});
let _convSearchQuery = "";
function filterConvs(q) {
  _convSearchQuery = q.toLowerCase().trim();
  renderConvList();
}
function renderConvList() {
  const el = document.getElementById("conv-list");
  el.innerHTML = "";
  const entries = Object.entries(conversations).filter(([,c]) =>
    !_convSearchQuery || c.title.toLowerCase().includes(_convSearchQuery)
  );
  const favorites = entries.filter(([,c]) => c.favorited);
  const others = entries.filter(([,c]) => !c.favorited);

  if (favorites.length) {
    const lbl = document.createElement("div");
    lbl.className = "conv-section-label"; lbl.textContent = "⭐ Favoris";
    el.appendChild(lbl);
    favorites.reverse().forEach(([id, conv]) => renderConvItem(el, id, conv));
  }
  if (others.length) {
    const lbl = document.createElement("div");
    lbl.className = "conv-section-label"; lbl.textContent = "Récent";
    el.appendChild(lbl);
    others.reverse().forEach(([id, conv]) => renderConvItem(el, id, conv));
  }
}
function renderConvItem(el, id, conv) {
  const div = document.createElement("div");
  div.className = "conv-item" + (id===activeConvId?" active":"");
  div.onclick = () => switchConv(id);
  div.innerHTML = `<span class="conv-dot${conv.favorited?' fav':''}"></span>
    <span class="conv-title">${escHtml(conv.title)}</span>
    <div class="conv-menu-wrap">
      <button class="conv-menu-btn" onclick="event.stopPropagation();toggleConvMenu('${id}',this)">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
          <circle cx="12" cy="5" r="1.5"/>
          <circle cx="12" cy="12" r="1.5"/>
          <circle cx="12" cy="19" r="1.5"/>
        </svg>
      </button>
      <div class="conv-menu-dropdown" id="conv-menu-${id}" data-conv-id="${id}">
        <button onclick="event.stopPropagation();toggleFavorite('${id}')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
            <polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>
          </svg>
          ${conv.favorited ? 'Retirer des favoris' : 'Favoris'}
        </button>
        <button onclick="event.stopPropagation();renameConv('${id}')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
            <path d="M12 20h9"/>
            <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>
          </svg>
          Renommer
        </button>
        <button class="danger" onclick="deleteConv('${id}',event)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
            <path d="M3 6h18"/>
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
            <line x1="10" y1="11" x2="10" y2="17"/>
            <line x1="14" y1="11" x2="14" y2="17"/>
          </svg>
          Supprimer
        </button>
      </div>
    </div>`;
  el.appendChild(div);
}
function getConv() { return conversations[activeConvId]; }
function clearHistory() {
  if (!activeConvId) return;
  conversations[activeConvId].messages = [];
  renderChat(); persistConvs();
}
function loadLocalConvs() {
  try { const s=localStorage.getItem("mt_convs"); if(s) conversations=JSON.parse(s); } catch(e){}
}
function updateStorageMeter() {
  const el = document.getElementById('storage-meter');
  if (!el) return;
  try {
    const raw = JSON.stringify(conversations);
    const bytes = raw.length;
    const used = (bytes / (20 * 1024 * 1024) * 100).toFixed(1);
    const mb = (bytes / (1024 * 1024)).toFixed(1);
    el.querySelector('.fill').style.width = Math.min(parseFloat(used), 100) + '%';
    el.querySelector('.label').textContent = mb + ' Mo / 20 Mo';
    el.querySelector('.fill').style.background = parseFloat(used) > 60 ? '#f87171' : parseFloat(used) > 35 ? '#fbbf24' : 'var(--color-brand)';
  } catch(e) {}
}

function persistConvs() {
  try { localStorage.setItem("mt_convs", JSON.stringify(conversations)); } catch(e){}
  saveServerConvs();
  updateStorageMeter();
}

// ── SERVER SYNC ──────────────────────────────────────────────
async function fetchServerConvs() {
  try {
    const resp = await fetch("/api/convs");
    if (!resp.ok) return null;
    const data = await resp.json();
    return data.conversations || null;
  } catch(e) {
    return null;
  }
}
async function saveServerConvs() {
  try {
    const resp = await fetch("/api/convs/save", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({conversations})
    });
    return resp.ok;
  } catch(e) {
    return false;
  }
}

async function saveConv() {
  const conv = getConv();
  if (!conv||!conv.messages.length) { showToast("Aucun message à sauvegarder"); return; }
  const r = await fetch("/api/save", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({title:conv.title, messages:conv.messages,
      provider:document.getElementById("provider-sel").value,
      model:document.getElementById("model-sel").value,
      profile:document.getElementById("profile-sel").value})
  });
  const d = await r.json();
  if (d.file) showToast("Sauvegardé : " + d.file);
}
