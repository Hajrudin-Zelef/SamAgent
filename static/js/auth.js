// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

// ── LOGIN ──────────────────────────────────────────────────────
document.getElementById("pwd-input").addEventListener("keydown", e => {
  if (e.key === "Enter") doLogin();
});
async function doLogin() {
  const pwd = document.getElementById("pwd-input").value;
  const err = document.getElementById("login-err");
  err.textContent = "";
  const r = await fetch("/api/login", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({password:pwd})
  });
  const d = await r.json();
  if (d.ok) {
    const ls = document.getElementById("login-screen");
    ls.style.transition = "opacity 0.3s, transform 0.3s";
    ls.style.opacity = "0"; ls.style.transform = "scale(1.02)";
    setTimeout(async () => {
      ls.classList.remove("visible"); ls.style.display="none";
      // Vérifier si compte lié
      const ar = await fetch("/api/auth/status");
      const ad = await ar.json();
      if (ad.linked && ad.verified) {
        document.getElementById("app").style.display = "flex";
        initApp();
      } else {
        const authScr = document.getElementById("auth-screen");
        authScr.classList.add("visible");
      }
    }, 280);
  } else {
    err.textContent = d.error || "Mot de passe incorrect.";
    document.getElementById("pwd-input").value = "";
    const box = document.querySelector("#vault-form"); box.classList.add("sf-shake"); setTimeout(()=>box.classList.remove("sf-shake"),400);
    
  }
}


// ── EMAIL LOGIN ────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  const inp = document.getElementById("auth-login-password");
  if (inp) inp.addEventListener("keydown", e => { if (e.key === "Enter") doAuthLogin(); });
  const inp2 = document.getElementById("auth-login-email");
  if (inp2) inp2.addEventListener("keydown", e => { if (e.key === "Enter") document.getElementById("auth-login-password").focus(); });
});

function showVaultLogin() {
  document.getElementById("auth-screen").style.display = "none";
  document.getElementById("login-screen").style.display = "flex";
  document.getElementById("login-screen").classList.add("visible");
  document.getElementById("pwd-input").focus();
}
// ── AUTH COMPTE ────────────────────────────────────────────────

function showAuthLoginScreen() {
  const s = document.getElementById("auth-screen");
  s.style.display = "flex";
  s.classList.add("visible");
  document.getElementById("auth-form-register").style.display = "none";
  document.getElementById("auth-form-login").style.display = "block";
  document.getElementById("auth-form-verify").style.display = "none";
  document.getElementById("auth-title").textContent = "Se connecter";
  document.getElementById("auth-badge").textContent = "CONNEXION";
  document.getElementById("auth-err").textContent = "";
}
function showAuthLogin() {
  document.getElementById("auth-form-register").style.display = "none";
  document.getElementById("auth-form-login").style.display = "block";
  document.getElementById("auth-form-verify").style.display = "none";
  document.getElementById("auth-title").textContent = "Se connecter";
  document.getElementById("auth-badge").textContent = "CONNEXION";
  document.getElementById("auth-err").textContent = "";
}
function showAuthRegister() {
  document.getElementById("auth-form-register").style.display = "block";
  document.getElementById("auth-form-login").style.display = "none";
  document.getElementById("auth-form-verify").style.display = "none";
  document.getElementById("auth-title").textContent = "Créer votre compte";
  document.getElementById("auth-badge").textContent = "CRÉATION DE COMPTE";
  document.getElementById("auth-err").textContent = "";
}
async function doRegister() {
  const email = document.getElementById("auth-email").value.trim();
  const pwd   = document.getElementById("auth-password").value;
  const err   = document.getElementById("auth-err");
  err.textContent = "";
  const r = await fetch("/api/auth/register", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({email, password:pwd})
  });
  const d = await r.json();
  if (d.ok) {
    document.getElementById("auth-verify-email").textContent = email;
    document.getElementById("auth-form-register").style.display = "none";
    document.getElementById("auth-form-verify").style.display = "block";
    document.getElementById("auth-title").textContent = "Vérifiez votre email";
    document.getElementById("auth-badge").textContent = "VÉRIFICATION";
    startVerificationPolling();
  } else {
    err.textContent = d.error || "Erreur lors de l'inscription.";
  }
}
async function doAuthLogin() {
  const email = document.getElementById("auth-login-email").value.trim();
  const pwd   = document.getElementById("auth-login-password").value;
  const err   = document.getElementById("auth-err");
  err.textContent = "";
  const r = await fetch("/api/auth/login", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({email, password:pwd})
  });
  const d = await r.json();
  if (d.ok) {
    location.reload();
  } else {
    err.textContent = d.error || "Identifiants incorrects.";
  }
}
function togglePwd(id, btn) {
  const input = document.getElementById(id);
  const isText = input.type === "text";
  input.type = isText ? "password" : "text";
  btn.style.color = isText ? "" : "var(--accent)";
}

function updateStrength(val) {
  const fill  = document.getElementById("strength-fill");
  const label = document.getElementById("strength-label");
  if (!fill || !label) return;
  let score = 0;
  if (val.length >= 6)  score++;
  if (val.length >= 10) score++;
  if (/[A-Z]/.test(val)) score++;
  if (/[0-9]/.test(val)) score++;
  if (/[^A-Za-z0-9]/.test(val)) score++;
  const levels = [
    { w: "0%",   color: "transparent",   text: "" },
    { w: "25%",  color: "#f87171",       text: "FAIBLE" },
    { w: "50%",  color: "#fb923c",       text: "MOYEN" },
    { w: "75%",  color: "#facc15",       text: "BIEN" },
    { w: "90%",  color: "#76b900",       text: "FORT" },
    { w: "100%", color: "#8fd400",       text: "EXCELLENT" },
  ];
  const lvl = levels[Math.min(score, 5)];
  fill.style.width      = lvl.w;
  fill.style.background = lvl.color;
  label.textContent     = lvl.text;
  label.style.color     = lvl.color;
}

let _verifPollTimer = null;
function startVerificationPolling() {
  if (_verifPollTimer) return;
  _verifPollTimer = setInterval(async () => {
    const r = await fetch("/api/auth/status");
    const d = await r.json();
    if (d.verified) {
      clearInterval(_verifPollTimer);
      _verifPollTimer = null;
      location.reload();
    }
  }, 3000);
}

async function checkVerification() {
  const err = document.getElementById("auth-err");
  const r = await fetch("/api/auth/status");
  const d = await r.json();
  if (d.verified) {
    // Succès : afficher message + countdown vers Gmail
    err.style.color = "#76b900";
    err.textContent = "✅ Email vérifié ! Redirection vers Gmail dans 5 secondes...";
    let count = 5;
    const timer = setInterval(() => {
      count--;
      if (count <= 0) {
        clearInterval(timer);
        window.location.href = "https://mail.google.com";
      } else {
        err.textContent = "✅ Email vérifié ! Redirection vers Gmail dans " + count + " secondes...";
      }
    }, 1000);
  } else {
    err.style.color = "";
    err.textContent = "Email pas encore vérifié. Vérifiez votre boîte mail.";
  }
}
async function doLogout() {
  await fetch("/api/logout", {method:"POST"});
  location.reload();
}

// shake animation
const shakeStyle = document.createElement("style");
shakeStyle.textContent = "@keyframes shake{0%,100%{transform:translateX(0)}20%{transform:translateX(-8px)}40%{transform:translateX(8px)}60%{transform:translateX(-5px)}80%{transform:translateX(5px)}}";
document.head.appendChild(shakeStyle);


// ── SAM COMMANDS ──────────────────────────────────────────────

let lastAssistantMessage = "";

function showSystemMessage(html) {
  const area = document.getElementById("chat-area");
  const div = document.createElement("div");
  div.className = "msg system-msg";
  div.style.cssText = "background:var(--surface2);border:1px solid var(--accent);border-radius:8px;padding:12px 16px;margin:8px 0;font-size:.85rem;color:var(--text2);";
  div.innerHTML = html;
  area.appendChild(div);
  area.scrollTop = area.scrollHeight;
}

async function samHandleCommand(text) {
  const parts = text.trim().split(/\s+/);
  const cmd   = parts[0].toLowerCase();

  // /skill → liste
  if (cmd === "/skill" && parts.length === 1) {
    const r = await fetch("/api/sam/skills");
    const d = await r.json();
    let html = "<b>Skills disponibles</b><br><br>";
    d.skills.forEach(s => {
      const active = d.active && d.active.nom === s.nom ? " ✓" : "";
      html += `<span style="cursor:pointer;color:var(--accent)" onclick="samActivateSkill('${s.nom}')">/skill ${s.nom}</span>${active} — ${s.description}<br>`;
    });
    if (d.active) html += `<br><span style="color:var(--accent)">Actif : ${d.active.nom}</span> — <span style="cursor:pointer;color:var(--text3)" onclick="samDeactivateSkill()">désactiver</span>`;
    showSystemMessage(html);
    return true;
  }

  // /skill <nom> → activer
  if (cmd === "/skill" && parts.length === 2) {
    await samActivateSkill(parts[1]);
    return true;
  }

  // /load <type> <nom> → charger contexte one-shot
  if (cmd === "/load" && parts.length >= 3) {
    const r = await fetch("/api/sam/load", {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({type: parts[1], nom: parts[2]})
    });
    const d = await r.json();
    if (d.ok) showSystemMessage(`✓ Contexte chargé : <b>${parts[1]}/${parts[2]}</b> (${d.size} chars) — sera injecté au prochain message.`);
    else      showSystemMessage(`✗ Erreur : ${d.error}`);
    return true;
  }

  // /save <type> <nom> → sauvegarder dernière réponse
  if (cmd === "/save" && parts.length >= 3) {
    if (!lastAssistantMessage) {
      showSystemMessage("✗ Aucune réponse assistant à sauvegarder.");
      return true;
    }
    const r = await fetch("/api/sam/save", {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify({type: parts[1], nom: parts[2], content: lastAssistantMessage})
    });
    const d = await r.json();
    if (d.ok) showSystemMessage(`✓ Sauvegardé dans <b>${d.path}</b>`);
    else      showSystemMessage(`✗ Erreur : ${d.error}`);
    return true;
  }

  // /ctx → état session
  if (cmd === "/ctx") {
    const r = await fetch("/api/sam/ctx");
    const d = await r.json();
    let html = "<b>Contexte SAM actuel</b><br><br>";
    html += `Skill actif : <b>${d.skill ? d.skill.nom : "aucun"}</b><br>`;
    if (d.contexts.length === 0) {
      html += "Contextes one-shot : aucun";
    } else {
      html += "Contextes one-shot :<br>";
      d.contexts.forEach(c => {
        html += `&nbsp;&nbsp;• ${c.type}/${c.nom} — ${c.consumed ? "consommé" : "<span style=\"color:var(--accent)\">en attente</span>"}<br>`;
      });
    }
    showSystemMessage(html);
    return true;
  }

  // /recall → recherche cross-session
  if (cmd === "/recall") {
    const query = parts.slice(1).join(" ");
    if (!query) {
      showSystemMessage("Utilisation : <b>/recall</b> <i>votre question sur les conversations passées</i>");
      return true;
    }
    _recallMemory(query);
    return true;
  }

  return false; // pas une commande SAM
}

async function samActivateSkill(nom) {
  const r = await fetch("/api/sam/skill/activate", {
    method: "POST", headers: {"Content-Type":"application/json"},
    body: JSON.stringify({nom})
  });
  const d = await r.json();
  if (d.ok) showSystemMessage(`✓ Skill activé : <b>${nom}</b>`);
  else      showSystemMessage(`✗ Erreur : ${d.error}`);
}

async function samDeactivateSkill() {
  await fetch("/api/sam/skill", {method: "DELETE"});
  showSystemMessage("✓ Skill désactivé.");
}

// ── FIN SAM COMMANDS ───────────────────────────────────────────
