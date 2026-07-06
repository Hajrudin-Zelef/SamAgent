// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

function toggleTheme() {
  darkMode = !darkMode;
  try { localStorage.setItem("sam_darkmode", darkMode ? "1" : "0"); } catch(e) {}
  document.body.classList.toggle("light", !darkMode);
  const cd = document.getElementById("config-dropdown");
  if (cd) cd.classList.toggle("dark", darkMode);
  const hl = document.getElementById("hljs-theme");
  hl.href = darkMode
    ? "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github-dark.min.css"
    : "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github.min.css";
  applyTheme(activeTheme);
  // Sync theme to iframes (Agent Code, etc.)
  document.querySelectorAll('iframe').forEach(iframe => {
    try { iframe.contentWindow.postMessage({type:'theme',dark:darkMode}, '*'); } catch(e) {}
  });
}

const THEMES = [
  { id:"violet", name:"Violet",   accent:"#7c6af7", accent2:"#a78bfa", accent3:"#c4b5fd", teal:"#2dd4bf", teal2:"#5eead4", swatch:"#7c6af7" },
  { id:"rouge",  name:"Rouge",    accent:"#f43f5e", accent2:"#fb7185", accent3:"#fda4af", teal:"#f43f5e", teal2:"#fb7185", swatch:"#f43f5e" },
  { id:"bleu",   name:"Bleu",     accent:"#3b82f6", accent2:"#60a5fa", accent3:"#93c5fd", teal:"#06b6d4", teal2:"#22d3ee", swatch:"#3b82f6" },
  { id:"vert",   name:"Vert",     accent:"#10b981", accent2:"#34d399", accent3:"#6ee7b7", teal:"#10b981", teal2:"#34d399", swatch:"#10b981" },
  { id:"vertpur",name:"Vert pur", accent:"#22c55e", accent2:"#4ade80", accent3:"#86efac", teal:"#22c55e", teal2:"#4ade80", swatch:"#22c55e" },
  { id:"orange", name:"Orange",   accent:"#f97316", accent2:"#fb923c", accent3:"#fdba74", teal:"#f59e0b", teal2:"#fbbf24", swatch:"#f97316" },
  { id:"rose",   name:"Rose",     accent:"#ec4899", accent2:"#f472b6", accent3:"#f9a8d4", teal:"#ec4899", teal2:"#f472b6", swatch:"#ec4899" },
  { id:"gris",   name:"Gris",     accent:"#94a3b8", accent2:"#b0bec5", accent3:"#cfd8dc", teal:"#94a3b8", teal2:"#b0bec5", swatch:"#94a3b8" },
];
let activeTheme = THEMES[0];

function hexToRgb(hex) {
  const v = parseInt(hex.slice(1), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

function buildPalette() {
  const grid = document.getElementById("palette-grid");
  if (!grid) return;
  grid.innerHTML = "";
  THEMES.forEach(t => {
    const div = document.createElement("div");
    div.className = "palette-item" + (t.id===activeTheme.id?" active":"");
    div.dataset.id = t.id;
    div.onclick = () => applyTheme(t);
    div.innerHTML = `<span class="palette-swatch" style="background:${t.swatch};box-shadow:0 0 8px ${t.swatch}55"></span>${t.name}`;
    grid.appendChild(div);
  });
  updatePreviewDot();
}

function applyTheme(t) {
  activeTheme = t;
  const r = document.documentElement;
  const [ar, ag, ab] = hexToRgb(t.accent);
  const [tr, tg, tb] = hexToRgb(t.teal);
  const isLight = document.body.classList.contains("light");

  r.style.setProperty("--accent",    t.accent);
  r.style.setProperty("--accent2",   t.accent2);
  r.style.setProperty("--accent3",   t.accent3);
  r.style.setProperty("--teal",      t.teal);
  r.style.setProperty("--teal2",     t.teal2);
  r.style.setProperty("--accent-rgb", `${ar},${ag},${ab}`);
  r.style.setProperty("--teal-rgb",   `${tr},${tg},${tb}`);

  if (isLight) {
    r.style.setProperty("--border",  "rgba(0,0,0,0.07)");
    r.style.setProperty("--border2", "rgba(0,0,0,0.12)");
    r.style.setProperty("--border3", "rgba(0,0,0,0.20)");
    r.style.setProperty("--user-glow", `rgba(${ar},${ag},${ab},0.08)`);
    r.style.setProperty("--ai-glow",   `rgba(${ar},${ag},${ab},0.05)`);
  } else {
    r.style.setProperty("--border",  `rgba(${ar},${ag},${ab},0.10)`);
    r.style.setProperty("--border2", `rgba(${ar},${ag},${ab},0.20)`);
    r.style.setProperty("--border3", `rgba(${ar},${ag},${ab},0.35)`);
    r.style.setProperty("--user-glow", `rgba(${ar},${ag},${ab},0.18)`);
    r.style.setProperty("--ai-glow",   `rgba(${ar},${ag},${ab},0.09)`);
  }
  r.style.setProperty("--glow-accent", `0 0 20px rgba(${ar},${ag},${ab},0.6), 0 0 80px rgba(${ar},${ag},${ab},0.25)`);
  r.style.setProperty("--glow-teal",   `0 0 20px rgba(${tr},${tg},${tb},0.5), 0 0 80px rgba(${tr},${tg},${tb},0.2)`);
  r.style.setProperty("--scanline", `repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(${ar},${ag},${ab},0.015) 2px,rgba(${ar},${ag},${ab},0.015) 4px)`);

  updatePreviewDot();
  document.querySelectorAll(".palette-item").forEach(el => {
    el.classList.toggle("active", el.dataset.id === t.id);
  });
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = t.accent;
  try { localStorage.setItem("mt_theme", t.id); } catch(e){}
  if (typeof closePalette === "function") closePalette();
}

function updatePreviewDot() {
  const dot = document.getElementById("accent-preview");
  if (dot) { dot.style.background = activeTheme.accent; dot.style.boxShadow = "0 0 6px " + activeTheme.accent; }
}

function togglePalette(e) {
  e.stopPropagation();
  document.getElementById("theme-palette").classList.toggle("open");
}

function closePalette() {
  document.getElementById("theme-palette").classList.remove("open");
}

document.addEventListener("click", e => {
  const wrap = document.getElementById("theme-picker-wrap");
  if (wrap && !wrap.contains(e.target)) closePalette();
});

function loadSavedTheme() {
  try {
    const saved = localStorage.getItem("mt_theme");
    if (saved) { const t = THEMES.find(x => x.id===saved); if (t) { activeTheme=t; applyTheme(t); } }
  } catch(e){}
}
