// OpenNodeShift — service worker (AGPL-3.0-or-later)
// Caches the app shell only. API and model routes always go to the network.
var CACHE = "onds-shell-v1";
var SHELL = [
  "/",
  "/app.js",
  "/styles.css",
  "/meetings",
  "/meetings.js",
  "/manifest.webmanifest",
  "/icon.svg",
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) { return cache.addAll(SHELL); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf("/api/") === 0 || url.pathname.indexOf("/v1/") === 0) return;
  event.respondWith(
    fetch(req).then(function (res) {
      if (res && res.ok && SHELL.indexOf(url.pathname) !== -1) {
        var copy = res.clone();
        caches.open(CACHE).then(function (cache) { cache.put(req, copy); });
      }
      return res;
    }).catch(function () {
      return caches.match(req).then(function (hit) {
        return hit || caches.match("/");
      });
    })
  );
});
