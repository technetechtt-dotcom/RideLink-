const CACHE = 'ridelink-shell-v4';
const FILES = ['/', '/style.css', '/app.js', '/marketplace.js', '/manifest.json', '/icon-192.png', '/icon-512.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  e.respondWith((async () => {
    try { return await fetch(e.request); }
    catch {
      const cached = await caches.match(e.request);
      if (cached) return cached;
      if (e.request.mode === 'navigate') {
        const home = await caches.match('/');
        if (home) return home;
      }
      return new Response('Offline', {status: 503, headers: {'Content-Type': 'text/plain'}});
    }
  })());
});
