(() => {
  const network = window.fetch.bind(window);
  window.IRPF_I18N["pt-BR"]["status.local"] = "No navegador · Local";
  window.IRPF_I18N.en["status.local"] = "In browser · Local";
  const label = document.querySelector("#engine-status span");
  const retry = document.querySelector("#engine-status button");
  const pending = new Map();
  let worker, sequence = 0, ready = false;

  function status(key) {
    label.dataset.i18n = key;
    label.textContent = window.IRPF_I18N[document.documentElement.lang][key];
    retry.hidden = key !== "engine.failed";
  }

  function fail() {
    worker?.terminate();
    worker = null;
    ready = false;
    status("engine.failed");
  }

  async function start() {
    status("engine.loading");
    if ("serviceWorker" in navigator) {
      try {
        await navigator.serviceWorker.register("./sw.js");
        if (!navigator.serviceWorker.controller) {
          await Promise.race([
            new Promise(resolve => navigator.serviceWorker.addEventListener("controllerchange", resolve, { once: true })),
            new Promise(resolve => setTimeout(resolve, 3000)),
          ]);
        }
      } catch {
        console.warn("Offline cache unavailable");
      }
    }
    try {
      worker = new Worker("./pyodide-worker.js");
      worker.onerror = worker.onmessageerror = fail;
      worker.onmessage = ({ data }) => {
        if (data.failed) return fail();
        if (data.ready) {
          ready = true;
          status("engine.ready");
          for (const { message } of pending.values()) worker.postMessage(message);
          return;
        }
        const job = pending.get(data.id);
        pending.delete(data.id);
        if (data.error) job.reject(new Error("Local request failed"));
        else job.resolve(data.result);
      };
    } catch {
      fail();
    }
  }

  window.fetch = async (input, options) => {
    const request = new Request(input, options);
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) return network(request);
    const message = {
      id: ++sequence, method: request.method, path: url.pathname + url.search,
      bytes: new Uint8Array(await request.arrayBuffer()),
      headers: JSON.stringify(Object.fromEntries(request.headers)),
    };
    const [code, media, payload] = await new Promise((resolve, reject) => {
      pending.set(message.id, { message, resolve, reject });
      if (ready) worker.postMessage(message);
    });
    return new Response(media === "text/html" ? payload : JSON.stringify(payload), {
      status: code, headers: { "Content-Type": media + "; charset=utf-8" },
    });
  };

  retry.onclick = start;
  start();
})();
