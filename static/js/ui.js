// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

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
  if (role==="assistant") { addCopyButtons(div); enhanceCallouts(div); enhanceCheckboxes(div); }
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
    if (pre.querySelector(".code-toolbar")) return;
    const code = pre.querySelector("code");
    let lang = "";
    if (code) {
      const m = (code.className||"").match(/language-(\w+)/);
      if (m) lang = m[1];
    }
    const bar = document.createElement("div");
    bar.className = "code-toolbar";

    const label = document.createElement("span");
    label.className = "code-lang-label";
    label.textContent = lang || "text";
    bar.appendChild(label);

    const actions = document.createElement("div");
    actions.className = "code-actions";

    const copyBtn = document.createElement("button");
    copyBtn.className = "copy-btn";
    copyBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`;
    copyBtn.title = "Copier";
    copyBtn.onclick = () => {
      const txt = code?.innerText || pre.innerText;
      navigator.clipboard.writeText(txt).then(() => {
        copyBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>`;
        setTimeout(()=>{ copyBtn.innerHTML=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`; }, 2000);
      });
    };

    const dlBtn = document.createElement("button");
    dlBtn.className = "copy-btn";
    dlBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`;
    dlBtn.title = "Télécharger";
    dlBtn.onclick = () => {
      const txt = code?.innerText || pre.innerText;
      const ext = {python:"py",javascript:"js",js:"js",bash:"sh",shell:"sh",yaml:"yml",json:"json",html:"html",css:"css",sql:"sql",java:"java",c:"c",cpp:"cpp"}[lang] || "txt";
      const blob = new Blob([txt], {type:"text/plain"});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "code." + ext;
      a.click();
    };

    actions.appendChild(copyBtn);
    actions.appendChild(dlBtn);
    bar.appendChild(actions);
    pre.insertBefore(bar, pre.firstChild);
  });
}
const _CALLOUT_ICONS = {
  warning: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" width="20" height="20"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
  success: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" width="20" height="20"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>`,
  lock: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" width="20" height="20"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/><circle cx="12" cy="16" r="1.5"/></svg>`,
  info: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" width="20" height="20"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>`,
};

function enhanceCallouts(el) {
  (el||document).querySelectorAll(".bubble blockquote").forEach(bq => {
    if (bq.dataset.enhanced) return;
    const txt = bq.textContent.trim();
    let type = null;
    if (/^(🛡️|⚡|⚠️|⚠)/.test(txt)) type = "warning";
    else if (/^(✨|🏆|👑|✅|☑️)/.test(txt)) type = "success";
    else if (/^(🗝️|🔐|🔒)/.test(txt)) type = "lock";
    else if (/^(💎|🌟|ℹ️|💡)/.test(txt)) type = "info";
    if (type) {
      bq.classList.add("callout", "callout-"+type);
      bq.dataset.enhanced = "1";
      const icon = document.createElement("span");
      icon.className = "callout-icon";
      icon.innerHTML = _CALLOUT_ICONS[type];
      bq.prepend(icon);
    }
  });
}
function enhanceCheckboxes(el) {
  (el||document).querySelectorAll(".bubble li").forEach(li => {
    const txt = li.textContent;
    if (li.dataset.enhanced) return;
    if (/^\s*\[( |x|X)\]\s*/.test(txt)) {
      const checked = /^\s*\[(x|X)\]/.test(txt);
      li.innerHTML = li.innerHTML.replace(/^\s*\[( |x|X)\]\s*/, "");
      const box = document.createElement("span");
      box.className = "md-checkbox" + (checked ? " checked" : "");
      box.innerHTML = checked ? "✓" : "";
      li.prepend(box);
      li.classList.add("md-task-item");
      li.dataset.enhanced = "1";
    }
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
