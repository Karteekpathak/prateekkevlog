/* Offline cache for prateekkevlog — sirf static assets.
   /api/, /thumb/ aur /portfolio kabhi cache nahi: data/thumbnails
   hamesha live aane chahiye, purani copy nahi dikhni chahiye. */
const CACHE = "pkv-v3";
const CORE = ["/css/styles.css", "/js/app.js", "/js/animations.js", "/js/features.js", "/assets/images/prateek-dp.jpg"];
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api/") || url.pathname.startsWith("/thumb/") || url.pathname === "/portfolio" || url.pathname === "/") return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(e.request, copy));
        return res;
      })
      .catch(() => caches.match(e.request))
  );
});
