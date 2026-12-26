const cachePrefix = "simpletracker-pwa-";
const cacheName = `${cachePrefix}v3`;
const assets = [
  "./index.html", "./style.css?v=3", "./app.js?v=3", "./storage.js?v=3", "./manifest.webmanifest?v=2",
  "./icons/icon-192.png?v=2", "./icons/icon-512.png?v=2",
];
const assetUrls = new Set(assets.map(path => new URL(path, self.registration.scope).href));
const shell = new URL("./index.html", self.registration.scope).href;

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    await cache.addAll(assets.map(path => new Request(path, { cache: "reload" })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter(key => key.startsWith(cachePrefix) && key !== cacheName)
      .map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const { request } = event;
  if (request.method !== "GET") return;
  const navigation = request.mode === "navigate";
  if (navigation ? !request.url.startsWith(self.registration.scope) : !assetUrls.has(request.url)) return;

  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    return (await cache.match(navigation ? shell : request)) ?? fetch(request);
  })());
});
