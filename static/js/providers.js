// ── INIT ───────────────────────────────────────────────────────
function initApp() {
  populateModels();
  loadLocalConvs();
  newConv();
  autoResize();
  buildPalette();
  loadSavedTheme();
}

function populateModels() {
  const psel = document.getElementById("provider-sel").value;
  const msel = document.getElementById("model-sel");
  msel.innerHTML = "";
  const models = PROVIDERS_MODELS[psel]?.models || {};
  Object.entries(models).forEach(([id, label]) => {
    const o = document.createElement("option");
    o.value = id; o.textContent = label; msel.appendChild(o);
  });
}
function onProviderChange() {
  const p = document.getElementById("provider-sel").value;
  document.getElementById("local-url-wrap").style.display = p==="local" ? "flex" : "none";
  populateModels();
}
function onEngineChange() {
  const e = document.getElementById("local-engine").value;
  document.getElementById("local-url").value = e==="ollama" ? "http://localhost:11434" : "http://localhost:1234";
}
async function detectModels() {
  const url = document.getElementById("local-url").value;
  const engine = document.getElementById("local-engine").value;
  const r = await fetch("/api/local/models", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({url, engine})
  });
  const d = await r.json();
  const msel = document.getElementById("model-sel");
  msel.innerHTML = "";
  (d.models && d.models.length ? d.models : []).forEach(m => {
    const o = document.createElement("option"); o.value = m; o.textContent = m; msel.appendChild(o);
  });
  if (!d.models?.length) {
    const o = document.createElement("option"); o.textContent = "Aucun modèle détecté"; msel.appendChild(o);
  }
}

// ── CREDITS ────────────────────────────────────────────────────
async function fetchCredits() {
  const provider = document.getElementById("provider-sel").value;
  document.getElementById("credit-modal").classList.add("open");
  document.getElementById("credit-content").innerHTML = `<p style="color:var(--text2);font-size:.85rem">Chargement…</p>`;
  const r = await fetch("/api/credits", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({provider})
  });
  const d = await r.json();
  let html = "";
  if (d.error) {
    html = `<div class="credit-row"><span class="credit-label" style="color:var(--danger)">${escHtml(d.error)}</span></div>`;
  } else if (d.lines) {
    d.lines.forEach(l => {
      html += `<div class="credit-row"><span class="credit-label">${l.label}</span><span class="credit-val">${l.value}</span></div>`;
    });
  } else {
    html = `<div class="credit-row"><span class="credit-label">${escHtml(d.message||"Non disponible")}</span></div>`;
  }
  document.getElementById("credit-content").innerHTML = html;
}
function closeModal() {
  document.getElementById("credit-modal").classList.remove("open");
}
