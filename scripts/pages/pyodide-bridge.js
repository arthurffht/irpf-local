(() => {
  const dialog = document.getElementById("engine");
  const en = document.documentElement.lang === "en";
  dialog.close();
  dialog.showModal();
  dialog.addEventListener("cancel", event => event.preventDefault());
  dialog.textContent = en ? "Loading the local Python engine in your browser…"
    : "Carregando o motor Python local no navegador…";

  const network = window.fetch.bind(window);
  async function start() {
    const [python, bundle] = await Promise.all([
      loadPyodide({ indexURL: new URL("./", location.href).href }),
      network("./irpf_local.zip").then(response => response.arrayBuffer()),
    ]);
    python.unpackArchive(bundle, "zip");
    const dispatch = python.runPython(`
from irpf_local.pages_bridge import browser_request
from irpf_local.rules_loader import check_rules
check_rules()
browser_request
`);
    return dispatch;
  }

  const ready = start().catch(() => {
    dialog.textContent = en ? "Engine unavailable. Reconnect and reload the page."
      : "Motor indisponível. Reconecte-se e recarregue a página.";
    return null;
  });

  window.fetch = async (input, options) => {
    const request = new Request(input, options);
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) return network(request);
    const dispatch = await ready;
    if (!dispatch) throw new Error("Engine unavailable");
    const bytes = new Uint8Array(await request.arrayBuffer());
    const [status, media, payload] = JSON.parse(dispatch(
      request.method, url.pathname + url.search, bytes, JSON.stringify(Object.fromEntries(request.headers))
    ));
    return new Response(media === "text/html" ? payload : JSON.stringify(payload), {
      status, headers: { "Content-Type": media + "; charset=utf-8" },
    });
  };

  // Only start the UI once the local API is installed and rules are valid.
  ready.then(dispatch => {
    if (!dispatch) return;
    const script = document.createElement("script");
    script.src = "./app.js";
    script.onload = () => dialog.close();
    script.onerror = () => {
      dialog.textContent = en ? "Reload to retry." : "Recarregue para tentar novamente.";
    };
    document.body.append(script);
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {
      console.warn("Offline cache unavailable");
    });
  }
})();
