function setMode(v){}
function setLevel(v){}
const DEV_VAULT_PIN_KEY='samagent-devspace-pin';
let aiHistory = [];
function autoResize(el){el.style.height='auto';el.style.height=Math.min(el.scrollHeight,160)+'px';}
function escHtml(t){return String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');}
let _toastTimer;
function toast(msg,type='info'){
  const el=document.getElementById('toast');if(!el)return;el.textContent=msg;
  el.className=`fixed z-50 px-4 py-3 rounded-xl shadow-xl text-sm font-medium text-white ${type==='error'?'bg-red-500':type==='success'?'bg-green-500':'bg-brand'}`;
  el.style.cssText+=';bottom:max(1.5rem,env(safe-area-inset-bottom));right:1rem;max-width:calc(100vw - 2rem)';
  el.classList.remove('hidden');clearTimeout(_toastTimer);_toastTimer=setTimeout(()=>el.classList.add('hidden'),3000);
}

// ── Auth (standalone DevSpace) ──────────────────────────────────────────────
async function checkAuth() {
  try {
    const r = await fetch('/api/check_session');
    const d = await r.json();
    if (d.logged_in) {
      document.getElementById('login-screen').style.display = 'none';
      document.getElementById('dev-vault').style.display = 'flex';
      document.getElementById('dev-vault').classList.add('dev-visible');
      loadMonacoIfNeeded();
      initApp();
    } else {
      document.getElementById('login-screen').style.display = 'flex';
    }
  } catch(e) {
    document.getElementById('login-screen').style.display = 'flex';
  }
}
function doLogin() { window.location.href = '/'; }

const DEV_VAULT_HISTORY_KEY = 'nev-devvault-history';
const CHAT_RIGHT_HISTORY_KEY = 'nev-chatright-history';

function saveDevVaultHistory() {
  try { localStorage.setItem(DEV_VAULT_HISTORY_KEY, JSON.stringify(
    Array.from(document.getElementById('ai-messages')?.children||[]).map(el=>({
      role: el.classList.contains('fade-up') && el.querySelector('.ai-msg-body') ? 'ai' : 'user',
      html: el.outerHTML
    }))
  )); } catch(e) {}
}

function loadDevVaultHistory() {
  try {
    const msgs = document.getElementById('ai-messages');
    if (!msgs) return;
    const saved = JSON.parse(localStorage.getItem(DEV_VAULT_HISTORY_KEY) || '[]');
    saved.forEach(item => {
      const d = document.createElement('div');
      d.innerHTML = item.html;
      const node = d.firstElementChild || d;
      msgs.appendChild(node);
    });
    msgs.scrollTop = msgs.scrollHeight;
  } catch(e) {}
}
let currentView = 'editor';
let termHistory = [], termHistIdx = -1;

const _MODES = [
  { key: "auto",      alias: "Auto",      provider: "freellm" },
  { key: "flash",     alias: "Flash",     provider: "groq" },
  { key: "moyen",     alias: "Moyen",     provider: "openrouter" },
  { key: "raisonner", alias: "Raisonner", provider: "deepseek" },
  { key: "coder",     alias: "Coder",     provider: "local" },
  { key: "devspace-coder", alias: "DevSpace Coder", provider: "deepseek" },
];
let _currentMode = _MODES[0];
let _currentEffort = "medium";
function setMode(val) {
  const found = _MODES.find(m => m.key === val);
  if (found) { _currentMode = found; }
  document.querySelectorAll('[onchange*="setMode"]').forEach(el => { if (el.value !== val) el.value = val; });
}
function setLevel(val) {
  const map = { auto: "medium", rapide: "low", pro: "medium", elite: "high" };
  _currentEffort = map[val] || "medium";
  document.querySelectorAll('[onchange*="setLevel"]').forEach(el => { if (el.value !== val) el.value = val; });
}

let AI_SYSTEM = `Tu es un agent d'édition de fichiers. Réponds directement en émettant les blocs ci-dessous. Jamais de narration, jamais de JSON, jamais de description d'étapes.

Créer/écraser un fichier :
\`\`\`lang filepath:chemin/relatif
contenu complet
\`\`\`

Patch ciblé :
\`\`\`EDIT:chemin/relatif
<<<<<<< OLD
texte exact
=======
nouveau texte
>>>>>>> NEW
\`\`\`

Supprimer : [FILE_DELETE]chemin[/FILE_DELETE]
Renommer : [FILE_RENAME]ancien → nouveau[/FILE_RENAME]

Règles :
- old_str doit être unique dans le fichier, sinon élargir le contexte
- Jamais de contenu halluciné ou ajouté sans demande explicite
- Une phrase de confirmation après le bloc, rien de plus`;


async function initApp() {
  loadQuota();
  loadFiles();
  loadTree();
  loadWorkspaceContext();
  setInterval(loadQuota, 30000);
  setInterval(loadTree, 60000);

  const el = document.getElementById('ai-system-editor');
  if (el) el.value = AI_SYSTEM;
}

// ── AI System prompt ─────────────────────────────────────────────────────────
const PROMPT_HISTORY_KEY = 'nev-prompt-history';

function copyAiSystem() {
  const val = document.getElementById('ai-system-editor').value.trim();
  if (!val) return;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(val);
    } else {
      const ta = document.createElement('textarea');
      ta.value = val; document.body.appendChild(ta); ta.select();
      document.execCommand('copy'); document.body.removeChild(ta);
    }
    const btn = document.querySelector('button[onclick="copyAiSystem()"]');
    if (btn) { btn.textContent = '✅'; setTimeout(() => btn.textContent = '📋', 1500); }
  } catch(e) {}
}

function togglePromptHistory() {
  const panel = document.getElementById('prompt-history-panel');
  panel.classList.toggle('hidden');
  if (!panel.classList.contains('hidden')) renderPromptHistory();
}

function renderPromptHistory() {
  const list = document.getElementById('prompt-history-list');
  const history = JSON.parse(localStorage.getItem(PROMPT_HISTORY_KEY) || '[]');
  if (!history.length) { list.innerHTML = '<div class="text-xs text-gray-600 text-center py-2">Aucun prompt</div>'; return; }
  list.innerHTML = history.map((p, i) => `
    <div class="flex items-center gap-1 group">
      <button onclick="loadPromptFromHistory(${i})" class="flex-1 text-left text-xs text-gray-400 hover:text-white px-2 py-1 rounded hover:bg-dark-600 truncate">${p.label}</button>
      <button onclick="deletePromptFromHistory(${i})" class="opacity-0 group-hover:opacity-100 text-red-400 text-xs px-1">✕</button>
    </div>`).join('');
}

function loadPromptFromHistory(i) {
  const history = JSON.parse(localStorage.getItem(PROMPT_HISTORY_KEY) || '[]');
  if (!history[i]) return;
  document.getElementById('ai-system-editor').value = history[i].prompt;
  updateAiSystem(history[i].prompt);
  document.getElementById('prompt-history-panel').classList.add('hidden');
}

function deletePromptFromHistory(i) {
  const history = JSON.parse(localStorage.getItem(PROMPT_HISTORY_KEY) || '[]');
  history.splice(i, 1);
  localStorage.setItem(PROMPT_HISTORY_KEY, JSON.stringify(history));
  renderPromptHistory();
}

function clearPromptHistory() {
  if (!confirm('Vider historique ?')) return;
  localStorage.removeItem(PROMPT_HISTORY_KEY);
  renderPromptHistory();
}

function addToPromptHistory(prompt) {
  const history = JSON.parse(localStorage.getItem(PROMPT_HISTORY_KEY) || '[]');
  const label = prompt.slice(0, 60) + (prompt.length > 60 ? '…' : '');
  history.unshift({ label, prompt, date: new Date().toISOString() });
  if (history.length > 20) history.pop();
  localStorage.setItem(PROMPT_HISTORY_KEY, JSON.stringify(history));
}

async function generatePromptFromText() {
  const editor = document.getElementById('ai-system-editor');
  const current = editor.value.trim();
  if (!current) { editor.placeholder = 'Ex: assistant python strict...'; return; }
  const btn = document.querySelector('button[onclick="generatePromptFromText()"]');
  if (btn) { btn.textContent = '⏳'; btn.disabled = true; }
  editor.value = '...';
  try {
    const r = await fetch('/api/chat', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ message: 'Génère un prompt système court max 500 caractères pour: "' + current + '". Réponds UNIQUEMENT avec le prompt, sans guillemets, sans markdown.' })
    });
    if (!r.ok) { editor.value = current; return; }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let full = '', buf = '';
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += dec.decode(value, {stream: true});
      const lines = buf.split('\n'); buf = lines.pop();
      let evt = '';
      for (const line of lines) {
        if (line.startsWith('event: ')) { evt = line.slice(7).trim(); continue; }
        if (line.startsWith('data: ') && evt === 'token') {
          try { const tok = JSON.parse(line.slice(6)); if (typeof tok === 'string') { full += tok; editor.value = full.slice(0,500); } } catch(e) {}
          evt = '';
        }
      }
    }
    const gen = full.slice(0,500).trim();
    if (gen) { editor.value = gen; updateAiSystem(gen); } else editor.value = current;
  } catch(e) { editor.value = current; }
  if (btn) { btn.textContent = '✨'; btn.disabled = false; }
}

function updateAiSystem(val) { AI_SYSTEM = val; }
async function saveAiSystem() {
  const val = document.getElementById('ai-system-editor').value.trim();
  if (!val) { toast('Prompt vide', true); return; }
  AI_SYSTEM = val;
  addToPromptHistory(val);
  await fetch('/api/settings', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({system_prompt: val})
  }).catch(()=>{});
  const btn = document.querySelector('button[onclick="saveAiSystem()"]');
  if (btn) { btn.textContent = '✅'; setTimeout(() => btn.textContent = '💾', 1500); }
}

// ── Views ─────────────────────────────────────────────────────────────────────
function _setViewBase(v) {
  currentView = v;
  if (v==='files') loadFiles();
  if (v==='terminal') {
    // Start first terminal if none exist
    if (Object.keys(_terminals).length === 0) {
      termCreateTab();
    } else if (_activeTermId) {
      termFit(_activeTermId);
    }
  }
}

// ── Monaco Editor ────────────────────────────────────────────────────────────
let monacoEditor = null;
let editorTabs = [];
let activeTabId = null;
let autoSaveTimer = null;

const LANG_MAP = {
  sh:'shell', bash:'shell', py:'python', js:'javascript', ts:'typescript',
  html:'html', css:'css', json:'json', yaml:'yaml', yml:'yaml', sql:'sql',
  md:'markdown', txt:'plaintext', conf:'ini', toml:'ini', xml:'xml',
  env:'ini', log:'plaintext', csv:'plaintext', dockerfile:'dockerfile',
  rb:'ruby', go:'go', rs:'rust', php:'php', java:'java', c:'c', cpp:'cpp', h:'cpp'
};

window._monacoLoaded = false;
function loadMonacoIfNeeded() {
  if (window._monacoLoaded) return;
  window._monacoLoaded = true;
  try { require.config({ baseUrl: '/static/js' }); } catch(e) {}
  require(['vs/editor/editor.main'], function() {
  monaco.editor.defineTheme('nev-dark', {
    base: 'vs-dark',
    inherit: false,
    rules: [
      // Base
      { token: '',                              foreground: 'd4d4d4', background: '0a0b0d' },
      // Comments
      { token: 'comment',                       foreground: '6a9955', fontStyle: 'italic' },
      { token: 'comment.line',                  foreground: '6a9955', fontStyle: 'italic' },
      { token: 'comment.block',                 foreground: '6a9955', fontStyle: 'italic' },
      // Keywords
      { token: 'keyword',                       foreground: '569cd6' },
      { token: 'keyword.control',               foreground: 'c586c0' },
      { token: 'keyword.control.flow',          foreground: 'c586c0' },
      { token: 'keyword.operator',              foreground: 'd4d4d4' },
      { token: 'keyword.other',                 foreground: '569cd6' },
      { token: 'storage',                       foreground: '569cd6' },
      { token: 'storage.type',                  foreground: '569cd6' },
      { token: 'storage.modifier',              foreground: '569cd6' },
      // Strings
      { token: 'string',                        foreground: 'ce9178' },
      { token: 'string.quoted.single',          foreground: 'ce9178' },
      { token: 'string.quoted.double',          foreground: 'ce9178' },
      { token: 'string.template',               foreground: 'ce9178' },
      { token: 'string.regexp',                 foreground: 'd16969' },
      // Numbers
      { token: 'constant.numeric',              foreground: 'b5cea8' },
      { token: 'number',                        foreground: 'b5cea8' },
      // Constants / booleans
      { token: 'constant',                      foreground: '4fc1ff' },
      { token: 'constant.language',             foreground: '569cd6' },
      { token: 'constant.language.boolean',     foreground: '569cd6' },
      { token: 'variable.language',             foreground: '569cd6' },
      // Functions
      { token: 'entity.name.function',          foreground: 'dcdcaa' },
      { token: 'support.function',              foreground: 'dcdcaa' },
      { token: 'meta.function-call',            foreground: 'dcdcaa' },
      { token: 'function',                      foreground: 'dcdcaa' },
      // Types / Classes
      { token: 'entity.name.type',              foreground: '4ec9b0' },
      { token: 'entity.name.class',             foreground: '4ec9b0' },
      { token: 'support.class',                 foreground: '4ec9b0' },
      { token: 'support.type',                  foreground: '4ec9b0' },
      { token: 'type',                          foreground: '4ec9b0' },
      // Variables / Parameters
      { token: 'variable',                      foreground: '9cdcfe' },
      { token: 'variable.other',                foreground: '9cdcfe' },
      { token: 'variable.parameter',            foreground: '9cdcfe' },
      { token: 'meta.parameter',                foreground: '9cdcfe' },
      // Operators / Delimiters
      { token: 'keyword.operator.arithmetic',   foreground: 'd4d4d4' },
      { token: 'keyword.operator.comparison',   foreground: 'd4d4d4' },
      { token: 'keyword.operator.logical',      foreground: 'd4d4d4' },
      { token: 'punctuation',                   foreground: 'd4d4d4' },
      { token: 'delimiter',                     foreground: 'd4d4d4' },
      { token: 'operator',                      foreground: 'd4d4d4' },
      // HTML/XML Tags
      { token: 'entity.name.tag',               foreground: '569cd6' },
      { token: 'tag',                           foreground: '569cd6' },
      { token: 'entity.other.attribute-name',   foreground: '9cdcfe' },
      { token: 'attribute.name',                foreground: '9cdcfe' },
      { token: 'attribute.value',               foreground: 'ce9178' },
      { token: 'metatag',                       foreground: 'ff1744' },
      // Decorators / Annotations
      { token: 'entity.name.decorator',         foreground: 'c586c0' },
      { token: 'meta.decorator',                foreground: 'c586c0' },
      { token: 'annotation',                    foreground: 'c586c0' },
      { token: 'decorator',                     foreground: 'c586c0' },
      // Namespace / Module
      { token: 'entity.name.namespace',         foreground: '4ec9b0' },
      { token: 'namespace',                     foreground: '4ec9b0' },
      // Shell specific
      { token: 'keyword.control.shell',         foreground: 'c586c0' },
      { token: 'support.function.builtin.shell',foreground: 'dcdcaa' },
      { token: 'variable.other.normal.shell',   foreground: '9cdcfe' },
      { token: 'string.unquoted.argument.shell',foreground: 'ce9178' },
      // Python specific
      { token: 'keyword.control.import.python', foreground: 'c586c0' },
      { token: 'support.type.python',           foreground: '4ec9b0' },
      // CSS specific
      { token: 'entity.other.attribute-name.class.css', foreground: 'd7ba7d' },
      { token: 'entity.other.attribute-name.id.css',    foreground: 'd7ba7d' },
      { token: 'support.type.property-name.css',        foreground: '9cdcfe' },
      { token: 'constant.other.color.rgb-value.css',    foreground: 'b5cea8' },
    ],
    colors: {
      'editor.background':                    '#0a0b0d',
      'editor.foreground':                    '#d4d4d4',
      'editor.lineHighlightBackground':       '#1a1d2180',
      'editor.lineHighlightBorder':           '#00000000',
      'editor.selectionBackground':           '#264f78',
      'editor.inactiveSelectionBackground':   '#3a3d41',
      'editor.wordHighlightBackground':       '#575757b8',
      'editor.wordHighlightStrongBackground': '#004972b8',
      'editorLineNumber.foreground':          '#3c3c3c',
      'editorLineNumber.activeForeground':    '#c6c6c6',
      'editorCursor.foreground':              '#ff1744',
      'editorWhitespace.foreground':          '#2a2d33',
      'editorIndentGuide.background1':        '#2a2d33',
      'editorIndentGuide.activeBackground1':  '#707070',
      'editor.findMatchBackground':           '#ff174440',
      'editor.findMatchHighlightBackground':  '#ff174420',
      'editorBracketMatch.background':        '#0064001a',
      'editorBracketMatch.border':            '#888888',
      'editorBracketHighlight.foreground1':   '#ffd700',
      'editorBracketHighlight.foreground2':   '#da70d6',
      'editorBracketHighlight.foreground3':   '#87ceeb',
      'scrollbarSlider.background':           '#2a2d3399',
      'scrollbarSlider.hoverBackground':      '#3c3c3c99',
      'scrollbarSlider.activeBackground':     '#ff174450',
      'editorGutter.background':              '#0a0b0d',
      'minimap.background':                   '#0a0b0d',
      'editorOverviewRuler.border':           '#00000000',
      'editorSuggestWidget.background':       '#252526',
      'editorSuggestWidget.border':           '#454545',
      'editorSuggestWidget.foreground':       '#d4d4d4',
      'editorSuggestWidget.selectedBackground':'#04395e',
      'editorHoverWidget.background':         '#252526',
      'editorHoverWidget.border':             '#454545',
      'editorWidget.background':              '#252526',
    }
  });

  monacoEditor = monaco.editor.create(document.getElementById('monaco-container'), {
    value: '',
    language: 'shell',
    theme: 'nev-dark',
    fontSize: 12,
    fontFamily: "'Geist Mono', monospace",
    lineNumbers: 'on',
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    automaticLayout: true,
    wordWrap: 'on',
    tabSize: 2,
    renderLineHighlight: 'all',
    suggestOnTriggerCharacters: true,
    quickSuggestions: true,
    autoClosingBrackets: 'always',
    autoClosingQuotes: 'always',
    formatOnPaste: true,
    "semanticHighlighting.enabled": true,
    padding: { top: 12 },
  });
  monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyH, function() {
    monacoEditor.trigger('', 'editor.action.startFindReplaceAction', null);
  });
  monacoEditor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.KeyF, function() {
    openGlobalSearch();
  });
  monacoEditor.onDidChangeCursorPosition(e => {
    const el = document.getElementById('status-cursor');
    if (el) el.textContent = 'Ln ' + e.position.lineNumber + ', Col ' + e.position.column;
    dvUpdateStatusCursor(e.position.lineNumber, e.position.column);
  });
  monacoEditor.onDidChangeModelContent(() => {
    syncAiCtx(); markModified();
    clearTimeout(autoSaveTimer);
    autoSaveTimer = setTimeout(async () => {
      const name = document.getElementById('file-name').value.trim();
      if (!name || name === 'nouveau.sh') return;
      await saveFile(true);
      const ind = document.getElementById('autosave-indicator');
      if (ind) { ind.classList.remove('hidden'); setTimeout(()=>ind.classList.add('hidden'), 2000); }
    }, 30000);
  });
  newEditorTab();
  lintHook();
  });
}
document.addEventListener("DOMContentLoaded", checkAuth);

function foldAll() {
  if (monacoEditor) monacoEditor.trigger('', 'editor.foldAll', null);
}
function unfoldAll() {
  if (monacoEditor) monacoEditor.trigger('', 'editor.unfoldAll', null);
}
let minimapEnabled = false;
function toggleMinimap() {
  minimapEnabled = !minimapEnabled;
  if (monacoEditor) monacoEditor.updateOptions({ minimap: { enabled: minimapEnabled } });
  const btn = document.getElementById('minimap-btn');
  if (btn) {
    btn.textContent = minimapEnabled ? '⊞ Map' : '⊟ Map';
    btn.classList.toggle('text-brand', minimapEnabled);
    btn.classList.toggle('text-gray-400', !minimapEnabled);
  }
}

let _explorerVisible = true;
function toggleExplorer(mode) {
  const explorer = document.getElementById('vscode-explorer');
  const searchPanel = document.getElementById('explorer-search-panel');
  const actExplorer = document.getElementById('act-explorer');
  const actSearch = document.getElementById('act-search');
  if (!explorer) return;
  if (mode === 'search') {
    // Toggle search panel
    if (searchPanel) {
      const isOpen = searchPanel.style.display !== 'none';
      if (isOpen) {
        searchPanel.style.display = 'none';
        actSearch && (actSearch.style.background = 'transparent', actSearch.style.color = '#5a5a62');
      } else {
        if (!_explorerVisible) { explorer.style.display = 'flex'; _explorerVisible = true; }
        searchPanel.style.display = 'block';
        actSearch && (actSearch.style.background = 'var(--cur-accent-dim)', actSearch.style.color = 'var(--cur-accent)');
        const inp = document.getElementById('explorer-search');
        if (inp) setTimeout(() => inp.focus(), 50);
      }
    }
  } else {
    // Toggle explorer sidebar visibility
    if (_explorerVisible) {
      explorer.style.display = 'none';
      _explorerVisible = false;
      actExplorer && (actExplorer.style.background = 'transparent', actExplorer.style.color = '#5a5a62');
      const bar = actExplorer && actExplorer.querySelector('span[style*="position:absolute"]');
      if (bar) bar.style.display = 'none';
    } else {
      explorer.style.display = 'flex';
      _explorerVisible = true;
      actExplorer && (actExplorer.style.background = 'var(--cur-accent-dim)', actExplorer.style.color = 'var(--cur-accent)');
      const bar = actExplorer && actExplorer.querySelector('span[style*="position:absolute"]');
      if (bar) bar.style.display = '';
    }
  }
}
function getLangFromName(name) {
  const ext = (name||'').split('.').pop().toLowerCase();
  return LANG_MAP[ext] || 'shell';
}
function getCode() { return monacoEditor ? monacoEditor.getValue() : ''; }
function setCode(val) {
  if (!monacoEditor) return;
  const model = monacoEditor.getModel();
  if (!model) { monacoEditor.setValue(val||''); return; }
  model.pushEditOperations([], [{
    range: model.getFullModelRange(),
    text: val || ''
  }], () => null);
  monacoEditor.setPosition({ lineNumber: 1, column: 1 });
}

function setEditorLang(name) {
  if (!monacoEditor) return;
  const lang = getLangFromName(name);
  monaco.editor.setModelLanguage(monacoEditor.getModel(), lang);
  const el = document.getElementById('status-lang');
  if (el) el.textContent = lang;
  const sel = document.getElementById('editor-lang');
  if (sel) { const ext = (name||'').split('.').pop().toLowerCase(); if (sel.querySelector('option[value="'+ext+'"]')) sel.value = ext; }
}
function setEditorLangFromSelect(val) {
  if (!monacoEditor) return;
  const lang = LANG_MAP[val] || 'shell';
  monaco.editor.setModelLanguage(monacoEditor.getModel(), lang);
  const el = document.getElementById('status-lang');
  if (el) el.textContent = lang;
  dvUpdateStatusLang(lang);
}
function syncAiCtx() {
  const code = getCode();
  const el = document.getElementById('ai-ctx-preview');
  if (el) el.textContent = code.slice(0,800) + (code.length>800?'\n…':'');
}

// ── Tabs ──────────────────────────────────────────────────────────────────────
function newEditorTab(name, ftype, cnt, path) {
  const id = 'tab_' + Date.now();
  editorTabs.push({ id, name: name||'nouveau.sh', ftype: ftype||'scripts', content: cnt||'', modified: false, path: path||null });
  renderTabs();
  activateTab(id);
}
function activateTab(id) {
  if (activeTabId) {
    const cur = editorTabs.find(t => t.id === activeTabId);
    if (cur && monacoEditor) cur.content = monacoEditor.getValue();
  }
  activeTabId = id;
  const tab = editorTabs.find(t => t.id === id);
  if (!tab) return;
  if (monacoEditor) { monacoEditor.setValue(tab.content); setEditorLang(tab.name); }
  document.getElementById('file-name').value = tab.name;
  const bc = document.getElementById('status-breadcrumb');
  if (bc) bc.textContent = '📄 ' + tab.name;
  dvUpdateBreadcrumb(tab.name);
  document.getElementById('file-type').value = tab.ftype;
  renderTabs();
  const mod = document.getElementById('status-modified');
  if (mod) mod.classList.toggle('hidden', !tab.modified);
  const dvMod = document.getElementById('dv-sb-modified');
  if (dvMod) dvMod.style.display = tab.modified ? 'flex' : 'none';
}
function closeTab(id, e) {
  e && e.stopPropagation();
  const tab = editorTabs.find(t => t.id === id);
  if (tab && tab.modified && !confirm('Fermer "' + tab.name + '" sans sauvegarder ?')) return;
  editorTabs = editorTabs.filter(t => t.id !== id);
  if (!editorTabs.length) { newEditorTab(); return; }
  if (activeTabId === id) activateTab(editorTabs[editorTabs.length-1].id);
  else renderTabs();
}
function renderTabs() {
  renderOpenTabs();
  const bar = document.getElementById('editor-tabs');
  if (!bar) return;
  bar.innerHTML = editorTabs.map(t => {
    const active = t.id === activeTabId;
    return '<div onclick="activateTab(\'' + t.id + '\')" class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-mono cursor-pointer border-r border-dark-border flex-shrink-0" style="' + (active ? 'background:#1c1f24;color:#fff;border-top:2px solid var(--color-brand)' : 'color:#6b7280') + '">'
      + '<span>' + t.name + (t.modified ? '<span style="color:#fbbf24"> ●</span>' : '') + '</span>'
      + '<span onclick="closeTab(\'' + t.id + '\',event)" style="margin-left:4px;opacity:.6" class="hover:text-red-400"><svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></span>'
      + '</div>';
  }).join('');
}
function duplicateActiveTab() {
  const tab = editorTabs.find(t => t.id === activeTabId);
  if (!tab) return;
  const name = tab.name.replace(/(\.[^.]+)$/, "_copy$1");
  newEditorTab(name, tab.ftype, monacoEditor ? monacoEditor.getValue() : tab.content);
}
function renameActiveTab(name) {
  const tab = editorTabs.find(t => t.id === activeTabId);
  if (tab) { tab.name = name; renderTabs(); }
  const bc = document.getElementById('status-breadcrumb');
  if (bc) bc.textContent = '📄 ' + name;
}
function markModified() {
  const tab = editorTabs.find(t => t.id === activeTabId);
  if (tab && !tab.modified) { tab.modified = true; renderTabs(); }
  const el = document.getElementById('status-modified');
  if (el) el.classList.remove('hidden');
  const dvMod = document.getElementById('dv-sb-modified');
  if (dvMod) dvMod.style.display = 'flex';
}
function clearModified() {
  const tab = editorTabs.find(t => t.id === activeTabId);
  if (tab) { tab.modified = false; renderTabs(); }
  const el = document.getElementById('status-modified');
  if (el) el.classList.add('hidden');
  const dvMod = document.getElementById('dv-sb-modified');
  if (dvMod) dvMod.style.display = 'none';
}

// ── Save ──────────────────────────────────────────────────────────────────────
async function saveFile(silent=false) {
  const name = document.getElementById('file-name').value.trim() || 'untitled';
  const ftype = document.getElementById('file-type').value;
  const content = getCode();
  try {
    const r = await fetch('/api/dev/save', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({name, type:ftype, content})
    });
    const d = await r.json();
    if (d.ok) {
      clearModified();
      dvAddRecent(name);
      dvUpdateBreadcrumb(name);
      if (!silent) toast('💾 Sauvegardé : '+name);
      loadQuota();
      loadTree();
    } else if (!silent) toast('❌ '+( d.error||'Erreur'), true);
  } catch(e) { if (!silent) toast('❌ Erreur réseau', true); }
}

// ── Files ─────────────────────────────────────────────────────────────────────

// ── Workspace Upload ──────────────────────────────────────────────────────────
let _workspaceContext = '';
let _workspaceFiles = [];

let _uploadCancelled = false;

function showUploadProgress(current, total, filename) {
  let bar = document.getElementById('upload-progress-overlay');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'upload-progress-overlay';
    bar.style.cssText = 'position:fixed;bottom:16px;right:16px;z-index:9999;background:#141619;border:1px solid #2a2d33;border-radius:8px;padding:10px 12px;width:260px;box-shadow:0 4px 16px rgba(0,0,0,.5);opacity:.92';
    bar.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
        <span style="font-size:11px;color:#9ca3af">📂 Import</span>
        <div style="display:flex;align-items:center;gap:6px">
          <span id="upload-progress-count" style="font-size:10px;color:#6b7280"></span>
          <button onclick="cancelUpload()" style="background:none;border:none;color:#6b7280;cursor:pointer;font-size:11px;padding:0 2px;line-height:1" title="Annuler" onmouseover="this.style.color='#ef4444'" onmouseout="this.style.color='#6b7280'">✕</button>
        </div>
      </div>
      <div style="background:#0a0b0d;border-radius:4px;height:3px;overflow:hidden;margin-bottom:6px">
        <div id="upload-progress-bar" style="height:100%;background:var(--color-brand);border-radius:4px;transition:width .15s;width:0%"></div>
      </div>
      <div id="upload-progress-file" style="font-size:9px;color:#4b5563;font-family:Geist Mono,monospace;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"></div>`;
    document.body.appendChild(bar);
  }
  const pct = total > 0 ? Math.round((current / total) * 100) : 0;
  document.getElementById('upload-progress-bar').style.width = pct + '%';
  document.getElementById('upload-progress-count').textContent = pct + '%';
  document.getElementById('upload-progress-file').textContent = filename;
}

function hideUploadProgress() {
  const bar = document.getElementById('upload-progress-overlay');
  if (bar) { bar.style.opacity = '0'; bar.style.transition = 'opacity .3s'; setTimeout(() => bar.remove(), 300); }
}

function cancelUpload() {
  _uploadCancelled = true;
  hideUploadProgress();
  toast('⏹ Upload annulé');
}

async function uploadWorkspaceFolder(input) {
  const files = [...input.files];
  if (!files.length) return;
  const total = files.length;
  let saved = 0, skipped = 0;
  _uploadCancelled = false;

  showUploadProgress(0, total, 'Démarrage…');

  for (let i = 0; i < files.length; i++) {
    if (_uploadCancelled) break;
    const f = files[i];
    const relPath = f.webkitRelativePath || f.name;
    showUploadProgress(i + 1, total, relPath);
    try {
      const text = await f.text().catch(() => null);
      if (text === null) { skipped++; continue; }
      const r = await fetch('/api/dev/file/' + encodeURIComponent(relPath), {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({content: text})
      });
      const d = await r.json();
      if (d.ok) saved++;
      else skipped++;
    } catch(e) { skipped++; }
  }

  hideUploadProgress();
  if (!_uploadCancelled) {
    toast('✅ ' + saved + ' importés' + (skipped ? ' · ' + skipped + ' ignorés' : ''));
    await loadTree();
    await loadWorkspaceContext();
    loadQuota();
  }
  input.value = '';
}

async function loadWorkspaceContext() {
  try {
    const r = await fetch('/api/dev/workspace-context');
    const d = await r.json();
    _workspaceContext = d.context || '';
    _workspaceFiles = d.files || [];
    updateWorkspaceBadge();
    syncAiCtx();
  } catch(e) {}
}

function updateWorkspaceBadge() {
  const el = document.getElementById('workspace-badge');
  if (!el) return;
  if (_workspaceFiles.length) {
    el.textContent = '📦 ' + _workspaceFiles.length + ' fichiers workspace';
    el.style.display = 'block';
  } else {
    el.style.display = 'none';
  }
}

async function clearWorkspace() {
  if (!confirm('Effacer tout le workspace importé ?')) return;
  await fetch('/api/dev/workspace', {method:'DELETE'});
  _workspaceContext = '';
  _workspaceFiles = [];
  updateWorkspaceBadge();
  await loadTree();
  loadQuota();
  toast('🗑️ Workspace effacé');
}

function _fileBaseMatchesMsg(fname, msgLower) {
  const base = fname.split('/').pop().replace(/\.[^.]+$/, '').toLowerCase();
  return base.length >= 3 && msgLower.includes(base);
}

function getWorkspaceCtx(userMsg) {
  if (!_workspaceFiles.length) return '';
  const msgLower = (userMsg || '').toLowerCase();
  const mentioned = _workspaceFiles.filter(f => _fileBaseMatchesMsg(f, msgLower));
  if (!mentioned.length) {
    return '\n\n---\nFichiers disponibles dans le workspace (contenu non inclus, demande le fichier par son nom si besoin) :\n' + _workspaceFiles.map(f=>'- '+f).join('\n');
  }
  let out = '';
  mentioned.forEach(f => {
    const escaped = f.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const re = new RegExp('### ' + escaped + '[^\n]*\n```[\s\S]*?```', 'g');
    const m = _workspaceContext.match(re);
    if (m) out += m.join('\n') + '\n';
  });
  return out ? '\n\n---\n' + out : '';
}

let _diffEditor = null;
function showLiveDiff(oldContent, newContent, lang, onDone) {
  const container = document.getElementById('monaco-container');
  if (!container) { onDone(); return; }
  container.style.position = 'relative';
  let overlay = document.getElementById('monaco-diff-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.id = 'monaco-diff-overlay';
    overlay.style.cssText = 'position:absolute;inset:0;z-index:50;background:var(--cur-bg);';
    container.appendChild(overlay);
  }
  overlay.style.display = 'block';
  overlay.innerHTML = '';
  if (_diffEditor) { try { _diffEditor.dispose(); } catch(e) {} _diffEditor = null; }
  _diffEditor = monaco.editor.createDiffEditor(overlay, {
    theme: 'nev-dark', readOnly: true, renderSideBySide: false,
    automaticLayout: true, minimap: { enabled: false }
  });
  const originalModel = monaco.editor.createModel(oldContent, lang);
  const modifiedModel = monaco.editor.createModel(newContent, lang);
  _diffEditor.setModel({ original: originalModel, modified: modifiedModel });
  setTimeout(() => {
    overlay.style.display = 'none';
    if (_diffEditor) { try { _diffEditor.dispose(); } catch(e) {} _diffEditor = null; }
    onDone();
  }, 4000);
}

// ── VSCode Explorer Tree ──────────────────────────────────────────────────────
const EXT_ICONS = {
  py:'py', js:'js', ts:'ts', html:'html', css:'css', json:'{}', yaml:'yml', yml:'yml',
  sh:'💲', bash:'💲', md:'📝', txt:'📄', sql:'🗄️', conf:'🔧', toml:'🔧',
  png:'🖼️', jpg:'🖼️', jpeg:'🖼️', gif:'🖼️', svg:'🖼️', pdf:'📕',
  py3:'🐍', dockerfile:'🐳', env:'🔐',
};
function getFileIcon(name) {
  const lower = name.toLowerCase();
  if (lower === 'dockerfile') return '🐳';
  if (lower.startsWith('.env')) return '🔐';
  const ext = lower.split('.').pop();
  return EXT_ICONS[ext] || '📄';
}

let _treeData = [];
let _treeExpanded = new Set();
let _treeFilter = '';

async function refreshExplorer() {
  const btn = document.querySelector('button[onclick="refreshExplorer()"]');
  if (btn) { btn.style.animation = 'spin .6s linear infinite'; }
  await loadTree();
  await loadFiles();
  await loadWorkspaceContext();
  loadQuota();
  if (btn) { btn.style.animation = ''; }
  toast('✅ Rafraîchi');
}

async function loadTree() {
  try {
    const r = await fetch('/api/dev/tree');
    const d = await r.json();
    _treeData = d.tree || [];
    renderTree();
    renderOpenTabs();
  } catch(e) {}
}

function renderTree() {
  const el = document.getElementById('vscode-file-list');
  if (!el) return;
  if (!_treeData.length) {
    el.innerHTML = '<div style="padding:8px 16px;font-size:11px;color:#4b5563">Aucun fichier</div>';
    return;
  }
  el.innerHTML = '';
  function renderNodes(nodes, depth) {
    nodes.forEach(node => {
      if (_treeFilter && !node.name.toLowerCase().includes(_treeFilter.toLowerCase())) {
        if (node.type === 'file') return;
      }
      const row = document.createElement('div');
      const pad = 8 + depth * 14;
      row.style.cssText = `display:flex;align-items:center;gap:4px;padding:3px 8px 3px ${pad}px;cursor:pointer;font-size:12px;font-family:'Geist Mono',monospace;color:#c9d1d9;white-space:nowrap;overflow:hidden;user-select:none`;
      row.onmouseover = () => row.style.background = 'rgba(255,23,68,0.08)';
      row.onmouseout  = () => row.style.background = '';

      if (node.type === 'dir') {
        const expanded = _treeExpanded.has(node.path);
        row.innerHTML = `<span style="width:10px;flex-shrink:0;color:#6b7280">${expanded ? '<svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>' : '<svg width="9" height="9" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 6 15 12 9 18"/></svg>'}</span><span style="flex-shrink:0;color:#6b7280"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2z"/></svg></span><span style="overflow:hidden;text-overflow:ellipsis">${node.name}</span>`;
        row.onclick = (e) => { e.stopPropagation(); toggleTreeDir(node.path); };
        row.oncontextmenu = (e) => { e.preventDefault(); showTreeCtxMenu(e, node); };
        el.appendChild(row);
        if (expanded && node.children) renderNodes(node.children, depth + 1);
      } else {
        row.innerHTML = `<span style="width:10px;flex-shrink:0"></span><span style="flex-shrink:0">${getFileIcon(node.name)}</span><span style="overflow:hidden;text-overflow:ellipsis;flex:1">${node.name}</span><span style="color:#4b5563;font-size:10px;margin-left:4px;flex-shrink:0">${node.size_kb||0}k</span>`;
        row.onclick = () => openFileByPath(node.path, node.name);
        row.oncontextmenu = (e) => { e.preventDefault(); showTreeCtxMenu(e, node); };
        el.appendChild(row);
      }
    });
  }
  renderNodes(_treeData, 0);
}

function toggleTreeDir(path) {
  if (_treeExpanded.has(path)) _treeExpanded.delete(path);
  else _treeExpanded.add(path);
  renderTree();
}

function filterExplorerFiles(val) {
  _treeFilter = val;
  renderTree();
}

// ── Global Search (Ctrl+Shift+F) ──────────────────────────────────────────
let _gsCaseSensitive = false;

function openGlobalSearch() {
  setView('search');
  const inp = document.getElementById('gs-query');
  if (inp) setTimeout(() => inp.focus(), 100);
}

async function globalSearch() {
  const inp = document.getElementById('gs-query');
  const query = inp ? inp.value.trim() : '';
  if (!query || query.length < 2) { toast('❌ Minimum 2 caractères', 'error'); return; }
  const resultsEl = document.getElementById('gs-results');
  const countEl = document.getElementById('gs-count');
  if (resultsEl) resultsEl.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#5a5a62">Recherche en cours…</div>';
  try {
    const r = await fetch('/api/dev/search', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({query, case_sensitive: _gsCaseSensitive})
    });
    if (!r.ok) throw new Error('API non disponible');
    const d = await r.json();
    if (countEl) countEl.textContent = d.total + ' résultat' + (d.total > 1 ? 's' : '') + (d.truncated ? ' (tronqué)' : '');
    renderGlobalSearchResults(d.results || [], resultsEl);
  } catch(e) {
    if (resultsEl) resultsEl.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#ef4444">Erreur réseau</div>';
  }
}

function renderGlobalSearchResults(results, el) {
  if (!el) return;
  if (!results.length) {
    el.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#4b5563">Aucun résultat</div>';
    return;
  }
  let html = '';
  results.forEach(r => {
    const fname = r.file.split('/').pop();
    html += '<div style="border-bottom:1px solid var(--cur-border)">' +
      '<div onclick="problemsOpenFile(\'' + escHtml(r.file) + '\',1,1)" style="display:flex;align-items:center;gap:6px;padding:5px 12px;cursor:pointer;font-size:11px;color:#9ca3af;font-family:Geist Mono,monospace;background:var(--cur-bg2);user-select:none" onmouseover="this.style.color=\'#e2e2e8\'" onmouseout="this.style.color=\'#9ca3af\'">' +
      '<svg width="12" height="12" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>' +
      '<span style="flex:1;overflow:hidden;text-overflow:ellipsis">' + escHtml(r.file) + '</span>' +
      '<span style="color:#6b7280;font-size:10px">(' + r.matches.length + ')</span></div>';
    (r.matches || []).forEach(m => {
      html += '<div onclick="problemsOpenFile(\'' + escHtml(r.file) + '\',' + m.line + ',' + m.col + ')" style="display:flex;align-items:center;gap:8px;padding:2px 12px 2px 28px;cursor:pointer;font-size:11px;font-family:Geist Mono,monospace;color:#c2c2c8" onmouseover="this.style.background=\'var(--cur-bg3)\'" onmouseout="this.style.background=\'\'">' +
        '<span style="color:#6b7280;flex-shrink:0;font-size:10px">L' + m.line + '</span>' +
        '<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + escHtml(m.content) + '</span></div>';
    });
    html += '</div>';
  });
  el.innerHTML = html;
}

async function openFileByPath(fpath, fname) {
  try {
    const r = await fetch('/api/dev/file/' + encodeURIComponent(fpath));
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, true); return; }
    newEditorTab(fname, 'scripts', d.content || '', fpath);
    setEditorLang(fname);
    syncAiCtx();
    setView('editor');
  } catch(e) { toast('❌ Erreur lecture', true); }
}

function renderOpenTabs() {
  const el = document.getElementById('vscode-open-tabs');
  if (!el) return;
  if (!editorTabs.length) { el.innerHTML = '<div style="padding:4px 16px;font-size:11px;color:#4b5563">Aucun onglet</div>'; return; }
  el.innerHTML = editorTabs.map(t => {
    const active = t.id === activeTabId;
    return `<div onclick="activateTab('${t.id}')" style="display:flex;align-items:center;gap:4px;padding:3px 8px 3px 22px;cursor:pointer;font-size:12px;font-family:'Geist Mono',monospace;color:${active?'#fff':'#6b7280'};background:${active?'rgba(255,23,68,0.12)':''};white-space:nowrap;overflow:hidden"
      onmouseover="this.style.background='rgba(255,23,68,0.08)'" onmouseout="this.style.background='${active?'rgba(255,23,68,0.12)':''}'">
      <span style="flex-shrink:0">${getFileIcon(t.name)}</span>
      <span style="overflow:hidden;text-overflow:ellipsis;flex:1">${t.name}${t.modified?'<span style="color:#fbbf24"> ●</span>':''}</span>
      <span onclick="event.stopPropagation();closeTab('${t.id}')" style="color:#6b7280;margin-left:4px;flex-shrink:0" onmouseover="this.style.color='#ef4444'" onmouseout="this.style.color='#6b7280'"><svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></span>
    </div>`;
  }).join('');
}

// ── Context menu clic droit ───────────────────────────────────────────────────
let _ctxNode = null;
function showTreeCtxMenu(e, node) {
  _ctxNode = node;
  let menu = document.getElementById('tree-ctx-menu');
  if (!menu) {
    menu = document.createElement('div');
    menu.id = 'tree-ctx-menu';
    menu.style.cssText = 'position:fixed;z-index:9999;background:#1c1f24;border:1px solid #2a2d33;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.5);min-width:160px;padding:4px 0;font-size:12px';
    document.body.appendChild(menu);
  }
  const isDir = node.type === 'dir';
  menu.innerHTML = `
    ${isDir ? `<div class="tctx-item" onclick="treeCtxNewFile()"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg> Nouveau fichier</div>
    <div class="tctx-item" onclick="treeCtxNewFolder()"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 01-2 2H4a2 2 0 01-2-2V5a2 2 0 012-2h5l2 3h9a2 2 0 012 2z"/></svg> Nouveau dossier</div>
    <div style="border-top:1px solid #2a2d33;margin:4px 0"></div>` : ''}
    <div class="tctx-item" onclick="treeCtxRename()"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg> Renommer</div>
    <div style="border-top:1px solid #2a2d33;margin:4px 0"></div>
    <div class="tctx-item" style="color:#ef4444" onclick="treeCtxDelete()"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4h6v2"/></svg> Supprimer</div>`;
  menu.style.left = Math.min(e.clientX, window.innerWidth - 180) + 'px';
  menu.style.top  = Math.min(e.clientY, window.innerHeight - 160) + 'px';
  menu.style.display = 'block';
  setTimeout(() => document.addEventListener('click', closeTreeCtxMenu, {once:true}), 10);
}
function closeTreeCtxMenu() {
  const m = document.getElementById('tree-ctx-menu');
  if (m) m.style.display = 'none';
}
async function treeCtxNewFile() {
  closeTreeCtxMenu();
  const name = prompt('Nom du fichier :');
  if (!name) return;
  const dir = _ctxNode.type === 'dir' ? _ctxNode.path : (_ctxNode.path.includes('/') ? _ctxNode.path.rsplit('/',1)[0] : '');
  const fpath = dir ? dir + '/' + name : name;
  await fetch('/api/dev/file/' + encodeURIComponent(fpath), {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({content:''})});
  await loadTree();
  openFileByPath(fpath, name);
}
async function treeCtxNewFolder() {
  closeTreeCtxMenu();
  const name = prompt('Nom du dossier :');
  if (!name) return;
  const fpath = _ctxNode.path + '/' + name;
  await fetch('/api/dev/mkdir', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({path: fpath})});
  _treeExpanded.add(_ctxNode.path);
  await loadTree();
}
async function treeCtxRename() {
  closeTreeCtxMenu();
  const newName = prompt('Nouveau nom :', _ctxNode.name);
  if (!newName || newName === _ctxNode.name) return;
  const parent = _ctxNode.path.includes('/') ? _ctxNode.path.substring(0, _ctxNode.path.lastIndexOf('/') + 1) : '';
  await fetch('/api/dev/rename', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({src: _ctxNode.path, dst: parent + newName})});
  await loadTree();
}
async function treeCtxDelete() {
  closeTreeCtxMenu();
  if (!confirm('Supprimer "' + _ctxNode.name + '" ?')) return;
  await fetch('/api/dev/file/' + encodeURIComponent(_ctxNode.path), {method:'DELETE'});
  await loadTree(); loadQuota();
  toast('🗑️ Supprimé');
}

async function loadFiles() {
  const ftype = document.getElementById('files-type-filter')?.value || 'scripts';
  try {
    const r = await fetch('/api/dev/files?type='+ftype);
    const d = await r.json();
    const sort = document.getElementById('files-sort')?.value || 'name';
    if (d.files) {
      if (sort==='name') d.files.sort((a,b)=>a.name.localeCompare(b.name));
      else if (sort==='size') d.files.sort((a,b)=>(b.size_kb||0)-(a.size_kb||0));
      else if (sort==='date') d.files.sort((a,b)=>(b.mtime||0)-(a.mtime||0));
    }
    const list = document.getElementById('files-list');
    if (!d.files || d.files.length===0) {
      list.innerHTML = '<div class="text-xs text-gray-600 text-center py-8">Aucun fichier</div>';
      return;
    }
    list.innerHTML = d.files.map(f => `
      <div class="file-item" onclick="openFile('${ftype}','${f.name}')">
        <div class="flex items-center gap-2 min-w-0">
          <span class="text-sm">${ftype==='notes'?'📄':'📜'}</span>
          <span class="text-xs text-gray-300 truncate font-mono">${f.name}</span>
        </div>
        <div class="flex items-center gap-2 flex-shrink-0">
          <span class="text-xs text-gray-600">${f.size_kb?f.size_kb.toFixed(1):'0.0'}k</span>
          <button onclick="event.stopPropagation();deleteFile('${ftype}','${f.name}')" class="text-xs text-red-500 hover:text-red-400 px-1">✕</button>
        </div>
      </div>`).join('');
  } catch(e) {}
}

async function openFile(ftype, name) {
  try {
    const r = await fetch(`/api/dev/files/${ftype}/${name}`);
    const d = await r.json();
    setCode(d.content || '');
    document.getElementById('file-name').value = name;
    document.getElementById('file-type').value = ftype;
    setEditorLang(name);
    syncAiCtx();
    setView('editor');
    toast('📂 Ouvert : '+name);
  } catch(e) { toast('❌ Erreur lecture', true); }
}

async function deleteFile(ftype, name) {
  if (!confirm(`Supprimer ${name} ?`)) return;
  try {
    await fetch(`/api/dev/files/${ftype}/${name}`, {method:'DELETE'});
    loadFiles(); loadQuota();
    toast('🗑️ Supprimé');
  } catch(e) {}
}

// ── Quota ─────────────────────────────────────────────────────────────────────
async function loadQuota() {
  try {
    const r = await fetch('/api/dev/quota');
    const d = await r.json();
    const pct = Math.min(100, (d.mb / 256)*100).toFixed(1);
    const label = d.mb.toFixed(1)+'MB / 256MB';
    ['quota-bar-fill','quota-bar-fill2'].forEach(id => {
      const el = document.getElementById(id);
      if (el) { el.style.width = pct+'%'; el.className = el.className.replace(/bg-\w+-\d+/,'') + (pct>85?' bg-red-500':pct>60?' bg-yellow-500':' bg-brand'); }
    });
    ['quota-label','quota-label2'].forEach(id => { const el=document.getElementById(id); if(el) el.textContent=label; });
  } catch(e) {}
}

// ── SSH ───────────────────────────────────────────────────────────────────────
// ── SSH Terminal — xterm.js + paramiko poll ───────────────────────────────────
let _sshPollTimer = null;
let _sshTerm      = null;
let _sshFit       = null;
let _sshConnected = false;

let _ctxMirrorObserver = null;
let _ctxMirrorVisible  = false;

function ctxMirrorSend() {
  const mirrorInput = document.getElementById('ctx-mirror-input');
  const realInput   = document.getElementById('ai-input');
  if (!mirrorInput || !realInput) return;
  const val = mirrorInput.value.trim();
  if (!val) return;
  realInput.value = val;
  mirrorInput.value = '';
  mirrorInput.style.height = 'auto';
  aiSend();
}

function _ctxSyncMirror() {
  const src    = document.getElementById('ai-messages');
  const mirror = document.getElementById('ctx-messages-mirror');
  if (!src || !mirror) return;
  mirror.innerHTML = src.innerHTML;
  mirror.scrollTop = mirror.scrollHeight;
}

function ctxTogglePanel() {
  const ctxBody  = document.getElementById('ctx-body');
  const btn      = document.getElementById('btn-ctx-toggle');
  const title    = document.getElementById('ctx-col-title');
  const sub      = document.getElementById('ctx-col-sub');
  const mirror   = document.getElementById('ctx-chat-mirror');
  const src      = document.getElementById('ai-messages');

  if (!ctxBody || !mirror || !src) return;

  if (_ctxMirrorVisible) {
    // Retour Contexte IA
    ctxBody.style.display  = '';
    mirror.style.display   = 'none';
    if (_ctxMirrorObserver) { _ctxMirrorObserver.disconnect(); _ctxMirrorObserver = null; }
    title.textContent = 'Contexte IA';
    sub.textContent   = '— Visibilité totale';
    if (btn) { btn.textContent = '💬'; btn.style.color = ''; btn.title = 'NevaCoder ici'; }
    _ctxMirrorVisible = false;
  } else {
    // Afficher miroir
    ctxBody.style.display = 'none';
    mirror.style.display  = 'flex';
    _ctxSyncMirror();
    // Observer changements sur ai-messages
    _ctxMirrorObserver = new MutationObserver(_ctxSyncMirror);
    _ctxMirrorObserver.observe(src, {childList:true, subtree:true, characterData:true});
    title.textContent = 'NevaCoder';
    sub.textContent   = '';
    if (btn) { btn.textContent = '📋'; btn.style.color = 'var(--color-brand)'; btn.title = 'Retour Contexte IA'; }
    _ctxMirrorVisible = true;
  }
}

function sshTogglePanel() {
  const sshPanel  = document.getElementById('ssh-right-panel');
  const aiMsgs    = document.getElementById('ai-messages');
  const btn       = document.getElementById('btn-ssh-toggle');
  const footer    = document.getElementById('nev-footer');
  const isVisible = sshPanel.style.display === 'flex';
  if (isVisible) {
    sshPanel.style.display = 'none';
    aiMsgs.style.display   = '';
    if (footer) footer.style.display = '';
    if (btn) { btn.style.color = ''; btn.title = 'Terminal SSH'; }
  } else {
    sshPanel.style.display = 'flex';
    sshPanel.style.flexDirection = 'column';
    sshRenderRecent();
    aiMsgs.style.display   = 'none';
    if (footer) footer.style.display = 'none';
    if (btn) { btn.style.color = '#22c55e'; btn.title = 'Retour NevaCoder'; }
    setTimeout(() => sshFitTerm(), 80);
  }
}

function sshSetStatus(connected, user, host) {
  const badge   = document.getElementById('ssh-status-badge');
  const discBtn = document.getElementById('ssh-disconnect-btn');
  _sshConnected = connected;
  if (connected) {
    badge.textContent = '🟢 ' + user + '@' + host;
    badge.style.color = '#22c55e';
    discBtn.style.display = 'block';
  } else {
    badge.textContent = 'Déconnecté';
    badge.style.color = '#6b7280';
    discBtn.style.display = 'none';
  }
}

let _sshWS = null;

function sshInitTerm() {
  const el = document.getElementById('ssh-xterm');
  if (!el) return;
  if (_sshTerm) { try { _sshTerm.dispose(); } catch(e) {} _sshTerm = null; }
  el.innerHTML = '';
  _sshTerm = new Terminal({
    fontFamily: '"Cascadia Mono", "Consolas", "Courier New", monospace',
    fontSize: 12,
    fontWeight: 'normal',
    letterSpacing: 0,
    lineHeight: 1.3,
    cursorBlink: false,
    cursorStyle: 'block',
    scrollback: 10000,
    rendererType: 'canvas',
    allowTransparency: false,
    disableStdin: false,
    convertEol: false,
    theme: {
      background:'#000000', foreground:'#bfbfbf', cursor:'#bfbfbf', cursorAccent:'#000000',
      black:'#000000', red:'#bb0000', green:'#00bb00', yellow:'#bbbb00',
      blue:'#0000bb', magenta:'#bb00bb', cyan:'#00bbbb', white:'#bbbbbb',
      brightBlack:'#555555', brightRed:'#ff5555', brightGreen:'#55ff55',
      brightYellow:'#ffff55', brightBlue:'#5555ff', brightMagenta:'#ff55ff',
      brightCyan:'#55ffff', brightWhite:'#ffffff',
    }
  });
  _sshFit = new FitAddon.FitAddon();
  _sshTerm.loadAddon(_sshFit);
  _sshTerm.open(el);
  setTimeout(() => { try { _sshFit.fit(); } catch(e) {} }, 50);
  _sshTerm.onData(data => {
    if (_sshWS && _sshWS.readyState === WebSocket.OPEN) _sshWS.send(data);
  });
}

async function sshConnect() {
  const host  = document.getElementById('ssh-host').value.trim();
  const port  = parseInt(document.getElementById('ssh-port').value) || 22;
  const user  = document.getElementById('ssh-user').value.trim();
  const pass  = document.getElementById('ssh-pass').value;
  const errEl = document.getElementById('ssh-error');
  errEl.style.display = 'none';
  if (!host || !user) { errEl.textContent = 'Hôte et utilisateur requis'; errEl.style.display = 'block'; return; }
  const btn = document.getElementById('ssh-connect-btn');
  btn.textContent = 'Connexion…'; btn.disabled = true;
  try {
    // WebSocket direct — pas de HTTP, pas de polling
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    _sshWS = new WebSocket(`${proto}//${location.host}/ws/dev/ssh`);

    await new Promise((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('Timeout WebSocket')), 10000);
      _sshWS.onopen = () => { clearTimeout(t); resolve(); };
      _sshWS.onerror = () => { clearTimeout(t); reject(new Error('Erreur WebSocket')); };
    });

    // Envoyer les identifiants
    _sshWS.send(JSON.stringify({host, port, username: user, password: pass}));

    // Attendre la réponse de connexion
    const resp = await new Promise((resolve, reject) => {
      const t = setTimeout(() => reject(new Error('Timeout réponse SSH')), 15000);
      _sshWS.onmessage = (ev) => {
        clearTimeout(t);
        resolve(ev.data);
      };
    });

    const d = JSON.parse(resp);
    if (d.error) { errEl.textContent = d.error; errEl.style.display = 'block'; _sshWS.close(); _sshWS = null; return; }

    // Connecté
    document.getElementById('ssh-login-form').style.display = 'none';
    document.getElementById('ssh-terminal-area').style.display = 'flex';
    sshInitTerm();
    sshSetStatus(true, user, host);
    if (document.getElementById('ssh-save').checked) {
      sshSaveRecent(host, port, user);
    }
    if (_sshTerm) _sshTerm.focus();
    setTimeout(sshFitTerm, 150);
    sshWatchResize();

    // Relier WebSocket → xterm
    _sshWS.onmessage = (ev) => {
      if (!_sshTerm) return;
      // Si c'est du JSON, ignorer (message système)
      try { const j = JSON.parse(ev.data); if (j.ok) return; } catch(e) {}
      _sshTerm.write(ev.data);
    };
    _sshWS.onclose = () => {
      sshSetStatus(false);
      if (_sshTerm) _sshTerm.write('\r\n\x1b[31m[Session fermée]\x1b[0m\r\n');
    };
    _sshWS.onerror = () => {};
  } catch(e) {
    errEl.textContent = e.message || 'Erreur connexion';
    errEl.style.display = 'block';
  } finally {
    btn.textContent = 'Connexion →'; btn.disabled = false;
  }
}

async function sshDisconnect() {
  if (_sshWS) { try { _sshWS.close(); } catch(e) {} _sshWS = null; }
  if (_sshTerm) { try { _sshTerm.dispose(); } catch(e) {} _sshTerm = null; }
  document.getElementById('ssh-login-form').style.display = 'flex';
  document.getElementById('ssh-terminal-area').style.display = 'none';
  sshSetStatus(false);
}

function sshFitTerm() {
  if (_sshFit && _sshTerm) {
    try {
      _sshFit.fit();
      const {cols, rows} = _sshTerm;
      if (_sshWS && _sshWS.readyState === WebSocket.OPEN) {
        _sshWS.send(JSON.stringify({type:"resize", cols, rows}));
      }
    } catch(e) {}
  }
}
window.addEventListener('resize', sshFitTerm);

let _sshResizeObs = null;
function sshWatchResize() {
  const el = document.getElementById('ssh-xterm');
  if (!el || _sshResizeObs) return;
  _sshResizeObs = new ResizeObserver(() => sshFitTerm());
  _sshResizeObs.observe(el);
}

function focusTtyd() {
  sshRenderRecent();
  setTimeout(() => document.getElementById('ssh-host').focus(), 100);
}

function sshGetRecent() {
  try { return JSON.parse(localStorage.getItem('ssh-recent') || '[]'); }
  catch(e) { return []; }
}

function sshSaveRecent(host, port, user) {
  let list = sshGetRecent().filter(x => !(x.host === host && x.port === port && x.user === user));
  list.unshift({host, port, user});
  list = list.slice(0, 5);
  localStorage.setItem('ssh-recent', JSON.stringify(list));
}

function sshRenderRecent() {
  const wrap = document.getElementById('ssh-recent-wrap');
  const list = document.getElementById('ssh-recent-list');
  if (!wrap || !list) return;
  const items = sshGetRecent();
  if (!items.length) { wrap.style.display = 'none'; return; }
  wrap.style.display = 'block';
  list.innerHTML = items.map((x, i) => `
    <button onclick="sshUseRecent(${i})"
      style="display:flex;justify-content:space-between;align-items:center;background:#0a0a0a;border:1px solid #2a2d33;border-radius:6px;padding:6px 8px;font-size:11px;color:#e6edf3;cursor:pointer;font-family:Geist Mono,monospace;text-align:left"
      onmouseover="this.style.borderColor='var(--color-brand)'" onmouseout="this.style.borderColor='#2a2d33'">
      <span>${x.user}@${x.host}:${x.port}</span>
      <span style="color:#6b7280">→</span>
    </button>
  `).join('');
}

function sshUseRecent(i) {
  const x = sshGetRecent()[i];
  if (!x) return;
  document.getElementById('ssh-host').value = x.host;
  document.getElementById('ssh-port').value = x.port;
  document.getElementById('ssh-user').value = x.user;
  document.getElementById('ssh-pass').focus();
}
function reloadTtyd() {}

function sshSend(data) {
  if (_sshWS && _sshWS.readyState === WebSocket.OPEN) _sshWS.send(data);
}

const sshPoll = sshSend; // placeholder (ancien polling supprimé)
// ── AI ────────────────────────────────────────────────────────────────────────
function addAiMsg(role, html) {
  const msgs = document.getElementById('ai-messages');
  const div = document.createElement('div');
  if (role === 'user') {
    div.className = 'fade-up text-xs px-1 py-1 font-mono';
    div.style.cssText='color:#9a9aa0';
    div.innerHTML = '<span style="color:#5a5a62">▶</span> ' + html;
  } else {
    div.className = 'fade-up rounded-lg overflow-hidden text-xs';div.style.cssText='background:#141619;border:1px solid #2a2d33';
    div.innerHTML = '<div style="display:flex;align-items:center;justify-content:space-between;padding:4px 10px;background:#1c1f24;border-bottom:1px solid #2a2d33">'
      + '<span style="font-size:10px;color:#9ca3af;font-family:monospace">NevaCoder</span>'
      + '</div>'
      + '<div class="ai-msg-body md-body" style="padding:8px 10px;color:#e2e2e5;line-height:1.6;font-size:12px;font-family:Geist Mono,monospace">' + html + '</div>';
  }
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
  return role === 'user' ? div : div.querySelector('.ai-msg-body');
}

// ── Debug Panel ──────────────────────────────────────────
let _debugLog = [];
function dvDebug(level, msg, extra) {
  const entry = {t: new Date().toLocaleTimeString('fr-FR'), level, msg, extra: extra||null};
  _debugLog.push(entry);
  if (_debugLog.length > 200) _debugLog.shift();
  const fn = level === 'error' ? 'error' : level === 'warn' ? 'warn' : 'log';
  console[fn]('[DevSpace]', msg, extra||'');
  _renderDebugPanel();
}

function _renderDebugPanel() {
  const el = document.getElementById('dv-debug-list');
  if (!el) return;
  el.innerHTML = _debugLog.slice().reverse().map(e => {
    const col = e.level==='error' ? '#f87171' : e.level==='warn' ? '#f0c674' : '#6b7280';
    const extraTxt = e.extra ? '<div style="color:#4b5563;font-size:10px;margin-top:2px;white-space:pre-wrap">' + escHtml(typeof e.extra==='string'?e.extra:JSON.stringify(e.extra)) + '</div>' : '';
    return '<div style="padding:5px 8px;border-bottom:1px solid var(--cur-border);font-family:Geist Mono,monospace;font-size:11px">'
      + '<span style="color:#3a3a3f">' + e.t + '</span> '
      + '<span style="color:' + col + '">' + escHtml(e.msg) + '</span>'
      + extraTxt + '</div>';
  }).join('') || '<div style="padding:12px;color:#5a5a62;font-size:11px;font-family:Geist Mono,monospace">Aucun log</div>';
  const badge = document.getElementById('dv-debug-badge');
  const errCount = _debugLog.filter(e=>e.level==='error').length;
  if (badge) { badge.textContent = errCount; badge.style.display = errCount ? 'inline-block' : 'none'; }
}

function dvDebugToggle() {
  const p = document.getElementById('dv-debug-panel');
  if (!p) return;
  const open = p.style.display !== 'none';
  p.style.display = open ? 'none' : 'block';
  if (!open) _renderDebugPanel();
}

function dvDebugClear() {
  _debugLog = [];
  _renderDebugPanel();
}

window.addEventListener('error', e => {
  dvDebug('error', 'JS uncaught: ' + e.message, (e.filename||'') + ':' + (e.lineno||''));
});
window.addEventListener('unhandledrejection', e => {
  const r = e.reason;
  let msg = String(r || 'inconnu');
  if (r && r.message) msg = r.message;
  else if (r && r.target && r.target.status) msg = 'HTTP ' + r.target.status + ' ' + r.target.url;
  dvDebug('error', 'Promise: ' + msg.slice(0, 300), null);
});

function addAiActionBar(container, fullTextGetter, retryFn) {
  if (!container) return;
  const bar = document.createElement('div');
  bar.style.cssText = 'display:flex;align-items:center;gap:12px;padding:5px 10px;border-top:1px solid #2a2d33;font-size:11px;color:#6b7280';
  bar.innerHTML =
    '<button class="ai-act-copy" title="Copier" style="background:none;border:none;color:#6b7280;cursor:pointer;display:flex"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg></button>'
  + '<button class="ai-act-like" title="J\'aime" style="background:none;border:none;color:#6b7280;cursor:pointer;display:flex"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M14 9V5a3 3 0 00-3-3l-4 9v11h11.28a2 2 0 002-1.7l1.38-9a2 2 0 00-2-2.3zM7 22H4a2 2 0 01-2-2v-7a2 2 0 012-2h3"/></svg></button>'
  + '<button class="ai-act-dislike" title="Je n\'aime pas" style="background:none;border:none;color:#6b7280;cursor:pointer;display:flex"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><path d="M10 15v4a3 3 0 003 3l4-9V2H5.72a2 2 0 00-2 1.7l-1.38 9a2 2 0 002 2.3zM17 2h3a2 2 0 012 2v7a2 2 0 01-2 2h-3"/></svg></button>'
  + '<button class="ai-act-retry" title="Réessayer" style="background:none;border:none;color:#6b7280;cursor:pointer;display:flex"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/></svg></button>';
  bar.querySelector('.ai-act-copy').onclick = () => {
    navigator.clipboard.writeText(fullTextGetter()).then(()=>toast('📋 Copié'));
  };
  bar.querySelector('.ai-act-like').onclick = (e) => {
    e.currentTarget.style.color = '#4ade80';
    bar.querySelector('.ai-act-dislike').style.color = '#6b7280';
  };
  bar.querySelector('.ai-act-dislike').onclick = (e) => {
    e.currentTarget.style.color = '#f87171';
    bar.querySelector('.ai-act-like').style.color = '#6b7280';
  };
  bar.querySelector('.ai-act-retry').onclick = () => retryFn();
  container.appendChild(bar);
}

async function _readWorkspaceFile(relPath) {
  try {
    const r = await fetch('/api/dev/file/' + encodeURIComponent(relPath));
    const d = await r.json();
    return d.error ? null : (d.content || '');
  } catch(e) { return null; }
}

async function _writeWorkspaceFile(relPath, content) {
  try {
    const r = await fetch('/api/dev/file/' + encodeURIComponent(relPath), {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({content})
    });
    return await r.json();
  } catch(e) { return {error: String(e)}; }
}

function _applyLiveDiffIfActive(relPath, oldContent, newContent) {
  const activeTab = editorTabs.find(t => t.id === activeTabId);
  if (!activeTab || activeTab.path !== relPath) return;
  showLiveDiff(oldContent, newContent, getLangFromName(activeTab.name), () => {
    setCode(newContent);
    activeTab.content = newContent;
    clearModified();
  });
}

async function applyAiFileEdits(text, container) {
  const applied = [];
  const errors = [];

  // 1) Blocs EDIT (patch chirurgical)
  const editRe = /\`\`\`EDIT:([^\n\`]+)\n<<<<<<< OLD\n([\s\S]*?)\n=======\n([\s\S]*?)\n>>>>>>> NEW\n\`\`\`/g;
  let m;
  while ((m = editRe.exec(text)) !== null) {
    const relPath = m[1].trim();
    const oldSnippet = m[2];
    const newSnippet = m[3];
    if (!relPath) continue;
    let resolvedPath = relPath;
    if (!_workspaceFiles.includes(resolvedPath)) {
      const matches = _workspaceFiles.filter(f => f === relPath || f.endsWith('/' + relPath));
      if (matches.length === 1) {
        resolvedPath = matches[0];
      } else {
        errors.push(relPath + (matches.length > 1
          ? ': ambigu, plusieurs fichiers correspondent (' + matches.join(', ') + '), précise le chemin complet'
          : ': chemin inconnu du workspace, EDIT refusé'));
        dvDebug('warn', 'EDIT refusé: chemin', relPath);
        continue;
      }
    }
    const currentContent = await _readWorkspaceFile(resolvedPath);
    if (currentContent === null) {
      errors.push(resolvedPath + ': lecture impossible'); dvDebug('error', 'Lecture fichier impossible', resolvedPath);
      continue;
    }
    const occurrences = currentContent.split(oldSnippet).length - 1;
    if (occurrences !== 1) {
      errors.push(resolvedPath + ': OLD trouvé ' + occurrences + ' fois (attendu 1), EDIT refusé'); dvDebug('warn', 'EDIT refusé: OLD non-unique', resolvedPath);
      continue;
    }
    const newContent = currentContent.replace(oldSnippet, newSnippet);
    const d = await _writeWorkspaceFile(resolvedPath, newContent);
    if (d.ok) {
      applied.push(resolvedPath);
      _applyLiveDiffIfActive(resolvedPath, currentContent, newContent);
    } else {
      errors.push(resolvedPath + ': échec écriture — ' + (d.error||'inconnu')); dvDebug('error', 'Échec écriture EDIT ' + resolvedPath, d.error);
    }
  }

  // 2) Blocs FILE (création complète)
  const fileRe = /\`\`\`FILE:([^\n\`]+)\n([\s\S]*?)\`\`\`/g;
  while ((m = fileRe.exec(text)) !== null) {
    const relPath = m[1].trim();
    const content = m[2];
    if (!relPath) continue;
    const oldContent = await _readWorkspaceFile(relPath);
    const d = await _writeWorkspaceFile(relPath, content);
    if (d.ok) {
      applied.push(relPath);
      if (oldContent !== null) _applyLiveDiffIfActive(relPath, oldContent, content);
    } else {
      errors.push(relPath + ': échec écriture — ' + (d.error||'inconnu')); dvDebug('error', 'Échec écriture FILE ' + relPath, d.error);
    }
  }

  if (errors.length && container) {
    const errBadge = document.createElement('div');
    errBadge.style.cssText = 'padding:5px 10px;border-top:1px solid #2a2d33;font-size:11px;color:#f87171;font-family:monospace;white-space:pre-wrap';
    errBadge.textContent = '⚠ ' + errors.join('\n⚠ ');
    container.appendChild(errBadge);
  }

  if (applied.length) {
    await loadTree();
    await loadWorkspaceContext();
    loadQuota();
    if (container) {
      const badge = document.createElement('div');
      badge.style.cssText = 'display:flex;align-items:center;gap:6px;padding:5px 10px;border-top:1px solid #2a2d33;font-size:11px;color:#4ade80;font-family:monospace';
      badge.innerHTML = '<span style="width:7px;height:7px;border-radius:50%;background:#4ade80;display:inline-block"></span> Fichier(s) modifié(s): ' + applied.map(escHtml).join(', ');
      container.appendChild(badge);
    }
    toast('✅ ' + applied.length + ' fichier(s) modifié(s)');

    // 3) Vérif lint post-édition (1 seul fichier à la fois, best-effort)
    for (const relPath of applied) {
      const ext = relPath.split('.').pop().toLowerCase();
      const langMap = {py:'py', js:'js', ts:'js', sh:'sh', bash:'sh'};
      const lintLang = langMap[ext];
      if (!lintLang) continue;
      const finalContent = await _readWorkspaceFile(relPath);
      if (finalContent === null) continue;
      try {
        const lr = await fetch('/api/lint', {
          method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({code: finalContent, lang: lintLang})
        });
        const ld = await lr.json();
        const severe = (ld.markers||[]).filter(mk => mk.severity === 8);
        if (severe.length && container) {
          const warnBadge = document.createElement('div');
          warnBadge.style.cssText = 'padding:5px 10px;border-top:1px solid #2a2d33;font-size:11px;color:#f0c674;font-family:monospace';
          warnBadge.textContent = '⚠ Lint post-édition sur ' + relPath + ': ' + severe.length + ' erreur(s) — ' + severe.map(s=>'L'+s.line+':'+s.message).join(' | ');
          container.appendChild(warnBadge);
        }
      } catch(e) {}
    }
  }
  return applied;
}

let _aiAbortController = null;
let _lastUserMsg = '';

function _setSendUiState(sending) {
  const btn = document.getElementById('ai-send-btn') || document.querySelector('#nev-footer button[onclick="aiSend()"]');
  if (!btn) return;
  if (sending) {
    if (!btn.dataset.orig) btn.dataset.orig = btn.innerHTML;
    btn.innerHTML = '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" stroke="none"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>';
    btn.setAttribute('onclick', 'aiStop()');
  } else {
    if (btn.dataset.orig) btn.innerHTML = btn.dataset.orig;
    btn.setAttribute('onclick', 'aiSend()');
  }
}

function aiStop() {
  if (_aiAbortController) _aiAbortController.abort();
}

async function aiSend(retryMsg) {
  const input = document.getElementById('ai-input');
  const msg = (typeof retryMsg === 'string') ? retryMsg : input.value.trim();
  if (!msg) return;
  if (typeof retryMsg !== 'string') input.value = '';
  _lastUserMsg = msg;
  if (typeof retryMsg !== 'string') addAiMsg('user', escHtml(msg));
  saveDevVaultHistory();
  const messages = [{role:"system", content: "Tu es un assistant AI serviable et concis. Réponds en français."}, {role:"user", content: msg}];
  const _THINK_WORDS = [
    "Neuromancien", "Synapse", "Cortex", "Logique", "Flux",
    "Noyau", "Tension", "Spectre", "Prisme", "Onde",
    "Pixel", "Vecteur", "Signal", "Rythme", "Echo",
    "Mirage", "Fusion", "Sonde", "Trame", "Nébuleuse",
    "Éther", "Glyphe", "Mémoire", "Grain", "Éclat"
  ];
  const thinkEl = addAiMsg('ai', '<div class="ai-thinking"><span class="ai-think-dot"></span><span class="ai-think-text"><span class="ai-think-word">' + _THINK_WORDS[Math.floor(Math.random() * _THINK_WORDS.length)] + '</span><span class="ai-think-time"> 0s · ↓ 0 tokens · thinking</span></span></div>');
  const _thinkStart = Date.now();
  const _thinkTimer = setInterval(() => {
    const s = Math.floor((Date.now() - _thinkStart) / 1000);
    const el = thinkEl && thinkEl.querySelector('.ai-think-time');
    if (el) el.textContent = ' ' + s + 's · ↓ ' + _tokenCount + ' tokens · thinking';
    const w = thinkEl && thinkEl.querySelector('.ai-think-word');
    if (w && !full) {
      w.classList.remove('think-word-in');
      w.classList.add('think-word-out');
      setTimeout(() => {
        w.textContent = _THINK_WORDS[Math.floor(Math.random() * _THINK_WORDS.length)];
        w.classList.remove('think-word-out');
        w.classList.add('think-word-in');
      }, 150);
    }
  }, 500);
  _aiAbortController = new AbortController();
  _setSendUiState(true);
  let full = '';
  let _tokenCount = 0;
  try {
    const isMarex = _currentMode.key === 'devspace-coder';
    const r = await fetch(isMarex ? '/api/dev/marex' : '/api/dev/chat', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: isMarex
        ? JSON.stringify({messages})
        : JSON.stringify({messages, provider: _currentMode.provider}),
      signal: _aiAbortController.signal
    });
    if (!r.ok) { thinkEl.innerHTML = '<span class="text-red-400">Erreur ' + r.status + '</span>'; return; }
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += decoder.decode(value, {stream: true});
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const d = line.slice(6).trim();
        if (d === '[DONE]') break;
        try {
          const obj = JSON.parse(d);
          if (obj.error) { thinkEl.innerHTML = '<span class="text-red-400">' + escHtml(obj.error) + '</span>'; full = '__error__'; break; }
          if (obj.content) { clearInterval(_thinkTimer); _tokenCount += obj.content.split(/\s+/).filter(Boolean).length; full += obj.content; const _tl = thinkEl.querySelector('.ai-think-log'); if(_tl){let cr=thinkEl.querySelector('.ai-think-response');if(!cr){cr=document.createElement('div');cr.className='ai-think-response';_tl.after(cr);}cr.innerHTML=marked.parse(full);}else{thinkEl.innerHTML=marked.parse(full);} }
          if (obj.type === 'thinking' && !thinkEl.querySelector('.ai-think-log')) {
            const d = document.createElement('details');
            d.className = 'ai-think-log';
            d.style.cssText = 'margin:6px 0 2px;font-size:10px;color:#6b7280;opacity:.6';
            d.innerHTML = '<summary style="cursor:pointer;user-select:none;font-size:10px;color:var(--color-brand)">⚙ réflexion</summary><pre style="margin:3px 0 0;white-space:pre-wrap;font-size:10px;line-height:1.35;color:#52525b"></pre>';
            thinkEl.appendChild(d);
          }
          const _thinkPre = thinkEl && thinkEl.querySelector('.ai-think-log pre');
          if (obj.type === 'thinking' && _thinkPre) _thinkPre.textContent = obj.content;
          // File operations (temps réel)
          if (obj.type === 'file_created' || obj.type === 'file_edited') {
            loadTree();
            const tab = editorTabs.find(t => t.path === obj.path);
            if (tab && tab.id === activeTabId) {
              fetch('/api/dev/file/' + encodeURIComponent(obj.path)).then(r=>r.json()).then(d=>{if(d.content){setCode(d.content);tab.content=d.content;}}).catch(()=>{});
            }
            toast('📝 ' + obj.path, 'success');
          }
          if (obj.type === 'file_deleted') {
            loadTree();
            const idx = editorTabs.findIndex(t => t.path === obj.path);
            if (idx >= 0) closeTab(editorTabs[idx].id);
            toast('🗑️ ' + obj.path, 'info');
          }
          if (obj.type === 'file_renamed') {
            loadTree();
            toast('📎 ' + (obj.src||'') + ' → ' + obj.path, 'success');
          }
          // Tool calling events (ReAct Loop)
          if (obj.type === 'tool_start') {
            const icon = obj.tool === 'read_file' ? '🔍' : obj.tool === 'apply_patch' ? '✏️' : obj.tool === 'create_file' ? '📄' : obj.tool === 'delete_file' ? '🗑️' : '🔧';
            toast(icon + ' ' + obj.tool + (obj.path ? ' ' + obj.path : ''), 'info');
          }
          if (obj.type === 'tool_result') {
            // Silently handled, but could show an indicator
          }
        } catch(e) {}
        if (full === '__error__') break;
      }
      if (full === '__error__') break;
    }
    if (full === '__error__') { return; }
    if (!full) full = '…';
    thinkEl.innerHTML = marked.parse(full);
    thinkEl.querySelectorAll('pre code').forEach(b => hljs.highlightElement(b));
    addAiActionBar(thinkEl.parentElement, () => full, () => aiSend(_lastUserMsg));
    saveDevVaultHistory();
  } catch(e) {
    if (e.name === 'AbortError') {
      if (!full) full = '(arrêté)';
      thinkEl.innerHTML = marked.parse(full);
      addAiActionBar(thinkEl.parentElement, () => full, () => aiSend(_lastUserMsg));
    } else {
      thinkEl.innerHTML = '<span class="text-red-400">Erreur IA</span>';
    }
  } finally {
    _setSendUiState(false);
    _aiAbortController = null;
  }
}

async function aiCorrect() {
  const code = getCode().trim();
  if (!code) { toast('Éditeur vide', true); return; }
  document.getElementById('ai-input').value = 'Corrige et documente ce code en .md :';
  await aiSend();
}

async function autoSaveAiOutput(content) {
  const name = 'ai_output_' + Date.now() + '.md';
  await fetch('/api/dev/save', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name, type:'notes', content})
  }).catch(()=>{});
  loadQuota();
}

function clearAi() {
  document.getElementById('ai-messages') && (document.getElementById('ai-messages').innerHTML='');
  aiHistory=[];localStorage.removeItem('nev-devvault-history');
}

function aiKeydown(e) {
  if (e.key==='Enter' && !e.shiftKey) { e.preventDefault(); aiSend(); }
}

// ── Utils ─────────────────────────────────────────────────────────────────────

// ── Resize handles ────────────────────────────────────────────────────────────
function makeResizeHandle(handleId, targetEl, direction, min, max, reverse) {
  const handle = document.getElementById(handleId);
  if (!handle || !targetEl) return;
  let dragging = false, startX = 0, startY = 0, startSize = 0;

  function startDrag(x, y) {
    dragging  = true;
    startX    = x; startY = y;
    startSize = direction === 'h' ? targetEl.offsetWidth : targetEl.offsetHeight;
    handle.classList.add('dragging');
    document.body.style.cursor     = direction === 'h' ? 'col-resize' : 'row-resize';
    document.body.style.userSelect = 'none';
  }
  function doDrag(x, y) {
    if (!dragging) return;
    const delta = direction === 'h' ? (x - startX) : (y - startY);
    const size  = Math.max(min, Math.min(max, startSize + (reverse ? -delta : delta)));
    if (direction === 'h') targetEl.style.width  = size + 'px';
    else                   targetEl.style.height = size + 'px';
    if (typeof sshFitTerm === 'function') sshFitTerm();
  }
  function endDrag() {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove('dragging');
    document.body.style.cursor     = '';
    document.body.style.userSelect = '';
  }

  handle.addEventListener('mousedown',  e => { e.preventDefault(); startDrag(e.clientX, e.clientY); });
  document.addEventListener('mousemove', e => doDrag(e.clientX, e.clientY));
  document.addEventListener('mouseup',   endDrag);
  handle.addEventListener('touchstart',  e => { e.preventDefault(); startDrag(e.touches[0].clientX, e.touches[0].clientY); }, {passive:false});
  document.addEventListener('touchmove', e => { if(dragging){ e.preventDefault(); doDrag(e.touches[0].clientX, e.touches[0].clientY); }}, {passive:false});
  document.addEventListener('touchend',  endDrag);
}

// ── Resize handle (right-panel / left-panel) ───────────────────────────────
(function(){
  const handle = document.getElementById('resize-handle');
  const right  = document.getElementById('right-panel');
  if (!handle || !right) return;
  let dragging = false, startX = 0, startW = 0;

  function startDrag(x) {
    dragging = true;
    startX   = x;
    startW   = right.offsetWidth;
    handle.classList.add('dragging');
    document.body.style.cursor     = 'col-resize';
    document.body.style.userSelect = 'none';
  }
  function doDrag(x) {
    if (!dragging) return;
    const w = Math.max(360, Math.min(900, startW - (x - startX)));
    right.style.width = w + 'px';
    // fit xterm si visible
    if (typeof sshFitTerm === 'function') sshFitTerm();
  }
  function endDrag() {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove('dragging');
    document.body.style.cursor     = '';
    document.body.style.userSelect = '';
  }

  handle.addEventListener('mousedown', e => { e.preventDefault(); startDrag(e.clientX); });
  document.addEventListener('mousemove', e => doDrag(e.clientX));
  document.addEventListener('mouseup', endDrag);

  handle.addEventListener('touchstart', e => { e.preventDefault(); startDrag(e.touches[0].clientX); }, {passive:false});
  document.addEventListener('touchmove',  e => { if(dragging) { e.preventDefault(); doDrag(e.touches[0].clientX); } }, {passive:false});
  document.addEventListener('touchend', endDrag);
})();

makeResizeHandle('resize-explorer', document.getElementById('vscode-explorer'),  'h', 120, 400, false);
makeResizeHandle('resize-ctx-chat', document.querySelector('#right-panel > div:first-child'), 'h', 150, 600, false);

// ── NevaCoder Settings ────────────────────────────────────────────────────────
const NEV_OPTS_KEY = 'nev-coder-opts';
let nevOpts = {markdown:true,autotitle:true,codectx:true,autoscroll:true,timestamps:false,codelimit:2000,fontsize:12,density:'normal'};
try { Object.assign(nevOpts, JSON.parse(localStorage.getItem(NEV_OPTS_KEY)||'{}')); } catch(e) {}
function saveNevOpts() { localStorage.setItem(NEV_OPTS_KEY, JSON.stringify(nevOpts)); }

function toggleNevSettings() {
  const p = document.getElementById('nev-settings-panel');
  if (!p) return;
  const open = p.style.display !== 'none';
  p.style.display = open ? 'none' : 'block';
  if (!open) syncNevUI();
}

function syncNevUI() {
  ['markdown','autotitle','codectx','autoscroll','timestamps'].forEach(k => {
    const btn = document.getElementById('opt-'+k);
    if (!btn) return;
    btn.style.background = nevOpts[k] ? '#FF1744' : '#2a2d33';
    btn.querySelector('span').style.transform = nevOpts[k] ? 'translateX(15px)' : 'translateX(0)';
  });
  const fr = document.getElementById('nev-font-range');
  const fv = document.getElementById('nev-font-val');
  if (fr) fr.value = nevOpts.fontsize;
  if (fv) fv.textContent = nevOpts.fontsize + 'px';
  const dn = document.getElementById('nev-density');
  if (dn) dn.value = nevOpts.density;
  const cl = document.getElementById('nev-codelimit');
  if (cl) cl.value = nevOpts.codelimit;
}

function toggleNevOpt(k) {
  nevOpts[k] = !nevOpts[k];
  saveNevOpts();
  syncNevUI();
}

function applyNevFontSize(v) {
  nevOpts.fontsize = parseInt(v);
  saveNevOpts();
  const fv = document.getElementById('nev-font-val');
  if (fv) fv.textContent = v + 'px';
  const msgs = document.getElementById('ai-messages');
  if (!msgs) return;
  msgs.querySelectorAll('.ai-msg-body').forEach(el => el.style.fontSize = v + 'px');
  msgs.querySelectorAll('.font-mono.text-xs').forEach(el => el.style.fontSize = v + 'px');
}

function applyNevDensity(v) {
  nevOpts.density = v;
  saveNevOpts();
  const msgs = document.getElementById('ai-messages');
  if (!msgs) return;
  msgs.style.gap = v === 'compact' ? '2px' : v === 'spacieux' ? '16px' : '8px';
}

function exportConversation() {
  const msgs = document.getElementById('ai-messages');
  if (!msgs) return;
  let md = `# NevaCoder — Export\n\n`;
  Array.from(msgs.children).forEach(el => {
    const body = el.querySelector('.ai-msg-body');
    if (body) {
      md += `**NevaCoder:**\n` + body.innerText + `\n\n---\n\n`;
    } else {
      md += '**Vous:** ' + el.innerText.replace('▶ ','').trim() + '\n\n';
    }
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([md], {type:'text/markdown'}));
  a.download = 'nevacoder-' + Date.now() + '.md';
  a.click();
  toast('📤 Export téléchargé');
}

function copyAllChat() {
  const msgs = document.getElementById('ai-messages');
  if (!msgs) return;
  navigator.clipboard.writeText(msgs.innerText).then(() => toast('📋 Copié'));
}

function exportSessionJSON() {
  const data = localStorage.getItem(DEV_VAULT_HISTORY_KEY) || '[]';
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([data], {type:'application/json'}));
  a.download = 'nevacoder-session-' + Date.now() + '.json';
  a.click();
  toast('💾 Session exportée');
}

async function compressSession() {
  const msgs = document.getElementById('ai-messages');
  if (!msgs || msgs.children.length < 4) { toast('Session trop courte', true); return; }
  toggleNevSettings();
  toast('🗜 Compression en cours…');
  const text = msgs.innerText.slice(0, 4000);
  const thinkDiv = document.createElement('div');
  thinkDiv.className = 'fade-up bg-dark-800 border border-dark-border rounded-lg overflow-hidden text-xs';
  const body = document.createElement('div');
  body.className = 'ai-msg-body md-body';
  body.style.cssText = 'padding:8px 10px;color:#d1d5db;line-height:1.6;font-size:12px';
  body.innerHTML = '<span class="text-gray-500 animate-pulse">…</span>';
  thinkDiv.innerHTML = '<div style="padding:4px 10px;background:#141619;border-bottom:1px solid #2a2d33;font-size:10px;color:#9ca3af">🗜 Session compressée</div>';
  thinkDiv.appendChild(body);
  try {
    const r = await fetch('/api/chat', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({message: 'Résume cette conversation en 5 points clés max, en Markdown:\n\n' + text, no_memory: true})
    });
    if (!r.ok) { toast('Erreur ' + r.status, true); return; }
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let full = '', buf = '';
    msgs.innerHTML = '';
    msgs.appendChild(thinkDiv);
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += decoder.decode(value, {stream:true});
      const lines = buf.split('\n'); buf = lines.pop();
      let evt = '';
      for (const line of lines) {
        if (line.startsWith('event: ')) { evt = line.slice(7).trim(); continue; }
        if (line.startsWith('data: ') && evt === 'token') {
          try { const tok = JSON.parse(line.slice(6)); if (typeof tok === 'string') { full += tok; body.innerHTML = marked.parse(full); } } catch(e) {}
          evt = '';
        }
      }
    }
    if (!full) full = '…';
    body.innerHTML = marked.parse(full);
    body.querySelectorAll('pre code').forEach(b => hljs.highlightElement(b));
    aiHistory = [{role:'assistant', content: full}];
    saveDevVaultHistory();
    toast('Session compressée');
  } catch(e) { toast('Erreur compression', true); }
}

document.addEventListener('click', e => {
  const p = document.getElementById('nev-settings-panel');
  if (!p || p.style.display === 'none') return;
  if (!p.contains(e.target) && !e.target.closest('[onclick*="toggleNevSettings"]')) p.style.display = 'none';
});

function resetDevVaultPin() {
  if (!confirm('Réinitialiser le PIN DevSpace ?')) return;
  localStorage.removeItem(DEV_VAULT_PIN_KEY);
  toast('PIN réinitialisé');
}

// ── Close DevSpace ──────────────────────────────────────────────────────────
window.closeDevVault = function() {
  window.location.href = '/';
};

// ── Lint / Correcteur IA ─────────────────────────────────────────────────────
let lintDebounceTimer = null;
let lintEnabled = true;
let lintRunning = false;
let currentSuggestions = [];

// ── Problems Panel ──────────────────────────────────────────────────────────
let _problems = {};       // {filePath: [{line, col, severity, message, fix}]}
let _problemsTotal = 0;

function problemsActiveFilePath() {
  if (activeTabId && editorTabs.length) {
    const tab = editorTabs.find(t => t.id === activeTabId);
    return tab ? tab.filePath || tab.name : null;
  }
  return null;
}

function problemsRecord(filePath, markers) {
  if (!filePath) return;
  const probs = (markers || []).map(m => ({
    line: m.line || 1, col: m.col || 1,
    severity: m.severity || 4, message: m.message || '',
    fix: m.fix || null
  }));
  if (probs.length) _problems[filePath] = probs;
  else delete _problems[filePath];
  _problemsTotal = Object.values(_problems).reduce((s, a) => s + a.length, 0);
  problemsUpdateBadge();
  if (currentView === 'problems') problemsRenderPanel();
}

function problemsRemoveFile(filePath) {
  if (!filePath) return;
  delete _problems[filePath];
  _problemsTotal = Object.values(_problems).reduce((s, a) => s + a.length, 0);
  problemsUpdateBadge();
  if (currentView === 'problems') problemsRenderPanel();
}

function problemsRenderPanel() {
  const el = document.getElementById('problems-list');
  if (!el) return;
  const total = _problemsTotal;
  document.getElementById('problems-count').textContent = total + ' problème' + (total > 1 ? 's' : '');
  if (!total) {
    el.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#4b5563">Aucun problème détecté</div>';
    return;
  }
  const files = Object.keys(_problems).sort();
  let html = '';
  files.forEach(f => {
    const probs = _problems[f];
    html += `<div style="border-bottom:1px solid var(--cur-border)">
      <div onclick="problemsOpenFile('${escHtml(f)}',1,1)" style="display:flex;align-items:center;gap:6px;padding:5px 12px;cursor:pointer;font-size:11px;color:#9ca3af;font-family:Geist Mono,monospace;background:var(--cur-bg2);user-select:none" onmouseover="this.style.color='#e2e2e8'" onmouseout="this.style.color='#9ca3af'">
        <svg width="12" height="12" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="1.5"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
        <span style="flex:1;overflow:hidden;text-overflow:ellipsis">${escHtml(f)}</span>
        <span style="color:#6b7280;font-size:10px">(${probs.length})</span>
      </div>`;
    probs.forEach(p => {
      const col = p.severity === 8 ? '#ef4444' : '#f0c674';
      html += `<div onclick="problemsOpenFile('${escHtml(f)}',${p.line},${p.col})" style="display:flex;align-items:center;gap:8px;padding:3px 12px 3px 28px;cursor:pointer;font-size:11px;font-family:Geist Mono,monospace;color:#c2c2c8;user-select:none" onmouseover="this.style.background='var(--cur-bg3)'" onmouseout="this.style.background=''">
        <span style="width:7px;height:7px;border-radius:50%;background:${col};flex-shrink:0"></span>
        <span style="color:#6b7280;flex-shrink:0">L${p.line}:${p.col}</span>
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(p.message)}</span>
      </div>`;
    });
    html += '</div>';
  });
  el.innerHTML = html;
}

function problemsUpdateBadge() {
  const n = document.getElementById('nav-problems-badge');
  const a = document.getElementById('dv-act-problems-badge');
  const sb = document.getElementById('dv-sb-problems');
  if (n) { n.textContent = _problemsTotal; n.style.display = _problemsTotal ? 'inline' : 'none'; }
  if (a) { a.textContent = _problemsTotal; a.style.display = _problemsTotal ? 'flex' : 'none'; }
  if (sb) {
    const c = document.getElementById('dv-sb-problems-count');
    if (c) c.textContent = _problemsTotal;
    sb.style.display = _problemsTotal ? 'flex' : 'none';
  }
}

function problemsClearAll() {
  _problems = {};
  _problemsTotal = 0;
  problemsUpdateBadge();
  problemsRenderPanel();
  if (monacoEditor) monaco.editor.setModelMarkers(monacoEditor.getModel(), 'nevlint', []);
}

function problemsOpenFile(filePath, line, col) {
  const name = filePath.split('/').pop() || filePath;
  openFileByPath(filePath, name);
  setTimeout(() => {
    if (monacoEditor) {
      monacoEditor.revealLineInCenter(Math.max(1, line));
      monacoEditor.setPosition({ lineNumber: Math.max(1, line), column: col || 1 });
      monacoEditor.focus();
    }
  }, 200);
}

function lintGetLang() {
  const sel = document.getElementById('editor-lang');
  return sel ? sel.value : 'sh';
}

function lintSetState(state) {
  const btn = document.getElementById('lint-btn');
  const dot = document.getElementById('lint-dot');
  if (!btn || !dot) return;
  const states = {
    idle:    { dot: '#444',    title: 'Analyser (F7)' },
    running: { dot: '#f0c674', title: 'Analyse...'    },
    ok:      { dot: '#4ec9b0', title: 'Aucun problème'},
    warn:    { dot: '#f0c674', title: 'Avertissements'},
    error:   { dot: '#ff1744', title: 'Erreurs détectées'},
  };
  const s = states[state] || states.idle;
  dot.style.background = s.dot;
  btn.title = s.title;
  if (state === 'running') {
    dot.style.animation = 'pulse 1s infinite';
  } else {
    dot.style.animation = 'none';
  }
}

async function runLint(silent=false) {
  if (!lintEnabled || !monacoEditor || lintRunning) return;
  const code = monacoEditor.getValue();
  if (!code.trim() || code.length < 10) return;
  const lang = lintGetLang();
  lintRunning = true;
  lintSetState('running');
  try {
    const r = await fetch('/api/lint', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({code, lang})
    });
    const data = await r.json();
    lintApplyMarkers(data.markers || []);
    currentSuggestions = data.suggestions || [];
    problemsRecord(problemsActiveFilePath(), data.markers || []);
    const errs  = (data.markers||[]).filter(m => m.severity === 8).length;
    const warns = (data.markers||[]).filter(m => m.severity === 4).length;
    if (errs)       lintSetState('error');
    else if (warns) lintSetState('warn');
    else            lintSetState('ok');
    if (currentSuggestions.length > 0) lintShowPanel();
    else lintClosePanel();
  } catch(e) {
    lintSetState('idle');
    console.warn('lint error', e);
  } finally {
    lintRunning = false;
  }
}

function lintApplyMarkers(markers) {
  if (!monacoEditor) return;
  const model = monacoEditor.getModel();
  if (!model) return;
  const ms = markers.map(m => ({
    startLineNumber: m.line    || 1,
    startColumn:     m.col     || 1,
    endLineNumber:   m.endLine || m.line || 1,
    endColumn:       m.endCol  || 120,
    severity:        m.severity || 4,
    message:         m.message || '',
    source:          'NevAgent'
  }));
  monaco.editor.setModelMarkers(model, 'nevlint', ms);
}

function lintShowPanel() {
  const M = "'Geist Mono',monospace";
  const anchor = document.getElementById('lint-anchor');
  let panel = document.getElementById('lint-panel');
  if (!panel) {
    panel = document.createElement('div');
    panel.id = 'lint-panel';
    panel.style.cssText = 'width:100%;background:#0f1114;border-top:1px solid #1c1f24;max-height:180px;overflow-y:auto';
    if (anchor) anchor.appendChild(panel);
    else document.body.appendChild(panel);
  }
  const total = currentSuggestions.length;
  let html = `<div style="display:flex;align-items:center;justify-content:space-between;padding:5px 8px;border-bottom:1px solid #1c1f24;font-size:11px;font-family:${M}">
    <span style="display:flex;align-items:center;gap:5px">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#ff1744" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 1 7 7c0 2.5-1.5 4.5-3 6l-1 1H9l-1-1C6.5 13.5 5 11.5 5 9a7 7 0 0 1 7-7z"/></svg>
      <span style="color:#f0c674;font-weight:700;font-size:12px;letter-spacing:.3px">${total} SUGGESTION${total>1?'S':''}</span>
    </span>
    <button onclick="lintClosePanel()" style="background:none;border:none;color:#555;cursor:pointer;font-size:11px;padding:0;font-family:${M}" onmouseover="this.style.color='#aaa'" onmouseout="this.style.color='#555'">✕</button>
  </div>`;
  currentSuggestions.forEach((s, i) => {
    const col = (s.severity||4) === 8 ? '#ff5252' : '#f0c674';
    html += `<div style="padding:5px 8px;border-bottom:1px solid #1c1f24;font-size:11px;font-family:${M}">
      <div style="display:flex;align-items:baseline;gap:6px;margin-bottom:3px">
        <span style="color:${col};font-weight:700;flex-shrink:0">L${s.line}</span>
        <span style="color:#9ca3af;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1">${escHtml(s.message)}</span>
      </div>
      ${s.fix ? `<div style="color:#7db8f7;background:#0a0b0d;padding:2px 6px;border-radius:3px;margin-bottom:4px;white-space:pre;overflow-x:auto;font-size:11px;font-family:${M}">${escHtml(s.fix)}</div>` : ''}
      <div style="display:flex;gap:10px">
        <button onclick="lintApplyFix(${i})" style="background:none;border:1px solid #4ec9b040;color:#4ec9b0;cursor:pointer;font-size:11px;font-family:${M};padding:1px 7px;border-radius:3px;transition:border-color .15s" onmouseover="this.style.borderColor='#4ec9b0'" onmouseout="this.style.borderColor='#4ec9b040'">✓ appliquer</button>
        <button onclick="lintIgnoreFix(${i})" style="background:none;border:1px solid #2a2d33;color:#6b7280;cursor:pointer;font-size:11px;font-family:${M};padding:1px 7px;border-radius:3px;transition:border-color .15s" onmouseover="this.style.borderColor='#555'" onmouseout="this.style.borderColor='#2a2d33'">ignorer</button>
      </div>
    </div>`;
  });
  panel.innerHTML = html;
  panel.style.display = 'block';
}

function lintClosePanel() {
  const p = document.getElementById('lint-panel');
  if (p) p.style.display = 'none';
}

function lintApplyFix(i) {
  const s = currentSuggestions[i];
  if (!s || !monacoEditor) return;
  const model = monacoEditor.getModel();
  if (!model) return;
  const ln = Math.min(s.line, model.getLineCount());
  model.pushEditOperations([], [{
    range: new monaco.Range(ln, 1, ln, model.getLineMaxColumn(ln)),
    text: s.fix || ''
  }], () => null);
  currentSuggestions.splice(i, 1);
  currentSuggestions.length === 0 ? lintClosePanel() : lintShowPanel();
  toast('✓ Fix appliqué — ligne ' + ln);
}

function lintIgnoreFix(i) {
  currentSuggestions.splice(i, 1);
  currentSuggestions.length === 0 ? lintClosePanel() : lintShowPanel();
}

function lintToggle() {
  lintEnabled = !lintEnabled;
  if (!lintEnabled) {
    if (monacoEditor) monaco.editor.setModelMarkers(monacoEditor.getModel(), 'nevlint', []);
    lintClosePanel();
    lintSetState('idle');
  }
}

function lintHook() {
  if (!monacoEditor) return;
  monacoEditor.onDidChangeModelContent(() => {
    if (!lintEnabled) return;
    clearTimeout(lintDebounceTimer);
    lintDebounceTimer = setTimeout(() => runLint(true), 2500);
  });
}

// ── DevSpace VSCode Menu ─────────────────────────────────────────────────────
function dvToggleMenu(el) {
  const wasOpen = el.classList.contains('open');
  document.querySelectorAll('.dv-menu-item').forEach(m => m.classList.remove('open'));
  if (!wasOpen) el.classList.add('open');
}
document.addEventListener('click', e => {
  if (!e.target.closest('.dv-menu-item')) document.querySelectorAll('.dv-menu-item').forEach(m => m.classList.remove('open'));
});
function dvClose() { document.querySelectorAll('.dv-menu-item').forEach(m => m.classList.remove('open')); }

function dvCmd(cmd) {
  if (monacoEditor) monacoEditor.trigger('keyboard', cmd, null);
  dvClose();
}
function dvCut()  { monacoEditor && monacoEditor.trigger('keyboard','editor.action.clipboardCutAction',null); dvClose(); }
function dvCopy() { monacoEditor && monacoEditor.trigger('keyboard','editor.action.clipboardCopyAction',null); dvClose(); }

function dvNewFile() { newEditorTab(); dvClose(); }

function dvOpenFile() {
  dvClose();
  const inp = document.createElement('input');
  inp.type = 'file';
  inp.accept = '.sh,.bash,.py,.js,.ts,.html,.css,.json,.yaml,.yml,.sql,.md,.txt,.conf,.toml,.xml,.env,.log,.csv,.pdf';
  inp.onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    const ext = f.name.split('.').pop().toLowerCase();
    if (ext === 'pdf') { toast('PDF : aperçu non supporté', true); return; }
    const text = await f.text();
    newEditorTab(f.name, document.getElementById('file-type').value, text);
    dvUpdateBreadcrumb(f.name);
    dvAddRecent(f.name);
  };
  inp.click();
}

function dvSaveAs() {
  dvClose();
  const name = prompt('Nom du fichier :', document.getElementById('file-name').value || 'untitled.sh');
  if (!name) return;
  document.getElementById('file-name').value = name;
  renameActiveTab(name);
  dvUpdateBreadcrumb(name);
  saveFile();
}

function dvCloseFile() {
  dvClose();
  const tab = editorTabs.find(t => t.id === activeTabId);
  if (tab) closeTab(tab.id);
}

let dvAutoSave = false, dvAutoTimer = null;
function dvToggleAutoSave() {
  dvAutoSave = !dvAutoSave;
  document.getElementById('dv-autosave-chk').textContent = dvAutoSave ? '✓' : '';
  const ind = document.getElementById('autosave-indicator');
  if (dvAutoSave) {
    if(ind) ind.classList.remove('hidden');
    dvAutoTimer = setInterval(() => {
      const name = document.getElementById('file-name').value.trim();
      if (name && name !== 'nouveau.sh') saveFile(true);
    }, 30000);
  } else {
    if(ind) ind.classList.add('hidden');
    clearInterval(dvAutoTimer);
  }
  dvClose();
}

let dvRecents = JSON.parse(localStorage.getItem('dv-recents') || '[]');
function dvAddRecent(name) {
  dvRecents = [name, ...dvRecents.filter(n=>n!==name)].slice(0,8);
  localStorage.setItem('dv-recents', JSON.stringify(dvRecents));
  dvRenderRecents();
}
function dvRenderRecents() {
  const el = document.getElementById('dv-recent-sub'); if(!el) return;
  el.innerHTML = dvRecents.length
    ? dvRecents.map(n=>`<div class="dv-dd-item" onclick="dvClose();openFileByPath(${JSON.stringify(n)},${JSON.stringify(n.split('/').pop())})">${n}</div>`).join('')
    : '<div class="dv-dd-item disabled">Aucun récent</div>';
}
dvRenderRecents();

let dvWordWrap = false, dvWhitespace = false;
function dvToggleWordWrap() {
  dvWordWrap = !dvWordWrap;
  if(monacoEditor) monacoEditor.updateOptions({wordWrap: dvWordWrap?'on':'off'});
  dvClose();
}
function dvToggleWhitespace() {
  dvWhitespace = !dvWhitespace;
  if(monacoEditor) monacoEditor.updateOptions({renderWhitespace: dvWhitespace?'all':'none'});
  dvClose();
}
let dvFontSize = 14;
function dvZoom(dir) {
  if(dir===0) dvFontSize=14;
  else dvFontSize = Math.max(9, Math.min(26, dvFontSize+dir));
  if(monacoEditor) monacoEditor.updateOptions({fontSize: dvFontSize});
  dvClose();
}

function dvRunFile() {
  dvClose();
  const name = document.getElementById('file-name').value;
  const ext = name.split('.').pop().toLowerCase();
  const cmd = ext==='py'?`python3 ${name}`:ext==='js'?`node ${name}`:ext==='ts'?`ts-node ${name}`:ext==='rb'?`ruby ${name}`:`bash ${name}`;
  if (_sshConnected && _sshTerm) {
    // Si SSH connecté, envoyer directement au terminal
    sshSend(cmd + '\n');
    const sshPanel = document.getElementById('ssh-right-panel');
    if (sshPanel && sshPanel.style.display !== 'flex') sshTogglePanel();
    toast('▶ ' + cmd);
  } else {
    // Sinon, utiliser le panel Run & Output
    const runLangEl = document.getElementById('run-lang');
    if (runLangEl) {
      if (ext==='py') runLangEl.value = 'python';
      else if (ext==='js') runLangEl.value = 'node';
      else runLangEl.value = 'bash';
    }
    setView('run');
    toast('▶ ' + cmd + ' (panel Run)');
    setTimeout(runCode, 100);
  }
}

function dvUpdateBreadcrumb(name) {
  const el = document.getElementById('dv-bc-file'); if(el) el.textContent = name;
}
function dvUpdateStatusLang(lang) {
  const el = document.getElementById('dv-sb-lang'); if(el) el.textContent = lang;
}
function dvUpdateStatusCursor(ln, col) {
  const el = document.getElementById('dv-sb-cursor'); if(el) el.textContent = `Ln ${ln}, Col ${col}`;
}

document.addEventListener('keydown', e => {
  const dv = document.getElementById('dev-vault');
  if (!dv || !dv.classList.contains('dev-visible')) return;
  if (e.ctrlKey && e.key==='s')       { e.preventDefault(); saveFile(); }
  if (e.ctrlKey && e.key==='n')       { e.preventDefault(); dvNewFile(); }
  if (e.ctrlKey && e.key==='o')       { e.preventDefault(); dvOpenFile(); }
  if (e.ctrlKey && e.key==='=')       { e.preventDefault(); dvZoom(1); }
  if (e.ctrlKey && e.key==='-')       { e.preventDefault(); dvZoom(-1); }
  if (e.ctrlKey && e.key==='0')       { e.preventDefault(); dvZoom(0); }
  if (e.ctrlKey && e.key==='1')       { e.preventDefault(); setView('editor'); }
  if (e.ctrlKey && e.key==='2')       { e.preventDefault(); setView('files'); }
  if (e.ctrlKey && e.key==='3')       { e.preventDefault(); setView('terminal'); }
  if (e.ctrlKey && e.key==='4')       { e.preventDefault(); setView('diff'); }
  if (e.ctrlKey && e.key==='5')       { e.preventDefault(); setView('todo'); }
  if (e.ctrlKey && e.key==='6')       { e.preventDefault(); setView('snippets'); }
  if (e.ctrlKey && e.key==='7')       { e.preventDefault(); setView('regex'); }
  if (e.ctrlKey && e.key==='8')       { e.preventDefault(); setView('run'); }
  if (e.ctrlKey && e.key==='9')       { e.preventDefault(); setView('history'); }
  if (e.ctrlKey && e.shiftKey && e.key==='S') { e.preventDefault(); dvSaveAs(); }
  if (e.ctrlKey && e.shiftKey && e.key==='W') { e.preventDefault(); dvCloseFile(); }
  if (e.key==='F5')                   { e.preventDefault(); dvRunFile(); }
  if (e.key==='F9')                   { e.preventDefault(); aiCorrect(); }
  if (e.key==='F7')                   { e.preventDefault(); runLint(); }
  if (e.key==='Escape')               { closeDevVault(); }
});

// ── Nav repères ──────────────────────────────────────────────────────────────
let _navIdx = -1;
function _getUserRows() {
  return Array.from(document.querySelectorAll('#messages .msg-row.flex.justify-end'));
}
function msgNavPrev() {
  const rows = _getUserRows(); if (!rows.length) return;
  _navIdx = _navIdx <= 0 ? rows.length - 1 : _navIdx - 1;
  rows[_navIdx].scrollIntoView({behavior:'smooth', block:'center'});
  _updateNavCounter(rows.length);
}
function msgNavNext() {
  const rows = _getUserRows(); if (!rows.length) return;
  _navIdx = _navIdx >= rows.length - 1 ? 0 : _navIdx + 1;
  rows[_navIdx].scrollIntoView({behavior:'smooth', block:'center'});
  _updateNavCounter(rows.length);
}
function _updateNavCounter(total) {
  const el = document.getElementById('msg-nav-counter');
  if (el) el.textContent = (_navIdx+1)+'/'+total;
}
function _updateNavVisibility() {
  const msgs = document.getElementById('messages');
  const rows = _getUserRows();
  const nav = document.getElementById('msg-nav');
  const btn = document.getElementById('scroll-to-bottom');
  const atBottom = msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 80;
  if (nav) nav.style.display = rows.length > 1 ? 'flex' : 'none';
  if (btn) btn.style.display = atBottom ? 'none' : 'flex';
}
document.addEventListener('DOMContentLoaded', () => {
  const msgs = document.getElementById('messages');
  if (msgs) { msgs.addEventListener('scroll', _updateNavVisibility); msgs.addEventListener('scroll', trackUserScroll, {passive:true}); }
});

// ── setView étendu ───────────────────────────────────────────────────────────
const _dvViews = ['editor','terminal','files','diff','todo','snippets','regex','stats','mdpreview','history','findreplace','search','problems','git','run'];
function setView(v) {
  _setViewBase(v);
  _dvViews.forEach(id => {
    const p = document.getElementById('panel-'+id);
    const n = document.getElementById('nav-'+id);
    const a = document.getElementById('dv-act-'+id);
    if (p) { p.classList.remove('active'); p.style.display='none'; }
    if (n) { n.style.background='transparent'; n.style.color='#e2e2e8'; n.style.border='none'; n.style.boxShadow='none'; n.style.fontWeight='500'; }
    if (a) { a.style.background='transparent'; a.style.color='#9090a8'; const ind=a.querySelector('.dv-act-indicator'); if(ind) ind.style.display='none'; }
  });
  const panel = document.getElementById('panel-'+v);
  const nav = document.getElementById('nav-'+v);
  const act = document.getElementById('dv-act-'+v);
  if (panel) { panel.classList.add('active'); panel.style.display='flex'; }
  if (nav) { nav.style.background='var(--cur-accent-dim)'; nav.style.color='var(--cur-accent)'; }
  if (act) { act.style.background='var(--cur-accent-dim)'; act.style.color='var(--cur-accent)'; const ind=act.querySelector('.dv-act-indicator'); if(ind) ind.style.display='block'; }
  if (v==='mdpreview') refreshMdPreview();
  if (v==='stats') computeStats();
  if (v==='git') fetchGitStatus();
  if (v==='search') { const inp = document.getElementById('gs-query'); if (inp) setTimeout(() => inp.focus(), 100); }
  if (v==='problems') problemsRenderPanel();
  if (v==='run') document.getElementById('run-output').innerHTML='<div style="color:#3a3a3f;font-size:11px">Prêt — sélectionne un langage et clique &#9654; Exécuter</div>';
  if (v==='todo') scanTodos();
  if (v==='history') renderSnapshots();
}

// ── 1. DIFF VIEWER ────────────────────────────────────────────────────────────
function runDiff() {
  const a = document.getElementById('diff-a').value.split('\n');
  const b = document.getElementById('diff-b').value.split('\n');
  const out = document.getElementById('diff-output');
  let html = '';
  const max = Math.max(a.length, b.length);
  for (let i = 0; i < max; i++) {
    const la = a[i] ?? '';
    const lb = b[i] ?? '';
    if (la === lb) {
      html += `<div style="padding:1px 8px;color:#5a5a62"> ${escDiff(la)}</div>`;
    } else {
      if (la !== undefined) html += `<div style="padding:1px 8px;background:rgba(239,68,68,.12);color:#f87171">- ${escDiff(la)}</div>`;
      if (lb !== undefined) html += `<div style="padding:1px 8px;background:rgba(34,197,94,.1);color:#86efac">+ ${escDiff(lb)}</div>`;
    }
  }
  out.innerHTML = html || '<div style="color:#5a5a62;padding:8px">Aucune différence</div>';
}
function escDiff(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

// ── 2. TODO TRACKER ───────────────────────────────────────────────────────────
function scanTodos() {
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const lines = code.split('\n');
  const tags = ['TODO','FIXME','HACK','NOTE','BUG','XXX'];
  const found = [];
  lines.forEach((l, i) => {
    tags.forEach(t => { if (l.toUpperCase().includes(t)) found.push({line:i+1, tag:t, text:l.trim()}); });
  });
  const el = document.getElementById('todo-list');
  if (!found.length) { el.innerHTML='<div style="color:#5a5a62;padding:12px;font-family:Geist Mono,monospace;font-size:11px">Aucun TODO trouvé</div>'; return; }
  const colors = {TODO:'#a78bfa',FIXME:'#f87171',HACK:'#fb923c',NOTE:'#60a5fa',BUG:'#ef4444',XXX:'#facc15'};
  el.innerHTML = found.map(f=>`<div style="display:flex;align-items:start;gap:8px;padding:6px 8px;border-bottom:1px solid var(--cur-border);cursor:pointer" onclick="monacoEditor&&monacoEditor.revealLineInCenter(${f.line})">
    <span style="font-size:10px;font-weight:700;color:${colors[f.tag]||'#a78bfa'};font-family:Geist Mono,monospace;flex-shrink:0;padding-top:1px">${f.tag}</span>
    <span style="font-size:11px;color:#c2c2c8;font-family:Geist Mono,monospace;flex:1;word-break:break-all">${escDiff(f.text)}</span>
    <span style="font-size:10px;color:#3a3a3f;flex-shrink:0">L${f.line}</span>
  </div>`).join('');
}

// ── 3. SNIPPETS ───────────────────────────────────────────────────────────────
let _snippets = JSON.parse(localStorage.getItem('dv-snippets')||'[]');
function saveSnippets() { localStorage.setItem('dv-snippets', JSON.stringify(_snippets)); }
function renderSnippets(list) {
  const el = document.getElementById('snippets-list');
  if (!list.length) { el.innerHTML='<div style="color:#5a5a62;padding:12px;font-family:Geist Mono,monospace;font-size:11px">Aucun snippet</div>'; return; }
  el.innerHTML = list.map((s,i)=>`<div style="margin-bottom:6px;background:var(--cur-bg3);border:1px solid var(--cur-border);border-radius:6px;overflow:hidden">
    <div style="display:flex;align-items:center;padding:5px 8px;border-bottom:1px solid var(--cur-border)">
      <span style="font-size:11px;font-weight:600;color:#c2c2c8;flex:1">${escDiff(s.name)}</span>
      <button onclick="insertSnippet(${i})" style="font-size:10px;padding:2px 7px;border-radius:4px;background:var(--cur-accent-dim);border:none;color:var(--cur-accent);cursor:pointer;margin-right:4px">Insérer</button>
      <button onclick="deleteSnippet(${i})" style="font-size:10px;padding:2px 7px;border-radius:4px;background:rgba(239,68,68,.1);border:none;color:#f87171;cursor:pointer">✕</button>
    </div>
    <pre style="margin:0;padding:6px 8px;font-size:10.5px;color:#9a9aa0;font-family:Geist Mono,monospace;overflow-x:auto;max-height:60px">${escDiff(s.code)}</pre>
  </div>`).join('');
}
function filterSnippets(q) { renderSnippets(q ? _snippets.filter(s=>s.name.toLowerCase().includes(q.toLowerCase())) : _snippets); }
function addSnippet() {
  const name = prompt('Nom du snippet:'); if (!name) return;
  const code = monacoEditor ? monacoEditor.getModel().getValueInRange(monacoEditor.getSelection()) || monacoEditor.getValue() : '';
  _snippets.push({name, code}); saveSnippets(); renderSnippets(_snippets);
}
function insertSnippet(i) { if (monacoEditor) monacoEditor.trigger('','type',{text:_snippets[i].code}); }
function deleteSnippet(i) { _snippets.splice(i,1); saveSnippets(); renderSnippets(_snippets); }
renderSnippets(_snippets);

// ── 4. REGEX TESTER ───────────────────────────────────────────────────────────
function testRegex() {
  const pat = document.getElementById('regex-pattern').value;
  const flags = document.getElementById('regex-flags').value;
  const text = document.getElementById('regex-input').value;
  const status = document.getElementById('regex-status');
  const out = document.getElementById('regex-output');
  if (!pat) { status.textContent=''; out.innerHTML=''; return; }
  try {
    const re = new RegExp(pat, flags);
    const matches = [...text.matchAll(new RegExp(pat, flags.includes('g')?flags:flags+'g'))];
    status.textContent = `${matches.length} correspondance(s)`;
    status.style.color = matches.length ? 'var(--cur-accent)' : '#f87171';
    out.innerHTML = matches.map(m=>`<div style="padding:3px 8px;border-bottom:1px solid var(--cur-border)">
      <span style="color:var(--cur-accent)">${escDiff(m[0])}</span>
      <span style="color:#3a3a3f;font-size:10px"> @ pos ${m.index}</span>
      ${m.slice(1).map((g,i)=>`<span style="color:#9a9aa0;font-size:10px"> groupe${i+1}:${escDiff(g??'')}</span>`).join('')}
    </div>`).join('') || '<div style="color:#5a5a62;padding:8px">Aucune correspondance</div>';
  } catch(e) { status.textContent = e.message; status.style.color='#f87171'; out.innerHTML=''; }
}

// ── 5. CODE STATS ─────────────────────────────────────────────────────────────
function computeStats() {
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const lines = code.split('\n');
  const blank = lines.filter(l=>!l.trim()).length;
  const comments = lines.filter(l=>/^\s*(\/\/|#|\/\*|\*)/.test(l)).length;
  const funcs = (code.match(/function\s+\w+|def\s+\w+|=>\s*{|\w+\s*=\s*function/g)||[]).length;
  const words = code.trim() ? code.trim().split(/\s+/).length : 0;
  const chars = code.length;
  const el = document.getElementById('stats-output');
  const stat = (label, val, color='#c2c2c8') =>
    `<div style="background:var(--cur-bg3);border:1px solid var(--cur-border);border-radius:8px;padding:10px 12px">
      <div style="font-size:10px;color:#5a5a62;font-family:Geist Mono,monospace;text-transform:uppercase;letter-spacing:.06em;margin-bottom:4px">${label}</div>
      <div style="font-size:20px;font-weight:700;color:${color};font-family:Geist Mono,monospace">${val}</div>
    </div>`;
  el.innerHTML =
    stat('Lignes totales', lines.length, 'var(--cur-accent)') +
    stat('Lignes vides', blank) +
    stat('Commentaires', comments, '#60a5fa') +
    stat('Fonctions', funcs, '#86efac') +
    stat('Mots', words) +
    stat('Caractères', chars) +
    stat('Taille', chars > 1024 ? (chars/1024).toFixed(1)+'KB' : chars+'B', '#fb923c') +
    stat('Complexité', funcs > 10 ? '🔴 Élevée' : funcs > 5 ? '🟡 Moyenne' : '🟢 Faible');
}

// ── 6. MARKDOWN PREVIEW ───────────────────────────────────────────────────────
function refreshMdPreview() {
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const el = document.getElementById('md-preview-output');
  if (window.marked) el.innerHTML = marked.parse(code);
  else el.innerHTML = '<div style="color:#5a5a62;font-size:11px">marked.js non disponible</div>';
}

// ── 7. FILE HISTORY ───────────────────────────────────────────────────────────
let _snapshots = JSON.parse(localStorage.getItem('dv-snapshots')||'[]');
function snapshotFile() {
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const name = document.getElementById('file-name').value || 'fichier';
  const snap = {name, code, time: new Date().toLocaleString('fr-FR'), id: Date.now()};
  _snapshots.unshift(snap);
  if (_snapshots.length > 20) _snapshots = _snapshots.slice(0,20);
  localStorage.setItem('dv-snapshots', JSON.stringify(_snapshots));
  renderSnapshots();
  toast('📸 Snapshot sauvegardé');
}
function renderSnapshots() {
  const el = document.getElementById('history-snapshots');
  if (!_snapshots.length) { el.innerHTML='<div style="color:#5a5a62;padding:12px;font-family:Geist Mono,monospace;font-size:11px">Aucun snapshot</div>'; return; }
  el.innerHTML = _snapshots.map((s,i)=>`<div style="margin-bottom:4px;background:var(--cur-bg3);border:1px solid var(--cur-border);border-radius:6px;padding:7px 10px;display:flex;align-items:center;gap:8px">
    <div style="flex:1">
      <div style="font-size:11px;font-weight:600;color:#c2c2c8;font-family:Geist Mono,monospace">${escDiff(s.name)}</div>
      <div style="font-size:10px;color:#5a5a62">${s.time} — ${s.code.split('\n').length} lignes</div>
    </div>
    <button onclick="restoreSnapshot(${i})" style="font-size:10px;padding:2px 7px;border-radius:4px;background:var(--cur-accent-dim);border:none;color:var(--cur-accent);cursor:pointer">Restaurer</button>
    <button onclick="deleteSnapshot(${i})" style="font-size:10px;padding:2px 7px;border-radius:4px;background:rgba(239,68,68,.1);border:none;color:#f87171;cursor:pointer">✕</button>
  </div>`).join('');
}
function restoreSnapshot(i) { if (monacoEditor) monacoEditor.setValue(_snapshots[i].code); toast('↩ Snapshot restauré'); }
function deleteSnapshot(i) { _snapshots.splice(i,1); localStorage.setItem('dv-snapshots',JSON.stringify(_snapshots)); renderSnapshots(); }
renderSnapshots();

// ── 8. FIND & REPLACE GLOBAL ─────────────────────────────────────────────────
function frFind() {
  const q = document.getElementById('fr-find').value.trim(); if (!q) return;
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const lines = code.split('\n');
  const results = [];
  lines.forEach((l,i) => { if (l.includes(q)) results.push({line:i+1, text:l.trim()}); });
  const el = document.getElementById('fr-results');
  const safeQ = escDiff(q);
  el.innerHTML = results.length
    ? `<div style="color:#5a5a62;font-size:10px;padding:4px 0;font-family:Geist Mono,monospace">${results.length} résultat(s)</div>` +
      results.map(r=>{
        const safeTxt = escDiff(r.text);
        const highlighted = safeTxt.split(safeQ).join(`<mark style="background:rgba(var(--cur-accent-rgb),.3);color:var(--cur-accent);border-radius:2px">${safeQ}</mark>`);
        return `<div style="padding:4px 0;border-bottom:1px solid var(--cur-border);cursor:pointer;font-family:Geist Mono,monospace" onclick="monacoEditor&&monacoEditor.revealLineInCenter(${r.line})">
          <span style="color:#5a5a62;font-size:10px;margin-right:6px">L${r.line}</span>
          <span style="font-size:11px;color:#c2c2c8">${highlighted}</span>
        </div>`;
      }).join('')
    : '<div style="color:#5a5a62;padding:8px;font-family:Geist Mono,monospace;font-size:11px">Aucun résultat</div>';
}
function frReplaceAll() {
  const q = document.getElementById('fr-find').value; if (!q) return;
  const r = document.getElementById('fr-replace').value;
  if (!monacoEditor) return;
  const code = monacoEditor.getValue();
  const count = (code.split(q).length - 1);
  if (count === 0) { toast('Aucune occurrence trouvée'); return; }
  const model = monacoEditor.getModel();
  const newCode = code.split(q).join(r);
  model.pushEditOperations([], [{
    range: model.getFullModelRange(),
    text: newCode
  }], () => null);
  toast(`↺ ${count} remplacement(s) effectué(s)`);
  frFind();
}

// ── 10. RUN & OUTPUT ──────────────────────────────────────────────────────────
async function runCode() {
  const code = monacoEditor ? monacoEditor.getValue() : '';
  const lang = document.getElementById('run-lang').value;
  const out = document.getElementById('run-output');
  out.innerHTML = '<div style="color:#5a5a62;font-family:Geist Mono,monospace;font-size:11px">⏳ Exécution...</div>';
  try {
    const r = await fetch('/api/run', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({code, lang})
    });
    if (!r.ok) throw new Error('API non disponible (HTTP ' + r.status + ')');
    const data = await r.json();
    const stdout = data.stdout || '';
    const stderr = data.stderr || '';
    out.innerHTML =
      (stdout ? '<div style="color:#86efac;font-size:10px;margin-bottom:4px;font-family:Geist Mono,monospace">stdout</div><div style="color:#c2c2c8">' + escDiff(stdout) + '</div>' : '') +
      (stderr ? '<div style="color:#f87171;font-size:10px;margin-top:8px;margin-bottom:4px;font-family:Geist Mono,monospace">stderr</div><div style="color:#f87171">' + escDiff(stderr) + '</div>' : '') +
      (!stdout && !stderr ? '<div style="color:#5a5a62;font-size:11px">Aucune sortie</div>' : '');
  } catch(e) {
    out.innerHTML = '<div style="color:#f87171;font-family:Geist Mono,monospace;font-size:11px">Erreur : ' + e.message + '<br><br>Connectez un endpoint POST /api/run → {code, lang} → {stdout, stderr}</div>';
  }
}
// ── 9. GIT (status, add, commit, push, pull, log, branch) ─────────────────
let _gitTab = 'changes';
let _gitLoading = false;
let _gitData = null;

function gitToggleTab(tab) {
  _gitTab = tab;
  document.querySelectorAll('.git-tab').forEach(el => {
    const isActive = el.dataset.gitTab === tab;
    el.style.background = isActive ? 'var(--cur-accent-dim)' : 'transparent';
    el.style.color = isActive ? 'var(--cur-accent)' : '#6b7280';
  });
  gitRenderTab();
}

function gitRenderTab() {
  const el = document.getElementById('git-panel-content');
  if (!el) return;
  const tips = {
    changes: gitRenderChanges,
    log: gitRenderLog,
    branches: gitRenderBranches
  };
  (tips[_gitTab] || gitRenderChanges)();
}

async function fetchGitStatus() {
  const ch = document.getElementById('git-panel-content');
  const branchEl = document.getElementById('git-branch-badge');
  const aheadEl = document.getElementById('git-ahead');
  const behindEl = document.getElementById('git-behind');
  const commitArea = document.getElementById('git-commit-area');
  try {
    const r = await fetch('/api/git-status');
    if (!r.ok) throw new Error('API non disponible');
    const d = await r.json();
    if (d.error === 'no_repo') {
      if (branchEl) branchEl.textContent = '—';
      if (aheadEl) { aheadEl.style.display = 'none'; }
      if (behindEl) { behindEl.style.display = 'none'; }
      if (commitArea) commitArea.style.display = 'none';
      if (ch) ch.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#4b5563">Pas de dépôt git.<br><span style="font-size:11px;color:#6b7280">Utilise le terminal pour faire <code style="background:var(--cur-bg3);padding:1px 4px;border-radius:3px">git init</code></span></div>';
      _gitData = d;
      return;
    }
    if (branchEl) { branchEl.textContent = d.branch || '—'; }
    if (aheadEl) { aheadEl.textContent = '↑' + (d.ahead || 0); aheadEl.style.display = d.ahead ? '' : 'none'; }
    if (behindEl) { behindEl.textContent = '↓' + (d.behind || 0); behindEl.style.display = d.behind ? '' : 'none'; }
    _gitData = d;
    if (_gitTab === 'changes') gitRenderChanges();
  } catch(e) {
    if (ch) ch.innerHTML = '<div style="padding:8px;font-size:11px;color:#5a5a62">API git non disponible</div>';
  }
}

function gitRenderChanges() {
  const el = document.getElementById('git-panel-content');
  if (!el) return;
  const d = _gitData || { changed: [] };
  if (!d.changed || !d.changed.length) {
    el.innerHTML = '<div style="padding:24px;text-align:center;font-size:12px;color:#4b5563">✓ Aucun changement</div>';
    document.getElementById('git-commit-area').style.display = 'none';
    return;
  }
  document.getElementById('git-commit-area').style.display = '';
  let html = '<div style="padding:4px 8px;display:flex;gap:6px;border-bottom:1px solid var(--cur-border)">' +
    '<button onclick="gitStageAll()" style="padding:3px 10px;border-radius:6px;font-size:11px;background:var(--cur-accent-dim);border:1px solid rgba(var(--cur-accent-rgb),.3);color:var(--cur-accent);cursor:pointer">+ Tout staguer</button>' +
    '<div style="flex:1"></div>' +
    '<span style="font-size:10px;color:#6b7280;padding:3px 0;font-family:Geist Mono,monospace">' + d.changed.length + ' fichier' + (d.changed.length>1?'s':'') + '</span></div>';
  d.changed.forEach(f => {
    const statusColors = { M: '#f0c674', A: '#4ade80', D: '#ef4444', '?': '#6b7280', R: '#58a6ff', C: '#58a6ff' };
    const statusLabels = { M: 'M', A: 'A', D: 'D', '?': '?', R: 'R', C: 'C' };
    const sc = statusColors[f.status] || '#6b7280';
    html += '<div style="display:flex;align-items:center;gap:6px;padding:4px 8px;font-size:11px;font-family:Geist Mono,monospace;color:#c2c2c8">' +
      '<span style="color:' + sc + ';font-weight:700;width:16px;flex-shrink:0">' + (statusLabels[f.status]||f.status) + '</span>' +
      '<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1">' + escHtml(f.path) + '</span>' +
      (f.staged ? '<span style="color:#4ade80;font-size:9px">✓</span>' : '');
    if (!f.staged) {
      html += '<button onclick="gitStageFile(\'' + escHtml(f.path) + '\')" style="background:none;border:1px solid var(--cur-border);color:#6b7280;cursor:pointer;font-size:9px;padding:1px 5px;border-radius:4px" onmouseover="this.style.color=\'#c2c2c8\'" onmouseout="this.style.color=\'#6b7280\'">+</button>';
    }
    html += '</div>';
  });
  el.innerHTML = html;
}

async function gitStageAll() {
  try {
    const r = await fetch('/api/git-add', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{"files":["."]}' });
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, 'error'); return; }
    fetchGitStatus();
    toast('✓ Tout staguer');
  } catch(e) { toast('❌ Erreur réseau', 'error'); }
}

async function gitStageFile(path) {
  try {
    const r = await fetch('/api/git-add', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({files:[path]}) });
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, 'error'); return; }
    fetchGitStatus();
  } catch(e) { toast('❌ Erreur réseau', 'error'); }
}

async function gitCommit() {
  const inp = document.getElementById('git-commit-msg');
  const msg = inp ? inp.value.trim() : '';
  if (!msg) { toast('❌ Message de commit requis', 'error'); return; }
  const btn = document.getElementById('git-commit-btn');
  if (btn) { btn.disabled = true; btn.textContent = 'Commit…'; }
  try {
    const r = await fetch('/api/git-commit', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:msg}) });
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, 'error'); if(btn){btn.disabled=false;btn.textContent='Commit';} return; }
    if (inp) inp.value = '';
    fetchGitStatus();
    toast('✓ Commit effectué');
  } catch(e) { toast('❌ Erreur réseau', 'error'); }
  if (btn) { btn.disabled = false; btn.textContent = 'Commit'; }
}

async function gitPush() {
  _gitLoading = true;
  const btn = document.getElementById('git-push-btn');
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="animate-pulse">⏳ Push…</span>'; }
  try {
    const r = await fetch('/api/git-push', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, 'error'); } else { toast('✓ Push effectué'); }
  } catch(e) { toast('❌ Erreur réseau', 'error'); }
  _gitLoading = false;
  if (btn) { btn.disabled = false; btn.textContent = 'Push'; }
}

async function gitPull() {
  _gitLoading = true;
  const btn = document.getElementById('git-pull-btn');
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="animate-pulse">⏳ Pull…</span>'; }
  try {
    const r = await fetch('/api/git-pull', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
    const d = await r.json();
    if (d.error) { toast('❌ ' + d.error, 'error'); } else { toast('✓ Pull effectué'); fetchGitStatus(); }
  } catch(e) { toast('❌ Erreur réseau', 'error'); }
  _gitLoading = false;
  if (btn) { btn.disabled = false; btn.textContent = 'Pull'; }
}

async function gitLog() {
  const el = document.getElementById('git-panel-content');
  if (!el) return;
  el.innerHTML = '<div style="padding:8px;font-size:11px;color:#5a5a62">Chargement…</div>';
  try {
    const r = await fetch('/api/git-log');
    if (!r.ok) throw new Error('API non disponible');
    const d = await r.json();
    el.innerHTML = '<pre style="font-size:11px;color:#c2c2c8;font-family:Geist Mono,monospace;white-space:pre-wrap;padding:8px;margin:0">' + escDiff(d.output||'Aucun commit') + '</pre>';
  } catch(e) {
    el.innerHTML = '<div style="padding:8px;font-size:11px;color:#5a5a62">API git non disponible</div>';
  }
}

async function gitBranches() {
  const el = document.getElementById('git-panel-content');
  if (!el) return;
  el.innerHTML = '<div style="padding:8px;font-size:11px;color:#5a5a62">Chargement…</div>';
  try {
    const r = await fetch('/api/git-branch');
    if (!r.ok) throw new Error('API non disponible');
    const d = await r.json();
    let html = '<div style="padding:4px 8px;font-size:10px;color:#6b7280;text-transform:uppercase;letter-spacing:.05em">Branches</div>';
    (d.branches||[]).forEach(b => {
      const isCurrent = b === d.current;
      html += '<div style="display:flex;align-items:center;gap:6px;padding:4px 8px;font-size:11px;font-family:Geist Mono,monospace;color:' + (isCurrent?'var(--cur-accent)':'#c2c2c8') + '">' +
        (isCurrent?'<span style="color:var(--cur-accent)">➤</span>':'<span style="color:transparent">•</span>') +
        '<span>' + escHtml(b) + '</span>' +
        (isCurrent?'<span style="font-size:9px;color:#6b7280;margin-left:4px">(courante)</span>':'') +
        '</div>';
    });
    el.innerHTML = html;
  } catch(e) {
    el.innerHTML = '<div style="padding:8px;font-size:11px;color:#5a5a62">API git non disponible</div>';
  }
}

// ── 11. MULTI-TERMINAL (xterm.js local) ──────────────────────────────────
let _terminals = {};      // {termId: {term, fit, pollTimer, running}}
let _activeTermId = null;
let _termCounter = 0;
let _termElCounter = 0;

function termCreateTab() {
  _termCounter++;
  const termId = 'term-' + _termCounter;
  // Create backend terminal
  fetch('/api/dev/terminal/start', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({term_id: termId})
  }).then(r => {
    if (!r.ok) { toast('❌ Erreur démarrage terminal', 'error'); return; }
    // Create xterm instance
    const container = document.getElementById('local-term-container');
    const placeholder = document.getElementById('local-term-placeholder');
    if (placeholder) placeholder.style.display = 'none';
    container.style.display = 'flex';

    _termElCounter++;
    const elId = 'local-xterm-' + _termElCounter;
    const el = document.createElement('div');
    el.id = elId;
    el.style.cssText = 'flex:1;overflow:hidden;display:' + (Object.keys(_terminals).length === 0 ? 'flex' : 'none');
    container.appendChild(el);

    const term = new Terminal({
      fontFamily: 'Geist Mono,monospace',
      fontSize: 13,
      lineHeight: 1.2,
      cursorBlink: true,
      cursorStyle: 'block',
      scrollback: 3000,
      theme: {background: '#000000', foreground: '#c9d1d9', cursor: '#c9d1d9',
        red: '#f85149', green: '#3fb950', yellow: '#d29922',
        blue: '#58a6ff', magenta: '#bc8cff', cyan: '#39c5cf'}
    });
    const fit = new FitAddon.FitAddon();
    term.loadAddon(fit);
    term.open(el);
    setTimeout(() => { try { fit.fit(); } catch(e) {} }, 50);

    // Store
    _terminals[termId] = { term, fit, pollTimer: null, running: true, elId };
    if (_activeTermId && _terminals[_activeTermId]) {
      _terminals[_activeTermId].term.element.style.display = 'none';
    }
    _activeTermId = termId;

    // Wire data
    term.focus();
    term.onData(data => termSend(termId, data));

    // Start poll
    setTimeout(() => {
      _terminals[termId].pollTimer = setInterval(() => termPoll(termId), 200);
    }, 500);

    // Add tab
    termAddTab(termId);
    termFit(termId);
    termSwitchTabs();
  }).catch(() => {
    toast('❌ Serveur inaccessible', 'error');
  });
}

function termAddTab(termId) {
  const bar = document.getElementById('term-tab-bar');
  if (!bar) return;
  const tab = document.createElement('div');
  tab.id = 'tab-' + termId;
  tab.className = 'term-tab';
  tab.dataset.termId = termId;
  tab.style.cssText = 'padding:4px 12px;font-size:11px;font-family:Geist Mono,monospace;cursor:pointer;border-right:1px solid #1c1f24;color:#6b7280;white-space:nowrap;display:flex;align-items:center;gap:6px;user-select:none';
  tab.innerHTML = '<span style="width:6px;height:6px;border-radius:50%;background:#22c55e;flex-shrink:0"></span>bash (' + _termCounter + ')' +
    '<span class="term-tab-close" style="font-size:14px;color:#4b5563;cursor:pointer;line-height:1;margin-left:2px" onclick="event.stopPropagation();termStop(\'' + termId + '\')">&times;</span>';
  tab.onclick = () => termSwitch(termId);
  bar.appendChild(tab);
}

function termSwitch(termId) {
  if (!_terminals[termId]) return;
  // Hide current
  if (_activeTermId && _terminals[_activeTermId]) {
    const curEl = document.getElementById(_terminals[_activeTermId].elId);
    if (curEl) curEl.style.display = 'none';
    const curTab = document.getElementById('tab-' + _activeTermId);
    if (curTab) curTab.style.color = '#6b7280';
  }
  // Show target
  _activeTermId = termId;
  const el = document.getElementById(_terminals[termId].elId);
  if (el) el.style.display = 'flex';
  const tab = document.getElementById('tab-' + termId);
  if (tab) tab.style.color = '#c2c2c8';
  setTimeout(() => termFit(termId), 100);
  _terminals[termId].term.focus();
}

function termSwitchTabs() {
  // Highlight active tab
  document.querySelectorAll('.term-tab').forEach(t => {
    t.style.color = t.dataset.termId === _activeTermId ? '#c2c2c8' : '#6b7280';
  });
}

async function termPoll(termId) {
  const t = _terminals[termId];
  if (!t || !t.running) return;
  try {
    const r = await fetch('/api/dev/terminal/read?term_id=' + encodeURIComponent(termId));
    if (!r.ok) return;
    const d = await r.json();
    if (d.output && t.term) t.term.write(d.output);
    if (!d.running && d.output === '') return;
    if (!d.running) {
      t.running = false;
      clearInterval(t.pollTimer);
      t.pollTimer = null;
      if (t.term) t.term.write('\r\n\x1b[31m[Terminal fermé]\x1b[0m\r\n');
    }
  } catch(e) {}
}

async function termSend(termId, data) {
  try {
    await fetch('/api/dev/terminal/send', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({term_id: termId, cmd: data})
    });
  } catch(e) {}
}

function termStop(termId) {
  const t = _terminals[termId];
  if (!t) return;
  clearInterval(t.pollTimer);
  t.pollTimer = null;
  fetch('/api/dev/terminal/stop', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({term_id: termId})
  }).catch(() => {});
  if (t.term) { try { t.term.dispose(); } catch(e) {} }
  delete _terminals[termId];

  // Remove tab
  const tab = document.getElementById('tab-' + termId);
  if (tab) tab.remove();
  // Remove el
  const el = document.getElementById(t.elId);
  if (el) el.remove();

  // Switch to next available
  const remaining = Object.keys(_terminals);
  if (remaining.length > 0) {
    termSwitch(remaining[0]);
  } else {
    _activeTermId = null;
    const placeholder = document.getElementById('local-term-placeholder');
    const container = document.getElementById('local-term-container');
    if (placeholder) placeholder.style.display = 'flex';
    if (container) container.style.display = 'flex';
  }
}

function termFit(termId) {
  const t = _terminals[termId];
  if (t && t.fit && t.term) {
    try { t.fit.fit(); } catch(e) {}
  }
}

// Fit active terminal on resize
window.addEventListener('resize', () => {
  if (_activeTermId) termFit(_activeTermId);
});

setInterval(() => {
  if (monacoEditor && document.getElementById('dev-vault').classList.contains('dev-visible')) {
    snapshotFile();
  }
}, 300000);

/* ─── Custom dropdowns logic ────────────────── */
function custToggle(name){
  const menu=document.getElementById('cust-'+name+'-menu');
  if(!menu)return;
  const hidden=menu.classList.contains('hidden');
  document.querySelectorAll('.cust-menu').forEach(m=>m.classList.add('hidden'));
  if(hidden){
    const btn=document.getElementById('cust-'+name+'-drop');
    if(btn){
      const r=btn.getBoundingClientRect();
      menu.style.position='fixed';
      menu.style.left=r.left+'px';
      menu.style.bottom=(window.innerHeight-r.top+10)+'px';
      menu.style.top='auto';
      menu.style.transform='none';
      menu.style.zIndex='9999';
      menu.style.minWidth='120px';
    }
    menu.classList.remove('hidden');
  }
}
function custPick(name,value,label){
  const lbl=document.getElementById('cust-'+name+'-label');
  const sel=document.getElementById(name+'-select');
  if(lbl){lbl.style.opacity='0';setTimeout(()=>{lbl.textContent=label;lbl.style.opacity='1'},120);}
  document.querySelectorAll('.cust-menu').forEach(m=>m.classList.add('hidden'));
  document.querySelectorAll('#cust-'+name+'-menu .cust-item').forEach(el=>{
    el.classList.toggle('active',el.textContent.trim()===label);
  });
  if(sel){sel.value=value;sel.dispatchEvent(new Event('change'));}
}
document.addEventListener('click',e=>{
  if(!e.target.closest('[id$="-drop"]')){
    document.querySelectorAll('.cust-menu').forEach(m=>m.classList.add('hidden'));
  }
});

/* ═══════════════════════════════════════════════
   GROUPES 3-4 JS — NevCoder
═══════════════════════════════════════════════ */

/* Ripple */
document.addEventListener('click',e=>{
  const btn=e.target.closest('button');
  if(!btn||btn.disabled)return;
  const rect=btn.getBoundingClientRect();
  const r=document.createElement('span');
  r.className='ripple';
  const size=Math.max(rect.width,rect.height);
  r.style.cssText=`width:${size}px;height:${size}px;left:${e.clientX-rect.left-size/2}px;top:${e.clientY-rect.top-size/2}px`;
  btn.appendChild(r);
  btn.classList.add('ripple-container');
  setTimeout(()=>{r.remove();if(!btn.querySelector('.ripple'))btn.classList.remove('ripple-container');},500);
});

/* Progress bar */
(function(){
  const bar=document.createElement('div');
  bar.id='nev-progress';
  document.body.appendChild(bar);
  window.nevProgress={
    start:()=>{bar.style.width='0%';bar.classList.add('active');setTimeout(()=>bar.style.width='70%',50)},
    done:()=>{bar.style.width='100%';setTimeout(()=>{bar.classList.remove('active');bar.style.width='0%'},400)},
  };
})();

/* Confettis */
function nevConfetti(){
  const colors=['#FF1744','#FF5252','#fff','#FFD600','#00E5FF'];
  for(let i=0;i<60;i++){
    const c=document.createElement('div');
    c.className='confetti-piece';
    c.style.cssText=`left:${Math.random()*100}vw;background:${colors[Math.floor(Math.random()*colors.length)]};animation-duration:${.8+Math.random()*1.5}s;animation-delay:${Math.random()*.4}s;width:${6+Math.random()*8}px;height:${6+Math.random()*8}px`;
    document.body.appendChild(c);
    setTimeout(()=>c.remove(),2500);
  }
}

/* Logo + Parallaxe + Icons */
document.addEventListener('DOMContentLoaded',()=>{
  const logo=document.querySelector('img[src*="Nevid"],img[src*="Logo"]');
  if(logo){
    logo.addEventListener('mouseenter',()=>logo.style.filter='drop-shadow(0 0 12px rgba(255,23,68,.8))');
    logo.addEventListener('mouseleave',()=>logo.style.filter='');
  }
  const es=document.getElementById('empty-state');
  if(es){
    document.addEventListener('mousemove',e=>{
      const x=(e.clientX/window.innerWidth-.5)*8;
      const y=(e.clientY/window.innerHeight-.5)*8;
      es.style.transform=`translate(${x}px,${y}px)`;
    });
  }
  document.querySelectorAll('#sidebar button svg,#sidebar a svg').forEach(svg=>{
    svg.parentElement.addEventListener('click',()=>{
      svg.classList.remove('icon-pop');
      void svg.offsetWidth;
      svg.classList.add('icon-pop');
      setTimeout(()=>svg.classList.remove('icon-pop'),300);
    });
  });
});

// © Marexsoft Corporation — Kouassi Marius
