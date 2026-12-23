// Runs before the first paint: picks language, theme, and sidebar state so the
// page never flashes in the wrong one.
(() => {
  const read = (key) => {
    try {
      return window.localStorage.getItem(key);
    } catch (_error) {
      return null;
    }
  };
  const parseLang = (value) => {
    const primary = String(value || "").trim().toLowerCase().split(/[-_]/)[0];
    if (primary === "en") return "en";
    if (primary === "pt") return "pt-BR";
    return null;
  };

  const root = document.documentElement;
  // Order: ?lang= in the URL, saved choice, browser language (non-Portuguese gets English).
  root.lang = parseLang(new URLSearchParams(window.location.search).get("lang"))
    || parseLang(read("irpf-local-lang"))
    || (parseLang(window.navigator.language) === "pt-BR" ? "pt-BR" : "en");

  const savedTheme = read("irpf-local-theme");
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = savedTheme === "dark" || savedTheme === "light"
    ? savedTheme
    : (prefersDark ? "dark" : "light");

  root.dataset.rail = read("irpf-local-rail") === "1" ? "1" : "0";
  root.dataset.mode = location.hash || read("irpf-local-mode") === "complete" ? "complete" : "guided";
})();
