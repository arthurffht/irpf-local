"use strict";

const rules = __RULES__;
const byId = id => document.getElementById(id);
const root = document.documentElement;
const slider = byId("slider");
const income = byId("income");
const motion = matchMedia("(prefers-reduced-motion: reduce)");
const english = () => root.lang === "en";

function fixed(value, digits = 2) {
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole + fraction.padEnd(digits, "0"));
}

// Integer cents, rounded half up separately for the table and the reduction.
function estimate(amount) {
  const base = amount - fixed(rules.discount);
  const bracket = rules.brackets.find(row => row.ate === null || base <= fixed(row.ate));
  const table = (base * fixed(bracket.aliquota, 6) + 500000n) / 1000000n - fixed(bracket.deducao);
  const before = table > 0n ? table : 0n;
  let saving = 0n;
  if (amount <= fixed(rules.isencao_efetiva_ate)) {
    saving = before;
  } else if (amount <= fixed(rules.faixa_linear_ate)) {
    const linear = fixed(rules.parcela) * 1000000n - fixed(rules.coeficiente, 6) * amount;
    saving = linear > 0n ? (linear + 500000n) / 1000000n : 0n;
    if (saving > before) saving = before;
  }
  return { before, saving, tax: before - saving };
}

function format(amount) {
  const whole = (amount / 100n).toLocaleString(english() ? "en-US" : "pt-BR");
  return whole + (english() ? "." : ",") + String(amount % 100n).padStart(2, "0");
}

function render(editing = false) {
  const amount = BigInt(slider.value);
  if (!editing) income.value = format(amount);
  income.removeAttribute("aria-invalid");
  slider.setAttribute("aria-valuetext", "R$ " + format(amount));
  const result = estimate(amount);
  for (const [key, value] of Object.entries(result)) {
    const node = byId(key);
    const next = "R$ " + format(value);
    if (node.textContent !== next && !motion.matches) {
      node.animate([{ opacity: 0.65, transform: "translateY(3px)" }, { opacity: 1, transform: "none" }],
        { duration: 220, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
    }
    node.textContent = next;
  }
  const share = result.before ? result.tax * 10000n / result.before : 0n;
  byId("portion").style.transform = `scaleX(calc(${share} / 10000))`;
}

slider.oninput = () => render();
income.onfocus = () => income.select();
income.oninput = () => {
  const raw = income.value.trim();
  const normalized = english() ? raw.replace(/,(?=\d{3}\b)/g, "") :
    raw.replace(/\.(?=\d{3}\b)/g, "").replace(",", ".");
  const amount = /^\d{1,5}(\.\d{0,2})?$/.test(normalized) ? fixed(normalized) : 0n;
  if (amount < BigInt(slider.min) || amount > BigInt(slider.max)) {
    income.setAttribute("aria-invalid", "true");
    for (const id of ["tax", "saving", "before"]) byId(id).textContent = "—";
    byId("portion").style.transform = "scaleX(0)";
    return;
  }
  slider.value = String(amount);
  render(true);
};
income.onblur = () => render();
income.onkeydown = event => { if (event.key === "Enter") income.blur(); };

function preference(key, fallback) {
  try { return localStorage.getItem("irpf-local-" + key) || fallback; }
  catch { return fallback; }
}
function save(key, value) {
  try { localStorage.setItem("irpf-local-" + key, value); } catch {}
}
function translate(lang) {
  root.lang = lang === "en" ? "en" : "pt-BR";
  document.querySelectorAll("[data-en]").forEach(node => {
    node.dataset.pt ??= node.textContent;
    node.textContent = english() ? node.dataset.en : node.dataset.pt;
  });
  byId("pt").setAttribute("aria-pressed", !english());
  byId("en").setAttribute("aria-pressed", english());
  byId("theme").setAttribute("aria-label", english() ? "Dark theme" : "Tema escuro");
  slider.setAttribute("aria-label", english() ? "Monthly income" : "Renda mensal");
  for (const key of ["min", "max"]) byId(key).textContent = "R$ " + format(BigInt(slider[key]));
  render();
}
function theme(value) {
  root.dataset.theme = value === "dark" ? "dark" : "light";
  byId("theme").setAttribute("aria-pressed", root.dataset.theme === "dark");
}
for (const id of ["pt", "en"]) byId(id).onclick = () => {
  translate(byId(id).lang);
  save("lang", root.lang);
};
byId("theme").onclick = () => {
  theme(root.dataset.theme === "dark" ? "light" : "dark");
  save("theme", root.dataset.theme);
};
theme(preference("theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
translate(new URLSearchParams(location.search).get("lang") || preference("lang", navigator.language.startsWith("pt") ? "pt-BR" : "en"));

function prefetch() {
  if (navigator.connection?.saveData || byId("prefetch")) return;
  const link = document.createElement("link");
  link.id = "prefetch";
  link.rel = "prefetch";
  link.href = "./app/";
  document.head.append(link);
}
document.querySelectorAll("a").forEach(link => {
  link.onpointerenter = link.onfocus = prefetch;
});
window.requestIdleCallback?.(prefetch);
