const CACHE_VERSION = 1;
const CACHE_NAME = "brandzyla-mail-static-v" + CACHE_VERSION;
const OFFLINE_PAGE = "/pwa/offline.html";
const PUBLIC_FILES = new Map([
  [OFFLINE_PAGE, /^text\/html\b/i],
  ["/pwa/icon-192.png", /^image\/png\b/i],
  ["/pwa/icon-512.png", /^image\/png\b/i],
  ["/pwa/icon-maskable-512.png", /^image\/png\b/i],
  ["/pwa/apple-touch-icon.png", /^image\/png\b/i],
]);
const APP_PAGES = new Set(["/", "/login", "/signup", "/mail", "/contacts", "/profile", "/settings", "/help"]);
const MAX_ENTRIES = 64;

function staticType(path) {
  if (/^\/_next\/static\/chunks\/(?:turbopack-)?[a-z\d_-]{8,}\.js$/.test(path)) return /^(?:text|application)\/javascript\b/i;
  if (/^\/_next\/static\/chunks\/[a-z\d_-]{8,}\.css$/.test(path)) return /^text\/css\b/i;
  if (/^\/_next\/static\/media\/brandzyla-mark\.[a-z\d_-]{8,}\.png$/.test(path)) return /^image\/png\b/i;
}

function fetchPublic(url) {
  return fetch(url, { credentials: "omit", redirect: "error", cache: "no-store" });
}

function cacheable(response, type, immutable) {
  const control = response.headers.get("Cache-Control") || "";
  const vary = (response.headers.get("Vary") || "").split(",").map((value) => value.trim().toLowerCase());
  const length = Number(response.headers.get("Content-Length"));
  return response.status === 200 && type.test(response.headers.get("Content-Type") || "") &&
    (!immutable || /\bimmutable\b/i.test(control)) && !/\b(private|no-store)\b/i.test(control) &&
    !vary.some((value) => value === "*" || value === "cookie" || value === "authorization") &&
    length <= 2 * 1024 * 1024;
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const responses = await Promise.all(Array.from(PUBLIC_FILES, async ([path, type]) => {
      const response = await fetchPublic(path);
      if (!cacheable(response, type, false)) throw new Error("Public offline asset could not be prepared.");
      return [path, response];
    }));
    const cache = await caches.open(CACHE_NAME);
    await Promise.all(responses.map(([path, response]) => cache.put(path, response)));
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    await self.clients.claim();
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => {
      const version = /^brandzyla-mail-static-v(\d+)$/.exec(key)?.[1];
      return version !== undefined && Number(version) < CACHE_VERSION;
    }).map((key) => caches.delete(key)));
  })());
});

async function navigate(request) {
  try {
    return await fetch(request, { cache: "no-store" });
  } catch {
    try {
      const page = await caches.match(OFFLINE_PAGE, { cacheName: CACHE_NAME });
      if (page) {
        return new Response(page.body, {
          status: 503,
          headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
        });
      }
    } catch {
      // Storage can be denied or evicted while a worker is still registered.
    }
    return new Response("Brandzyla Mail is offline. Reconnect and retry.", {
      status: 503,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
}

async function servePublic(event, url, type, immutable) {
  const cached = await caches.match(url.href, { cacheName: CACHE_NAME }).catch(() => undefined);
  if (cached) return cached;
  const response = await fetchPublic(url.href);
  if (cacheable(response, type, immutable)) {
    const copy = response.clone();
    event.waitUntil((async () => {
      if (!await caches.has(CACHE_NAME)) return;
      const cache = await caches.open(CACHE_NAME);
      await cache.put(url.href, copy);
      const keys = await cache.keys();
      const replaceable = keys.filter((key) => !PUBLIC_FILES.has(new URL(key.url).pathname));
      await Promise.all(replaceable.slice(0, Math.max(0, keys.length - MAX_ENTRIES)).map((key) => cache.delete(key)));
    })().catch(() => {
      // A cache failure must not prevent the public asset from loading.
    }));
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  const path = url.pathname.replace(/\/$/, "") || "/";
  if (request.mode === "navigate" && APP_PAGES.has(path)) {
    event.respondWith(navigate(request));
    return;
  }
  if (url.search || request.headers.has("Authorization") || request.headers.has("Range")) return;

  const publicType = PUBLIC_FILES.get(url.pathname);
  const type = publicType || staticType(url.pathname);
  if (type) event.respondWith(servePublic(event, url, type, !publicType));
});

self.addEventListener("message", (event) => {
  const { source } = event;
  const port = event.ports[0];
  if (event.data !== "brandzyla-apply-update" || !port || source?.type !== "window" ||
      new URL(source.url).origin !== self.location.origin) return;

  event.waitUntil((async () => {
    const tabs = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    if (tabs.length !== 1 || tabs[0].id !== source.id) {
      port.postMessage("blocked");
      return;
    }
    await self.skipWaiting();
    port.postMessage("applying");
  })().catch(() => port.postMessage("failed")));
});
