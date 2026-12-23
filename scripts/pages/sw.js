const prefix = "irpf-local-" + self.registration.scope + "-";
const version = prefix + "__REVISION__";
const shell = [
  "index.html", "boot.js", "i18n.js", "app.js", "styles.css", "pages.css",
  "manifest.webmanifest", "icon.svg", "pyodide-bridge.js", "./pyodide-worker.js",
];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(version).then(cache => cache.addAll(shell)));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => key.startsWith(prefix) && key !== version).map(key => caches.delete(key))
  )).then(() => self.clients.claim()));
});

const runtime = ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json",
  "python_stdlib.zip", "irpf_local.zip"];
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || !url.href.startsWith(self.registration.scope)) return;
  const path = url.pathname.slice(new URL(self.registration.scope).pathname.length) || "index.html";
  if (!shell.includes(path) && !shell.includes("./" + path) && !runtime.includes(path)) return;

  const entry = caches.open(version).then(async cache => ({ cache, hit: await cache.match(path) }));
  const refresh = entry.then(async ({ cache, hit }) => {
    if (hit && runtime.includes(path)) return hit;
    const response = await fetch(event.request);
    if (response.ok) await cache.put(path, response.clone()).catch(() => {});
    return response;
  });
  event.waitUntil(refresh.catch(() => {}));
  event.respondWith(entry.then(({ hit }) => hit || refresh));
});
