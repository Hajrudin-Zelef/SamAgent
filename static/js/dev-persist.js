// DevSpace — Persistance Redis (tabs, curseur, état UI)
// (c) Marexsoft Corporation — Kouassi Marius

;(function() {
  'use strict'

  var SAVE_INTERVAL = 5000
  var MAX_CONTENT_KB = 500
  var RESTORE_DELAY = 1500

  // ── Sauvegarde ───────────────────────────────────────

  function captureState() {
    if (typeof editorTabs === 'undefined' || !Array.isArray(editorTabs)) return null

    var tabs = []
    for (var i = 0; i < editorTabs.length; i++) {
      var t = editorTabs[i]
      var content = t.content || ''
      var isLarge = content.length > MAX_CONTENT_KB * 1024
      tabs.push({
        name: t.name,
        ftype: t.ftype || 'scripts',
        content: isLarge ? '' : content,
        filePath: t.filePath || null,
        truncated: isLarge
      })
    }

    var cursor = { line: 1, col: 1 }
    if (typeof monacoEditor !== 'undefined' && monacoEditor) {
      try {
        var pos = monacoEditor.getPosition()
        if (pos) { cursor = { line: pos.lineNumber, col: pos.column } }
      } catch(e) {}
    }

    var expandedDirs = []
    if (typeof _treeExpanded !== 'undefined' && _treeExpanded instanceof Set) {
      expandedDirs = Array.from(_treeExpanded)
    }

    var activeIndex = 0
    if (typeof activeTabId !== 'undefined' && activeTabId && editorTabs.length > 0) {
      for (var i = 0; i < editorTabs.length; i++) {
        if (editorTabs[i].id === activeTabId) { activeIndex = i; break }
      }
    }

    return {
      version: 2,
      savedAt: new Date().toISOString(),
      tabs: tabs,
      activeTabIndex: activeIndex,
      cursor: cursor,
      expandedDirs: expandedDirs,
      activePanel: typeof currentView !== 'undefined' ? currentView : 'editor'
    }
  }

  function saveState() {
    var state = captureState()
    if (!state) return
    fetch('/api/dev/state', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(state)
    }).catch(function() {})
  }

  // ── Restauration ─────────────────────────────────────

  function restoreState() {
    var ready = function() {
      return typeof editorTabs !== 'undefined' &&
             typeof newEditorTab === 'function' &&
             typeof activateTab === 'function' &&
             typeof monacoEditor !== 'undefined' && monacoEditor &&
             typeof _treeExpanded !== 'undefined' &&
             typeof renderTree === 'function'
    }

    var tryRestore = function() {
      if (!ready()) {
        setTimeout(tryRestore, 500)
        return
      }

      fetch('/api/dev/state')
        .then(function(res) { return res.json() })
        .then(function(state) {
          if (!state || !state.tabs || state.tabs.length === 0) return

          var tabsData = state.tabs
          var results = []
          var pending = tabsData.length

          for (var i = 0; i < tabsData.length; i++) {
            (function(tabData) {
              var loadContent = function(content) {
                newEditorTab(tabData.name, tabData.ftype || 'scripts', content || '')
                var tabs = editorTabs
                var newTab = tabs[tabs.length - 1]
                if (newTab && tabData.filePath) {
                  newTab.filePath = tabData.filePath
                }
                results.push(newTab ? newTab.id : null)
                pending--
                if (pending === 0) finishRestore(state, results)
              }

              if (tabData.content && !tabData.truncated) {
                loadContent(tabData.content)
                return
              }

              // Charger depuis le serveur si fichier workspace
              if (tabData.filePath) {
                var url = '/api/dev/file/' + encodeURIComponent(tabData.filePath)
                fetch(url)
                  .then(function(r) { return r.json() })
                  .then(function(d) { loadContent(d.content || '') })
                  .catch(function() { loadContent('') })
                return
              }

              loadContent(tabData.content || '')
            })(tabsData[i])
          }

          if (tabsData.length === 0) finishRestore(state, [])
        })
        .catch(function() {})
    }

    setTimeout(tryRestore, RESTORE_DELAY)
  }

  function finishRestore(state, tabIds) {
    if (!tabIds || tabIds.length === 0) return

    var idx = state.activeTabIndex
    if (typeof idx === 'number' && idx >= 0 && idx < tabIds.length) {
      var targetId = tabIds[idx]
      if (targetId && typeof activateTab === 'function') {
        activateTab(targetId)
      }
    }

    if (state.cursor && typeof monacoEditor !== 'undefined' && monacoEditor) {
      setTimeout(function() {
        try {
          monacoEditor.setPosition({ lineNumber: state.cursor.line || 1, column: state.cursor.col || 1 })
          monacoEditor.revealLineInCenter(state.cursor.line || 1)
          monacoEditor.focus()
        } catch(e) {}
      }, 400)
    }

    if (state.expandedDirs && state.expandedDirs.length > 0 && typeof _treeExpanded !== 'undefined') {
      state.expandedDirs.forEach(function(dir) {
        _treeExpanded.add(dir)
      })
      if (typeof renderTree === 'function') renderTree()
    }

    if (state.activePanel && typeof setView === 'function') {
      setTimeout(function() { setView(state.activePanel) }, 100)
    }
  }

  // ── Hook sur les fonctions existantes ────────────────

  function wrapGlobal(name, wrapper) {
    var orig = window[name]
    if (typeof orig !== 'function') return
    window[name] = function() {
      var result = orig.apply(this, arguments)
      wrapper.apply(this, arguments)
      return result
    }
  }

  wrapGlobal('newEditorTab', function() { setTimeout(saveState, 200) })
  wrapGlobal('activateTab', function() { setTimeout(saveState, 200) })
  wrapGlobal('closeTab', function() { setTimeout(saveState, 200) })
  wrapGlobal('saveFile', function() { setTimeout(saveState, 500) })
  wrapGlobal('openFileByPath', function() { setTimeout(saveState, 500) })
  wrapGlobal('openFile', function() { setTimeout(saveState, 500) })

  setInterval(saveState, SAVE_INTERVAL)

  window.addEventListener('beforeunload', function() {
    saveState()
  })

  if (document.readyState === 'complete') {
    restoreState()
  } else {
    window.addEventListener('load', restoreState)
  }

  window.__devPersist = {
    save: saveState,
    restore: restoreState,
    capture: captureState
  }
})()
