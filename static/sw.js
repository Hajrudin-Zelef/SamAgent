// SamAgent — Marexsoft Corporation
// Créé par Kouassi Marius

const CACHE = 'samagent-v12';
const STATIC = [
  '/static/css/style.css',
  '/static/js/ui.js',
  '/static/js/chat.js',
  '/static/js/auth.js',
  '/static/js/convs.js',
  '/static/js/main.js',
  '/static/js/providers.js',
  '/static/js/theme.js',
  '/static/js/vendor/marked.min.js',
  '/static/js/vendor/highlight.min.js',
  '/static/img/logo.svg',
  '/static/manifest.json'
];

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE).then(c => c.addAll(STATIC))
  );
  self.skipWaiting();
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', e => {
  if (e.request.url.includes('/api/')) return;
  e.respondWith(
    fetch(e.request)
      .then(r => {
        const clone = r.clone();
        caches.open(CACHE).then(c => c.put(e.request, clone));
        return r;
      })
      .catch(() => caches.match(e.request))
  );
});
