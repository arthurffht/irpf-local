const prefix = "irpf-local-" + self.registration.scope + "-";
const version = prefix + "__REVISION__";
const shell = [
  "./index.html", "./boot.js", "./i18n.js", "./app.js", "./styles.css", "./pages.css",
  "./manifest.webmanifest", "./icon.svg", "./pyodide-bridge.js", "./irpf_local.zip",
  "./pyodide.js", "./pyodide.asm.js", "./pyodide.asm.wasm", "./pyodide-lock.json", "./python_stdlib.zip",
];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(version).then(cache =>
    cache.addAll(shell.map(path => new Request(path, { cache: "reload" })))));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => key.startsWith(prefix) && key !== version).map(key => caches.delete(key))
  )).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || !url.href.startsWith(self.registration.scope)) return;
  url.search = "";
  if (url.href === self.registration.scope) url.pathname += "index.html";
  event.respondWith(caches.open(version).then(async cache =>
    (await cache.match(url.href)) || fetch(event.request)));
});
