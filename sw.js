const CACHE = "multiline-sign-v12";
const ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./sw.js",
  "./sounds/depart.mp3"
];

self.addEventListener("install", (e) => {
  // 新しい版はすぐに有効化する（古い版が居座らないように）
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS)));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;

  // ページ本体はネット優先（更新がすぐ届く）、オフライン時だけキャッシュ
  if (req.mode === "navigate") {
    // 本体と demo/ などの別ページを混ぜないよう、保存先をページごとに分ける
    const path = new URL(req.url).pathname;
    const base = new URL("./", self.location).pathname;
    const key = path === base || path === base + "index.html" ? "./index.html" : path;
    e.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            e.waitUntil(caches.open(CACHE).then((c) => c.put(key, copy)));
          }
          return res;
        })
        .catch(() => caches.match(key).then((hit) => hit || caches.match("./index.html")))
    );
    return;
  }

  // それ以外（音声・マニフェスト等）はキャッシュ優先
  e.respondWith(caches.match(req).then((hit) => hit || fetch(req)));
});
