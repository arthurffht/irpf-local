async function boot() {
  importScripts("./pyodide.js");
  const [python, bundle] = await Promise.all([
    loadPyodide({ indexURL: new URL("./", self.location.href).href }),
    fetch("./irpf_local.zip").then(response => {
      if (!response.ok) throw new Error("Package unavailable");
      return response.arrayBuffer();
    }),
  ]);
  python.unpackArchive(bundle, "zip");
  const dispatch = python.runPython(`
from irpf_local.pages_bridge import browser_request
from irpf_local.rules_loader import check_rules
check_rules()
browser_request
`);
  self.onmessage = ({ data: { id, method, path, bytes, headers } }) => {
    try {
      self.postMessage({ id, result: JSON.parse(dispatch(method, path, bytes, headers)) });
    } catch {
      self.postMessage({ id, error: true });
    }
  };
  self.postMessage({ ready: true });
}

boot().catch(() => self.postMessage({ failed: true }));
