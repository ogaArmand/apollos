/* global self, caches, fetch */
const VERSION = "v1.0.0";
const APP_SHELL = [
  "/", "/static/css/app.css", "/static/js/app.js", "/pwa/offline/", "/static/pwa/icon-192.png"
];
const RUNTIME_CACHE = "runtime-"+VERSION;
const PRECACHE = "precache-"+VERSION;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(PRECACHE).then((c) => c.addAll(APP_SHELL)));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => ![PRECACHE,RUNTIME_CACHE].includes(k)).map(k=>caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Strategy: network-first for API; stale-while-revalidate for static; offline fallback
self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET") return;

  if (url.pathname.startsWith("/api/")) {
    e.respondWith(networkFirst(req));
  } else if (url.origin === location.origin) {
    e.respondWith(staleWhileRevalidate(req));
  }
});

async function networkFirst(req){
  try {
    const fresh = await fetch(req);
    const cache = await caches.open(RUNTIME_CACHE);
    cache.put(req, fresh.clone());
    return fresh;
  } catch {
    const cache = await caches.open(RUNTIME_CACHE);
    const cached = await cache.match(req);
    if (cached) return cached;
    // Fallback HTML pages → offline page
    if (req.headers.get("accept")?.includes("text/html")) {
      return caches.match("/pwa/offline/");
    }
    throw new Error("offline");
  }
}
async function staleWhileRevalidate(req){
  const cache = await caches.open(RUNTIME_CACHE);
  const cached = await cache.match(req);
  const fetchPromise = fetch(req).then((res)=>{
    cache.put(req, res.clone());
    return res;
  }).catch(()=>null);
  return cached || fetchPromise || caches.match("/pwa/offline/");
}

// Push notifications
self.addEventListener("push", (e) => {
  const data = e.data ? e.data.json() : { title:"Notification", body:"" };
  e.waitUntil(self.registration.showNotification(data.title, {
    body: data.body, icon: "/static/pwa/icon-192.png", data: data.data || {}
  }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(clients.openWindow(url));
});
