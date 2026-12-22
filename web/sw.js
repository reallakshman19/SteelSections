// Hash-versioned Service Worker for static-page SteelSections engineering workbench.
// Caches immutable WASM/wheel/bundle assets cache-first and keeps UI shell network-first.
const CACHE_VERSION = "steelsections-static-v11-str06";
const SHELL_ASSETS = [
  "./index.html",
  "./styles.css",
  "./app.mjs",
  "./analysis-worker.mjs",
  "./design-fields.mjs",
  "./plate-view.mjs",
  "./svg-structure.mjs",
  "./workbench-panel.mjs",
  "./workbench-spatial.mjs",
  "./workbench-store.mjs",
  "./local-store.mjs",
  "./runtime-config.json",
  "./runtime-manifest.json"
];

function isImmutableAsset(pathname) {
  return (
    pathname.endsWith(".wasm") ||
    pathname.endsWith(".whl") ||
    pathname.endsWith(".zip") ||
    pathname.includes("/runtime/") ||
    pathname.includes("/wheels/")
  );
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_VERSION)
      .then((cache) => cache.addAll(SHELL_ASSETS).catch(() => undefined))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (isImmutableAsset(url.pathname)) {
    event.respondWith(
      caches.open(CACHE_VERSION).then(async (cache) => {
        const hit = await cache.match(request);
        if (hit) return hit;
        const resp = await fetch(request);
        if (resp && resp.ok) cache.put(request, resp.clone());
        return resp;
      })
    );
    return;
  }

  event.respondWith(
    fetch(request)
      .then(async (resp) => {
        if (resp && resp.ok) {
          const cache = await caches.open(CACHE_VERSION);
          cache.put(request, resp.clone());
        }
        return resp;
      })
      .catch(async () => {
        const cache = await caches.open(CACHE_VERSION);
        const hit = await cache.match(request);
        return hit || Response.error();
      })
  );
});
