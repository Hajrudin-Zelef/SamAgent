// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

/* ── CUSTOM SELECT ── */
function buildCustomSelects() {
  document.querySelectorAll('.custom-select').forEach(wrap => {
    const sel = wrap.querySelector('select');
    if (!sel || wrap.querySelector('.cs-trigger')) return;
    // trigger
    const trigger = document.createElement('div');
    trigger.className = 'cs-trigger';
    trigger.innerHTML = `<span>${sel.options[sel.selectedIndex]?.text || ''}</span>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
        <polyline points="6 9 12 15 18 9"/>
      </svg>`;
    // dropdown
    const drop = document.createElement('div');
    drop.className = 'cs-dropdown';
    drop.style.display = 'none';
    const buildOptions = () => {
      drop.innerHTML = '';
      Array.from(sel.options).forEach(opt => {
        const item = document.createElement('div');
        item.className = 'cs-option' + (opt.selected ? ' selected' : '');
        item.textContent = opt.text;
        item.dataset.value = opt.value;
        item.onclick = e => {
          e.stopPropagation();
          sel.value = opt.value;
          sel.dispatchEvent(new Event('change'));
          trigger.querySelector('span').textContent = opt.text;
          drop.querySelectorAll('.cs-option').forEach(o => o.classList.toggle('selected', o.dataset.value === opt.value));
          closeDrop();
        };
        drop.appendChild(item);
      });
    };
    buildOptions();
    const closeDrop = () => { drop.style.display='none'; trigger.classList.remove('open'); };
    trigger.addEventListener('pointerdown', e => {
      e.stopPropagation();
      e.preventDefault();
      const isOpen = drop.style.display === 'block';
      document.querySelectorAll('.cs-dropdown').forEach(d => { d.style.display='none'; });
      document.querySelectorAll('.cs-trigger').forEach(t => t.classList.remove('open'));
      if (!isOpen) {
        buildOptions();
        // Position fixed pour échapper à l'overflow de config-bar
        const rect = trigger.getBoundingClientRect();
        drop.style.position = 'fixed';
        drop.style.left = rect.left + 'px';
        drop.style.minWidth = rect.width + 'px';
        drop.style.zIndex = '9999';
        // Ouvrir vers le haut si pas assez de place en bas
        const spaceBelow = window.innerHeight - rect.bottom;
        const dropH = Math.min(260, drop.scrollHeight || 200);
        if (spaceBelow < dropH + 10) {
          drop.style.bottom = (window.innerHeight - rect.top + 6) + 'px';
          drop.style.top = 'auto';
        } else {
          drop.style.top = (rect.bottom + 6) + 'px';
          drop.style.bottom = 'auto';
        }
        drop.style.display = 'block';
        trigger.classList.add('open');
      }
    });
    drop.addEventListener('pointerdown', e => e.stopPropagation());
    // sync externe (ex: onProviderChange repeuple model-sel)
    const obs = new MutationObserver(() => {
      buildOptions();
      trigger.querySelector('span').textContent = sel.options[sel.selectedIndex]?.text || '';
    });
    obs.observe(sel, { childList: true });
    wrap.appendChild(trigger);
    document.body.appendChild(drop);
  });
  document.addEventListener('pointerdown', () => {
    document.querySelectorAll('.cs-dropdown').forEach(d => d.style.display='none');
    document.querySelectorAll('.cs-trigger').forEach(t => t.classList.remove('open'));
  });
}
document.addEventListener('DOMContentLoaded', () => {
  buildCustomSelects();
  // re-sync après onProviderChange qui peuple model-sel
  const modelSel = document.getElementById('model-sel');
  if (modelSel) {
    const wrap = modelSel.closest('.custom-select');
    const trigger = wrap?.querySelector('.cs-trigger span');
    if (trigger) trigger.textContent = modelSel.options[modelSel.selectedIndex]?.text || '';
  }
});
let conversations = {};
let activeConvId  = null;
let streaming     = false;
let darkMode      = true;
let msgCount      = 0;


// ── MOBILE SIDEBAR ────────────────────────────────────────────
function openSidebar() {
  document.getElementById("sidebar").classList.add("open");
  document.getElementById("sidebar-overlay").classList.add("open");
  document.body.style.overflow = "hidden";
}
function closeSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebar-overlay").classList.remove("open");
  document.body.style.overflow = "";
}
const _origSwitch = switchConv;
switchConv = function(id) {
  _origSwitch(id);
  if (window.innerWidth <= 680) closeSidebar();
};


// ── SESSION CHECK AU CHARGEMENT ────────────────────────────────
(async function checkSession() {
  try {
    const r = await fetch("/api/check_session");
    if (r.ok) {
      const d = await r.json();
      if (d.logged_in) {
        document.getElementById("login-screen").classList.remove("visible");
        document.getElementById("app").style.display = "flex";
        initApp();
        return;
      }
      if (d.need_login) {
        showAuthLoginScreen();
        setTimeout(() => document.getElementById("auth-login-email").focus(), 100);
        return;
      }
    }
    // Pas de session active → vérifier si compte existe
    const ac = await fetch("/api/auth/check");
    const ad = await ac.json();
    if (ad.has_account) {
      showAuthLoginScreen();
      setTimeout(() => document.getElementById("auth-login-email").focus(), 100);
      return;
    }
  } catch(e) {}
  document.getElementById("login-screen").classList.add("visible");
})();

// ── PWA Service Worker ──
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/static/sw.js')
      .then(r => console.log('[SW] registered', r.scope))
      .catch(e => console.warn('[SW] error', e));
  });
}

async function openCompetences() {
  hideInputBar(true);

  const area = document.getElementById('chat-area');
  const res = await fetch('/competences');
  const html = await res.text();
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const styles = doc.head.querySelectorAll('style');
  area.innerHTML = '';
  styles.forEach(s => area.appendChild(s.cloneNode(true)));
  const wrap = document.createElement('div');
  wrap.innerHTML = doc.body.innerHTML;
  area.appendChild(wrap);
  injectBackButton(area);
}

async function openMarexcode() {
  hideInputBar(true);

  const area = document.getElementById('chat-area');
  const res = await fetch('/marexcode');
  const html = await res.text();
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const styles = doc.head.querySelectorAll('style');
  area.innerHTML = '';
  styles.forEach(s => area.appendChild(s.cloneNode(true)));
  const wrap = document.createElement('div');
  wrap.innerHTML = doc.body.innerHTML;
  area.appendChild(wrap);
  injectBackButton(area);
}

async function openDevspace() {
  hideInputBar(true);
  document.getElementById('sidebar').style.display = 'none';

  const area = document.getElementById('chat-area');
  area.innerHTML = '<iframe src="/dev" style="width:100%;height:calc(100% + 24px);border:none;max-width:none;margin-top:-40px;"></iframe>';
  injectBackButton(area);
}

async function openAgentCode() {
  hideInputBar(true);

  const area = document.getElementById('chat-area');
  area.innerHTML = '<iframe src="/agent-code" style="width:100%;height:100%;border:none;"></iframe>';
  injectBackButton(area);
}

function hideInputBar(hide) {
  const bar = document.getElementById('input-bar');
  if (bar) bar.style.display = hide ? 'none' : '';
}

function backToChat() {
  hideInputBar(false);
  document.getElementById('sidebar').style.display = '';
  const area = document.getElementById('chat-area');
  area.innerHTML = '';
  renderChat();
}

function injectBackButton(area) {
  const btn = document.createElement('div');
  btn.innerHTML = '← Retour';
  btn.style.cssText = 'display:inline-flex;width:fit-content;margin:4px 16px;padding:6px 12px;cursor:pointer;color:#fff;background:#161b22;border:1px solid #30363d;border-radius:8px;font-size:13px;';
  btn.onclick = backToChat;
  area.prepend(btn);
}
