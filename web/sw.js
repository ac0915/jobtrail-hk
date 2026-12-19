// Minimal service worker: required for PWA install + share target.
// Network-first for everything; no caching of app data or API responses.
self.addEventListener('install', event => { self.skipWaiting(); });
self.addEventListener('activate', event => { event.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', event => {
  event.respondWith(fetch(event.request));
});
