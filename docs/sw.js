// Cache only this project's interface. Dashboard data uses the last validated report.
const scope = new URL(self.registration.scope).pathname;
const prefix = 'fourfinger-' + scope + '-';
const cacheName = prefix + '1';
const assets = [
  './',
  './index.html',
  './monitor.js',
  './style.css',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png',
];
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(cacheName)
      .then((cache) => cache.addAll(assets))
      .then(() => self.skipWaiting()),
  );
});
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((k) => k.startsWith(prefix) && k !== cacheName).map((k) => caches.delete(k)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});
self.addEventListener('fetch', (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (
    request.method !== 'GET' ||
    url.origin !== self.location.origin ||
    !url.pathname.startsWith(scope)
  )
    return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (!response.ok) throw Error('Page unavailable');
        return response;
      })
      .catch(async () => {
        const cache = await caches.open(cacheName);
        return (await cache.match(request, { ignoreSearch: true })) || Response.error();
      }),
  );
});
