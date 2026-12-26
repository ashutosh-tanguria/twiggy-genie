// Safe minimal PWA shell service worker for Twiggy Genie V2.0
// SECURITY INVARIANT: NEVER caches /api/*, /mcp, auth tokens, carts, profiles, or confirmations!
const SHELL_CACHE = "twiggy-genie-shell-v2";
const STATIC_ASSETS = ["/manifest.webmanifest", "/icon-192.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => k !== SHELL_CACHE).map((k) => caches.delete(k)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  // Strictly bypass all authenticated API, MCP, and dynamic data requests
  if (
    url.pathname.startsWith("/api/") ||
    url.pathname === "/mcp" ||
    url.pathname.startsWith("/health") ||
    req.headers.has("Authorization")
  ) {
    return;
  }
  if (STATIC_ASSETS.includes(url.pathname)) {
    event.respondWith(
      caches.match(req).then((cached) => cached || fetch(req))
    );
  }
});
