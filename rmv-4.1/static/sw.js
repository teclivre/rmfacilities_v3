const CACHE_NAME = "rmfacilities-v2";
const CORE_ASSETS = [
  "/",
  "/ponto",
  "/static/css/main.css",
  "/static/js/app-ponto.js",
  "/static/manifest.webmanifest",
  "/static/img/pwa-icon.svg",
  "/static/img/pwa-icon-maskable.svg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  if (req.method !== "GET") {
    return;
  }

  if (url.pathname.startsWith("/api/")) {
    return;
  }

  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req).catch(() => caches.match("/"))
    );
    return;
  }

  // Network-first para CSS/JS/manifest: evita que uma versao antiga fique
  // presa em cache "para sempre" apos um deploy (bug cronico de layout
  // quebrado/desatualizado). O cache so serve como fallback offline.
  event.respondWith(
    fetch(req)
      .then((response) => {
        if (response && response.status === 200 && response.type === "basic") {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return response;
      })
      .catch(() => caches.match(req))
  );
});
