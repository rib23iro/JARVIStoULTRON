// Bewaart alleen de lege app, zodat Ultron ook zonder verbinding opent.
// Gesprekken (/api/) worden met opzet nooit op het apparaat bewaard.
const OPSLAG = "jarvis-22";
const BESTANDEN = ["/", "/app.js", "/info.js", "/stem.js", "/microfoon.js", "/herinneringen.js", "/simulatie.js", "/uitleg.js", "/stijl.css", "/uiterlijk.css", "/manifest.webmanifest", "/icoon-180.png", "/icoon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(OPSLAG).then((c) => c.addAll(BESTANDEN)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((namen) => Promise.all(namen.filter((n) => n !== OPSLAG).map((n) => caches.delete(n))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(
    fetch(e.request).then((r) => {
      if (r.ok && BESTANDEN.includes(url.pathname)) {
        const kopie = r.clone();
        e.waitUntil(caches.open(OPSLAG).then((c) => c.put(url.pathname, kopie)));
      }
      return r;
    }).catch(async () => (await caches.match(url.pathname)) || Response.error())
  );
});
