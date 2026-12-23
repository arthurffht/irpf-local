const root = document.documentElement;
const labels = [...document.querySelectorAll("[data-en]")].map(node => [node, node.textContent]);
const languages = document.querySelectorAll("button[lang]");
function save(key, value) {
  try { localStorage.setItem("irpf-local-" + key, value); } catch {}
}
function translate(lang) {
  root.lang = lang;
  for (const [node, pt] of labels) node.textContent = lang === "en" ? node.dataset.en : pt;
  for (const button of languages) button.setAttribute("aria-pressed", button.lang === lang);
}
for (const button of languages) button.onclick = () => {
  translate(button.lang);
  save("lang", root.lang);
  document.querySelector(".lead a").href = "./app/?lang=" + root.lang;
};
document.getElementById("theme").onclick = () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  save("theme", root.dataset.theme);
};
translate(root.lang);
delete root.dataset.booting;
