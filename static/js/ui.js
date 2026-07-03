// ── RENDER CHAT ────────────────────────────────────────────────
function renderChat() {
  const area = document.getElementById("chat-area");
  const conv = getConv();
  area.innerHTML = "";
  if (!conv||!conv.messages.length) {
    area.innerHTML = `<div class="welcome" id="welcome">
      <div class="welcome-orb"><img src="/static/img/logo.svg" alt="logo" style="width:36px;height:36px;object-fit:contain;"></div>
      <h2>Bonjour 👋</h2>
      <p>Sélectionnez un provider, choisissez votre profil et commencez à discuter.</p>
      <div class="welcome-pills">
        <div class="welcome-pill" onclick="quickPrompt('Explique-moi les bases de Kubernetes')">Kubernetes</div>
        <div class="welcome-pill" onclick="quickPrompt('Écris un script Python pour analyser des logs')">Script logs</div>
        <div class="welcome-pill" onclick="quickPrompt('Quelles sont les meilleures pratiques Zero Trust ?')">Zero Trust</div>
        <div class="welcome-pill" onclick="quickPrompt('Comment configurer un VLAN sur Cisco ?')">VLAN Cisco</div>
      </div>
    </div>`;
    return;
  }
  conv.messages.forEach(m => appendMsg(m.role, m.content, false));
  scrollBottom();
}

function appendMsg(role, content, scroll=true) {
  const area = document.getElementById("chat-area");
  document.getElementById("welcome")?.remove();
  const div = document.createElement("div");
  div.className = "msg " + role;
  const avatarUser = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`;
  const avatarAI   = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="3"/><line x1="8" y1="15" x2="8" y2="17"/><line x1="16" y1="15" x2="16" y2="17"/><line x1="12" y1="15" x2="12" y2="17"/></svg>`;
  if (role === "assistant") {
    const msgId = "msg-" + Date.now() + "-" + Math.random().toString(36).slice(2);
    div.innerHTML = `<div class="avatar">${avatarAI}</div>
    <div class="msg-bubble-wrap">
      <div class="bubble" id="${msgId}">${renderMd(content)}</div>
      <div class="msg-actions">
        <button class="msg-action-btn" title="J'aime" onclick="msgLike(this)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3H14z"/><path d="M7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>
        </button>
        <button class="msg-action-btn" title="Je n'aime pas" onclick="msgDislike(this)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3H10z"/><path d="M17 2h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>
        </button>
        <button class="msg-action-btn" title="Copier" onclick="msgCopy(this, '${msgId}')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        </button>
        <button class="msg-action-btn" title="Réessayer" onclick="msgRetry()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.5"/></svg>
        </button>
      </div>
    </div>`;
  } else {
    div.innerHTML = `<div class="avatar">${avatarUser}</div>
    <div class="bubble">${escHtml(content)}</div>`;
  }
  area.appendChild(div);
  if (role==="assistant") addCopyButtons(div);
  hlCode(div);
  if (scroll) scrollBottom();
  return div;
}

function renderMd(text) {
  try {
    marked.setOptions({breaks:true, gfm:true});
    const raw = marked.parse(text);
    return typeof DOMPurify !== "undefined" ? DOMPurify.sanitize(raw) : raw;
  } catch(e) { return escHtml(text); }
}
function escHtml(s) {
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function scrollBottom(force=false) {
  const a = document.getElementById("chat-area");
  const dist = a.scrollHeight - a.scrollTop - a.clientHeight;
  if (force || dist < 120) {
    a.scrollTo({top: a.scrollHeight, behavior: "smooth"});
  }
}
function hlCode(el) {
  (el||document).querySelectorAll("pre code").forEach(b => {
    try { hljs.highlightElement(b); } catch(e){}
  });
}
function addCopyButtons(el) {
  el.querySelectorAll("pre").forEach(pre => {
    if (pre.querySelector(".copy-btn")) return;
    const btn = document.createElement("button");
    btn.className = "copy-btn";
    btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>Copier`;
    btn.onclick = () => {
      const code = pre.querySelector("code")?.innerText || pre.innerText;
      navigator.clipboard.writeText(code).then(() => {
        btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>Copié`;
        setTimeout(()=>{ btn.innerHTML=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>Copier`; }, 2000);
      });
    };
    pre.appendChild(btn);
  });
}

// ── AUTO-RESIZE ────────────────────────────────────────────────
function autoResize() {
  const ta = document.getElementById("user-input");
  ta.addEventListener("input", () => {
    ta.style.height = "24px";
    ta.style.height = Math.min(ta.scrollHeight, 180) + "px";
  });
}

// ── TOAST ──────────────────────────────────────────────────────
function showToast(msg) {
  const t = document.createElement("div");
  t.className = "toast";
  t.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>${escHtml(msg)}`;
  document.body.appendChild(t);
  setTimeout(() => { t.style.transition="opacity 0.3s"; t.style.opacity="0"; setTimeout(()=>t.remove(),300); }, 2800);
}
