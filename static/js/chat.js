// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

// ── SEND ───────────────────────────────────────────────────────
document.getElementById("user-input").addEventListener("keydown", e => {
  if (e.key==="Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});

function quickPrompt(text) {
  document.getElementById("user-input").value = text;
  sendMessage();
}

let currentAbort = null;
let messageQueue = [];

function setSendBtn(isStreaming) {
  const btn = document.getElementById("send-btn");
  if (isStreaming) {
    btn.innerHTML = `<svg viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>`;
    btn.style.background = "linear-gradient(135deg,#f43f5e,#e11d48)";
    btn.style.boxShadow = "0 4px 20px rgba(244,63,94,0.45)";
    btn.onclick = () => { streaming = false; if(currentAbort) { currentAbort.abort(); } };
    btn.disabled = false;
  } else {
    btn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 2L11 13"/><path d="M22 2L15 22l-4-9-9-4 20-7z"/></svg>`;
    btn.style.background = "";
    btn.style.boxShadow = "";
    btn.onclick = sendMessage;
    btn.disabled = false;
  }
}

async function sendMessage() {
  const inputEl = document.getElementById("user-input");
  const rawText = inputEl.value.trim();
  if (rawText.startsWith("/")) {
    const handled = await samHandleCommand(rawText);
    if (handled) { inputEl.value = ""; return; }
  }
  const text = inputEl.value.trim();
  if (!text) return;

  // While streaming: queue the message instead of blocking
  if (streaming) {
    messageQueue.push(text);
    inputEl.value = ""; inputEl.style.height = "24px";
    // Show a visual indicator that messages are queued
    showQueuedIndicator();
    return;
  }

  const conv = getConv();
  if (!conv) return;

  // Close config panel on send
  const _cdf = document.getElementById("config-dropdown");
  if (_cdf.classList.contains("open")) {
    _cdf.classList.remove("open");
    document.getElementById("config-btn").classList.remove("active");
  }

  inputEl.value = ""; inputEl.style.height = "24px";
  conv.messages.push({role:"user", content:text});
  if (conv.title==="Nouvelle conversation" && text.length>3)
    conv.title = text.slice(0,42) + (text.length>42?"…":"");
  renderConvList();
  appendMsg("user", text);

  const area = document.getElementById("chat-area");
  const aiDiv = document.createElement("div");
  aiDiv.className = "msg assistant";
  const bubbleId = "bubble-" + Date.now() + "-" + Math.random().toString(36).slice(2);
  const avatarAI = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="3"/><line x1="8" y1="15" x2="8" y2="17"/><line x1="16" y1="15" x2="16" y2="17"/><line x1="12" y1="15" x2="12" y2="17"/></svg>`;
  aiDiv.innerHTML = `<div class="avatar">${avatarAI}</div>
    <div class="msg-bubble-wrap">
      <div class="bubble" id="${bubbleId}">
        <div class="nv-spinner"><div class="nv-spinner-ring"></div><div class="nv-spinner-logo"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="3"/><line x1="8" y1="15" x2="8" y2="17"/><line x1="16" y1="15" x2="16" y2="17"/><line x1="12" y1="15" x2="12" y2="17"/></svg></div></div>
      </div>
      <div class="msg-actions" id="${bubbleId}-actions" style="display:none">
        <button class="msg-action-btn" title="J'aime" onclick="msgLike(this)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3H14z"/><path d="M7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>
        </button>
        <button class="msg-action-btn" title="Je n'aime pas" onclick="msgDislike(this)">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3H10z"/><path d="M17 2h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17"/></svg>
        </button>
        <button class="msg-action-btn" title="Copier" onclick="msgCopy(this, '${bubbleId}')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        </button>
        <button class="msg-action-btn" title="Réessayer" onclick="msgRetry()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-3.5"/></svg>
        </button>
      </div>
    </div>`;
  area.appendChild(aiDiv);
  _userScrolledUp = false;
  scrollBottom();

  const provider = document.getElementById("provider-sel").value;
  const model    = document.getElementById("model-sel").value;
  const profile  = document.getElementById("profile-sel").value;
  const localUrl = document.getElementById("local-url").value;
  const engine   = document.getElementById("local-engine").value;
  const webSearch = document.getElementById("web-search-toggle").checked || _searchMode === "deep";
  const effort   = _effort || "medium";
  let sysPrompt = SYSTEM_PROMPTS[profile]?.[1] || "";
  if (profile === "custom" && window._customInstructions) sysPrompt = window._customInstructions;
  const messages = [{role:"system",content:sysPrompt}, ...conv.messages];

  streaming = true;
  currentAbort = new AbortController();
  setSendBtn(true);
  let fullText = "";
  let _modelUsed = "";

  try {
    const resp = await fetch("/api/stream", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({provider, model, messages, local_url:localUrl, engine, web_search:webSearch, effort, thinking: _thinking, conv_memory: conv.memory || ""}),
      signal: currentAbort.signal
    });
    if (!resp.ok) {
      const b = document.getElementById(bubbleId);
      if (b) b.innerHTML = `<span style="color:var(--danger);font-size:.85rem">⚠ Erreur serveur HTTP ${resp.status}</span>`;
      throw new Error("HTTP " + resp.status);
    }
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buffer = "";

    outer: while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buffer += dec.decode(value, {stream:true});
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const d = line.slice(6);
        if (d.trim() === "[DONE]") break outer;
        try {
          const obj = JSON.parse(d);
          if (obj.content) {
            const b = document.getElementById(bubbleId);
            if (b && !fullText) {
              b.innerHTML = "";
            }
            fullText += obj.content;
            if (b) {
              b.innerHTML = renderMd(fullText);
              addCopyButtons(aiDiv);
              hlCode(aiDiv);
              if (!_userScrolledUp) scrollBottom(true);
            }
          }
          if (obj._model) {
            _modelUsed = obj._model;
          }
          if (obj.error) {
            const b = document.getElementById(bubbleId);
            if (b) b.innerHTML = `<span style="color:var(--danger);font-size:.85rem">⚠ ${escHtml(obj.error)}</span>`;
            break outer;
          }
        } catch(e){}
      }
    }
    if (buffer.startsWith("data: ")) {
      const d = buffer.slice(6);
      if (d.trim() !== "[DONE]") {
        try {
          const obj = JSON.parse(d);
          if (obj.content) {
            fullText += obj.content;
            const b = document.getElementById(bubbleId);
            if (b) { b.innerHTML = renderMd(fullText); addCopyButtons(aiDiv); hlCode(aiDiv); scrollBottom(); }
          }
          if (obj._model) {
            _modelUsed = obj._model;
          }
        } catch(e){}
      }
    }
  } catch(e) {
    if (e.name !== "AbortError") {
      const b = document.getElementById(bubbleId);
      if (b) b.innerHTML = `<span style="color:var(--danger);font-size:.85rem">⚠ Erreur : ${escHtml(e.message)}</span><br><button class=\"retry-btn\" onclick=\"retryLast()\">↻ Réessayer</button>`;
    }
  } finally {
    streaming = false;
    currentAbort = null;
    setSendBtn(false);
    clearQueuedIndicator();
  }

  if (fullText) {
    const b = document.getElementById(bubbleId);
    if (b) { b.innerHTML = renderMd(fullText); addCopyButtons(aiDiv); hlCode(aiDiv); }
    const actionsEl = document.getElementById(bubbleId + "-actions");
    if (actionsEl) { actionsEl.style.display = ""; }
    // Show model attribution
    if (_modelUsed && actionsEl) {
      let attrEl = document.getElementById(bubbleId + "-model");
      if (!attrEl) {
        attrEl = document.createElement("div");
        attrEl.id = bubbleId + "-model";
        attrEl.className = "model-attribution";
        actionsEl.parentNode.appendChild(attrEl);
      }
      attrEl.textContent = "⚡ " + _modelUsed;
    }
    conv.messages.push({role:"assistant", content:fullText}); lastAssistantMessage = fullText;
    persistConvs();
    // Auto-compactage si la conversation devient longue
    if (conv.messages.length > 35 && conv.memoryEnabled !== false) {
      _autoCompact(conv);
    }
  } else {
    const b = document.getElementById(bubbleId);
    if (b && !b.querySelector("[style*='danger']")) {
      b.innerHTML = `<span style="color:var(--text3);font-size:.85rem;font-style:italic">— Arrêté —</span> <button class=\"retry-btn\" onclick=\"retryLast()\">↻ Réessayer</button>`;
    }
  }

  // Flush message queue: send next queued message
  if (messageQueue.length > 0) {
    const nextText = messageQueue.shift();
    document.getElementById("user-input").value = nextText;
    // Need to bypass the streaming guard — queue is flushed only after streaming=false
    setTimeout(() => sendMessage(), 50);
  }
}

function showQueuedIndicator() {
  const existing = document.getElementById("queue-indicator");
  if (existing) {
    existing.textContent = "✉ " + messageQueue.length + " message(s) en attente";
    return;
  }
  const el = document.createElement("div");
  el.id = "queue-indicator";
  el.textContent = "✉ " + messageQueue.length + " message(s) en attente";
  Object.assign(el.style, {
    textAlign: "center",
    padding: "4px 12px",
    fontSize: ".75rem",
    color: "var(--accent2)",
    background: "rgba(var(--accent-rgb),0.08)",
    borderBottom: "1px solid var(--border)",
    animation: "fadeUp 0.3s ease"
  });
  const inputBar = document.getElementById("input-bar");
  inputBar.parentNode.insertBefore(el, inputBar);
}

function clearQueuedIndicator() {
  const el = document.getElementById("queue-indicator");
  if (el) el.remove();
}

// ── MSG ACTION HANDLERS ──────────────────────────────────
function msgLike(btn) {
  const actions = btn.closest('.msg-actions');
  actions.querySelectorAll('.msg-action-btn').forEach(b => b.classList.remove('liked','disliked','active'));
  btn.classList.toggle('liked');
  showToast(btn.classList.contains('liked') ? '👍 Merci pour votre retour !' : 'Retour annulé');
}
function msgDislike(btn) {
  const actions = btn.closest('.msg-actions');
  actions.querySelectorAll('.msg-action-btn').forEach(b => b.classList.remove('liked','disliked','active'));
  btn.classList.toggle('disliked');
  showToast(btn.classList.contains('disliked') ? '👎 Retour enregistré' : 'Retour annulé');
}
function msgCopy(btn, bubbleId) {
  const bubble = document.getElementById(bubbleId);
  const text = bubble ? (bubble.innerText || bubble.textContent) : '';
  navigator.clipboard.writeText(text).then(() => {
    btn.classList.add('active');
    showToast('Réponse copiée');
    setTimeout(() => btn.classList.remove('active'), 2000);
  });
}
function msgRetry() { retryLast(); }

function retryLast() {
  const conv = getConv();
  if (!conv || !conv.messages.length) return;
  const last = conv.messages[conv.messages.length - 1];
  if (last.role !== "user") return;
  const text = last.content;
  conv.messages.pop();
  const area = document.getElementById("chat-area");
  const msgs = area.querySelectorAll(".msg");
  for (let i = msgs.length - 1; i >= 0; i--) {
    if (msgs[i].classList.contains("user") || msgs[i].classList.contains("assistant")) {
      msgs[i].remove();
      if (msgs[i].classList.contains("user")) break;
    }
  }
  persistConvs();
  document.getElementById("user-input").value = text;
  sendMessage();
}

function scrollChatToBottom() {
  const area = document.getElementById("chat-area");
  if (area) area.scrollTo({top: area.scrollHeight, behavior: "smooth"});
}
let _userScrolledUp = false;
// Scroll-to-bottom button visibility + user scroll tracking
function _initScrollBtn() {
  const area = document.getElementById("chat-area");
  const btn = document.getElementById("scroll-bottom-btn");
  if (!area || !btn) return;
  const check = () => {
    const nearBottom = area.scrollHeight - area.scrollTop - area.clientHeight < 80;
    btn.classList.toggle("show", !nearBottom);
    // Si l'utilisateur remonte → on arrête l'auto-scroll
    if (!nearBottom && _userScrolledUp === false) _userScrolledUp = true;
    // Si l'utilisateur redescend tout en bas → on reprend
    if (nearBottom && _userScrolledUp === true) _userScrolledUp = false;
  };
  area.addEventListener("scroll", check, {passive: true});
  setTimeout(check, 100);
}
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", _initScrollBtn);
} else {
  _initScrollBtn();
}

// ── AUTO-COMPACT (mémoire par conversation) ──────────────────
async function _autoCompact(conv) {
  if (!conv || conv.messages.length < 35) return;
  // Ne compacter que si activé pour cette conversation
  if (conv.memoryEnabled === false) return;

  const msgsToCompact = conv.messages.slice(0, -15); // tout sauf 15 derniers
  try {
    const r = await fetch("/api/sam/memory/compact", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({messages: msgsToCompact})
    });
    const d = await r.json();
    if (d.ok && d.memory) {
      conv.memory = d.memory;
      // Garder seulement les 15 derniers messages, la mémoire porte l'essentiel
      conv.messages = conv.messages.slice(-15);
      persistConvs();
    }
  } catch(e) {
    // Échec silencieux de la compaction
  }
}

// ── RAPPEL CROSS-SESSION ────────────────────────────────────
async function _recallMemory(query) {
  // Récupérer toutes les conversations avec leurs mémoires
  const convsList = Object.entries(conversations || {}).map(([id, c]) => ({
    id, title: c.title, memory: c.memory || "", messages: c.messages || []
  }));

  if (!convsList.length) {
    showSystemMessage("Aucune conversation à parcourir.");
    return;
  }

  showSystemMessage("🔍 *Recherche dans vos conversations...*");

  try {
    const r = await fetch("/api/sam/memory/recall", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({query, conversations: convsList})
    });
    const d = await r.json();
    if (d.ok && d.recall) {
      // Ajouter le résultat comme message système dans la conversation active
      const conv = getConv();
      if (conv) {
        conv.messages.push({role: "user", content: `[Rappel mémoire] ${query}`});
        conv.messages.push({role: "assistant", content: d.recall});
        persistConvs();
        showSystemMessage("🧠 " + d.recall);
      }
    } else {
      showSystemMessage("✗ " + (d.error || "Aucun résultat trouvé."));
    }
  } catch(e) {
    showSystemMessage("✗ Erreur réseau : " + e.message);
  }
}
