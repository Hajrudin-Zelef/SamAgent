// ── CONVERSATIONS ──────────────────────────────────────────────
function newConv() {
  const id = "c" + Date.now();
  conversations[id] = {title:"Nouvelle conversation", messages:[]};
  activeConvId = id; renderConvList(); renderChat();
}
function switchConv(id) {
  if (id === activeConvId) return;
  activeConvId = id; renderConvList(); renderChat();
}
function deleteConv(id, e) {
  e.stopPropagation();
  delete conversations[id];
  const ids = Object.keys(conversations);
  if (ids.length) activeConvId = ids[ids.length-1];
  else { newConv(); return; }
  renderConvList(); renderChat();
}
function renderConvList() {
  const el = document.getElementById("conv-list");
  el.innerHTML = "";
  const entries = Object.entries(conversations).reverse();
  if (entries.length) {
    const lbl = document.createElement("div");
    lbl.className = "conv-section-label"; lbl.textContent = "Récent";
    el.appendChild(lbl);
  }
  entries.forEach(([id, conv]) => {
    const div = document.createElement("div");
    div.className = "conv-item" + (id===activeConvId?" active":"");
    div.onclick = () => switchConv(id);
    div.innerHTML = `<span class="conv-dot"></span>
      <span class="conv-title">${escHtml(conv.title)}</span>
      <button class="conv-del" onclick="deleteConv('${id}',event)">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
        </svg>
      </button>`;
    el.appendChild(div);
  });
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
function persistConvs() {
  try { localStorage.setItem("mt_convs", JSON.stringify(conversations)); } catch(e){}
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
