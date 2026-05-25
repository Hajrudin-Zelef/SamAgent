// ── THEME ──────────────────────────────────────────────────────
function toggleTheme() {
  darkMode = !darkMode;
  document.body.classList.toggle("light", !darkMode);
  const hl = document.getElementById("hljs-theme");
  hl.href = darkMode
    ? "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github-dark.min.css"
    : "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/github.min.css";
}

// ── THEME PICKER ───────────────────────────────────────────────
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

function buildPalette() {
  const grid = document.getElementById("palette-grid");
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
  r.style.setProperty("--accent",  t.accent);
  r.style.setProperty("--accent2", t.accent2);
  r.style.setProperty("--accent3", t.accent3);
  r.style.setProperty("--teal",    t.teal);
  r.style.setProperty("--teal2",   t.teal2);
  updatePreviewDot();
  document.querySelectorAll(".palette-item").forEach(el => {
    el.classList.toggle("active", el.dataset.id === t.id);
  });
  try { localStorage.setItem("mt_theme", t.id); } catch(e){}
  closePalette();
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
