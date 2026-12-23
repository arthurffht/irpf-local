(() => {
  "use strict";

  const root = document.documentElement;
  const token = document.querySelector('meta[name="irpf-token"]').content;
  const version = document.querySelector(".version").textContent;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const compactLayout = window.matchMedia("(max-width: 960px)");
  const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
  const YEAR = 2026;
  const $ = (id) => document.getElementById(id);

  function remember(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (_error) {
      // Storage can be blocked; the choice then lasts for this page only.
    }
  }

  // ---------------------------------------------------------------- language

  const dictionaries = window.IRPF_I18N;
  let lang = dictionaries[root.lang] ? root.lang : "pt-BR";
  const MONTHS = {
    "pt-BR": ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"],
    en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  };

  // The currency symbol never wraps away from its amount.
  const keepTogether = (text) => text.replace(/R\$ (?=\d)/g, "R$\u00a0");

  function t(key, params) {
    const text = dictionaries[lang][key];
    if (text === undefined) return key;
    return keepTogether(params ? text.replace(/\{(\w+)\}/g, (match, name) => params[name] ?? match) : text);
  }

  function translatePage() {
    root.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-title]").forEach((node) => {
      node.title = t(node.dataset.i18nTitle);
    });
    document.querySelectorAll("[data-i18n-aria-label]").forEach((node) => {
      const label = t(node.dataset.i18nAriaLabel);
      node.setAttribute("aria-label", label);
      if (node.classList.contains("icon-button")) node.title = label;
    });
    document.querySelectorAll("[data-lang]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.lang === lang));
    });
    labelNavigation();
  }

  // ------------------------------------------------- numbers (never floats)

  const separators = () => (lang === "en" ? [",", "."] : [".", ","]);

  // Decimal string -> integer scaled by 10^places, rounding half up like the engine.
  function scaled(value, places) {
    const text = String(value ?? "0");
    const negative = text.startsWith("-");
    const [whole, fraction = ""] = text.replace(/^-/, "").split(".");
    const digits = fraction.padEnd(places + 1, "0");
    let number = BigInt((whole || "0") + digits.slice(0, places));
    if (digits[places] >= "5") number += 1n;
    return negative ? -number : number;
  }

  const cents = (value) => scaled(value, 2);

  function fixed(number, places, [thousands, point]) {
    const negative = number < 0n;
    const digits = String(negative ? -number : number).padStart(places + 1, "0");
    const whole = digits.slice(0, -places).replace(/\B(?=(\d{3})+(?!\d))/g, thousands);
    return `${negative ? "-" : ""}${whole}${point}${digits.slice(-places)}`;
  }

  function money(value) {
    const text = fixed(cents(value), 2, separators());
    return text.startsWith("-") ? `-R$\u00a0${text.slice(1)}` : `R$\u00a0${text}`;
  }

  const amount = (value) => fixed(cents(value), 2, separators());
  const percent = (rate) => `${fixed(scaled(rate, 4), 2, separators())}%`;

  function quantity(value) {
    const [thousands, point] = separators();
    const [whole, fraction = ""] = String(value ?? "0").split(".");
    const tail = fraction.replace(/0+$/, "");
    return whole.replace(/\B(?=(\d{3})+(?!\d))/g, thousands) + (tail ? point + tail : "");
  }

  // Copied numbers carry no thousands separator. The PGD is a Brazilian program,
  // so its values always use a decimal comma.
  const copyMoney = (value) => fixed(cents(value), 2, ["", lang === "en" ? "." : ","]);
  const copyPgd = (value) => fixed(cents(value), 2, ["", ","]);
  const copyPgdQuantity = (value) => (
    String(value ?? "0").replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "").replace(".", ",")
  );

  function month(value) {
    const [year, number] = String(value).split("-");
    const name = MONTHS[lang][Number(number) - 1];
    if (!name) return String(value);
    return lang === "en" ? `${name} ${year}` : `${name}/${year}`;
  }

  // Accepts 1.234,56 and 1,234.56 in both languages. A lone separator followed by
  // three digits is a thousands mark, because money never has three decimals.
  function parseMoney(text, id) {
    const raw = String(text).trim().replace(/^R\$\s*/, "");
    if (!raw) return { empty: true };
    if (/^-[\d.,]+$/.test(raw)) return { error: "error.negative" };
    if (!/^[\d.,]*\d[\d.,]*$/.test(raw)) return { error: "error.amount" };
    const last = Math.max(raw.lastIndexOf(","), raw.lastIndexOf("."));
    let whole = raw;
    let fraction = "";
    if (last >= 0 && raw.length - last - 1 <= 2 && raw.split(raw[last]).length === 2) {
      whole = raw.slice(0, last);
      fraction = raw.slice(last + 1);
    }
    if (!/^\d*$/.test(whole) && !/^[1-9]\d{0,2}([.,])\d{3}(\1\d{3})*$/.test(whole)) {
      return { error: "error.amount" };
    }
    const digits = whole.replace(/[.,]/g, "").replace(/^0+(?=\d)/, "") || "0";
    // Multiplying a 12-digit monthly amount by 12 can add two digits.
    if (digits.length > (id === "renda-anual" ? 14 : 12)) return { error: "error.tooLarge" };
    return { value: `${digits}.${fraction.padEnd(2, "0")}` };
  }

  // --------------------------------------------------------------- rendering

  class Markup {
    constructor(text) { this.text = text; }
  }

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function toMarkup(value) {
    if (value instanceof Markup) return value.text;
    if (Array.isArray(value)) return value.map(toMarkup).join("");
    if (value === null || value === undefined || value === false) return "";
    return escapeHtml(value);
  }

  // Every interpolated value is escaped unless it is already html`...`.
  function html(strings, ...values) {
    return new Markup(strings.reduce(
      (text, part, index) => text + part + (index < values.length ? toMarkup(values[index]) : ""),
      "",
    ));
  }

  function paint(target, markup) {
    const widths = new Map();
    const open = new Set();
    target.querySelectorAll("rect[data-key]").forEach((bar) => widths.set(bar.dataset.key, bar.getAttribute("width")));
    target.querySelectorAll("details[data-key][open]").forEach((node) => open.add(node.dataset.key));
    target.innerHTML = toMarkup(markup);
    const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const kept = keepTogether(walker.currentNode.data);
      if (kept !== walker.currentNode.data) walker.currentNode.data = kept;
    }
    target.querySelectorAll("details[data-key]").forEach((node) => { node.open = open.has(node.dataset.key); });
    // The CSP blocks style attributes in markup, so positions are applied here.
    target.querySelectorAll("[data-left]").forEach((node) => { node.style.left = `${node.dataset.left}%`; });
    target.querySelectorAll("[data-columns]").forEach((node) => { node.style.gridTemplateColumns = node.dataset.columns; });
    if (reducedMotion.matches || !widths.size) return;
    const moving = [...target.querySelectorAll("rect[data-key]")].filter((bar) => widths.has(bar.dataset.key));
    const next = moving.map((bar) => bar.getAttribute("width"));
    moving.forEach((bar) => bar.setAttribute("width", widths.get(bar.dataset.key)));
    target.getBoundingClientRect();
    moving.forEach((bar, index) => bar.setAttribute("width", next[index]));
  }

  const icon = (name) => html`<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;

  function copyButton(value, label) {
    const text = label || t("common.copyValue", { value });
    return html`<button type="button" class="copy" data-copy="${value}" aria-label="${text}" title="${text}">${icon("copy")}</button>`;
  }

  function cell(text, copyValue, options = {}) {
    return html`<div class="cell${options.long ? " long" : ""}"><span>${text}</span>${
      copyValue === undefined ? null : copyButton(copyValue, options.label)}</div>`;
  }

  const heroFigure = (label, text, value) => html`
    <div><p>${label}</p><div class="figure-row"><strong class="figure total">${text}</strong>${copyButton(copyMoney(value))}</div></div>`;

  const perMille = (value, max) => (max > 0n ? Number((value * 1000n) / max) : 0);

  function bar(width, tone, key) {
    // A visible sliver keeps small amounts from reading as zero.
    const size = width > 0 ? Math.max(4, Math.min(1000, width)) : 0;
    return html`<svg class="bar" viewBox="0 0 1000 14" preserveAspectRatio="none" aria-hidden="true"><rect class="track" width="1000" height="14"/><rect class="${tone}" data-key="${key}" width="${size}" height="14"/></svg>`;
  }

  function compareBars(rows, key) {
    const max = rows.reduce((top, row) => (cents(row.value) > top ? cents(row.value) : top), 0n);
    return html`<div class="bars">${rows.map((row, index) => html`
      <div class="bar-row${row.main ? " is-main" : ""}">
        <span class="label">${row.label}</span>
        ${bar(perMille(cents(row.value), max), row.main ? "accent" : "base", `${key}-${index}`)}
        <span class="value">${money(row.value)}</span>
      </div>`)}</div>`;
  }

  function limitChart(rows, limit, key) {
    const limitCents = cents(limit);
    const top = rows.reduce((max, row) => (cents(row.value) > max ? cents(row.value) : max), limitCents);
    const max = (top * 108n) / 100n;
    return html`
      <div class="limit-chart">
        <div class="limit-line" aria-hidden="true">
          <i data-left="${perMille(limitCents, max) / 10}"></i>
          <span data-left="${perMille(limitCents, max) / 10}">${t("common.limit", { value: money(limit) })}</span>
        </div>
        ${rows.map((row) => html`
          <div class="bar-row">
            <span class="label">${month(row.month)}</span>
            ${bar(perMille(cents(row.value), max), cents(row.value) > limitCents ? "warn" : "accent", `${key}-${row.month}`)}
            <span class="value">${money(row.value)}</span>
          </div>`)}
      </div>
      <p class="legend"><span><i class="accent"></i>${t("b3.within")}</span><span><i class="warn"></i>${t("b3.over")}</span></p>`;
  }

  function legalNotes(notes, key) {
    if (!notes || !notes.length) return null;
    return html`<details data-key="${key}"><summary>${t("common.legal")}</summary><ul class="citation">${
      notes.map((note) => html`<li>${note}</li>`)}</ul></details>`;
  }

  const demoNotice = (result) => (
    result.aviso ? html`<p class="notice demo">${icon("demo")}${result.aviso}</p>` : null
  );

  function table({ columns, rows, empty }) {
    return html`<div class="table-scroll" tabindex="0"><table class="stack" role="table">
      <thead role="rowgroup"><tr role="row">${columns.map((column) => html`<th role="columnheader" scope="col" class="${column.num ? "num" : ""}${column.block ? " block-cell" : ""}">${column.label}</th>`)}</tr></thead>
      <tbody role="rowgroup">${rows.length
        ? rows.map((row) => html`<tr role="row">${row.map((value, index) => html`<td role="cell" class="${columns[index].num ? "num" : ""}${index === 0 ? " lead nowrap" : ""}${columns[index].block ? " block-cell" : ""}" data-label="${columns[index].label}">${value}</td>`)}</tr>`)
        : html`<tr><td colspan="${columns.length}">${empty}</td></tr>`}</tbody>
    </table></div>`;
  }

  // ------------------------------------------------------- toast and clipboard

  let toastTimer = 0;
  function toast(message) {
    const node = $("toast");
    node.textContent = message;
    node.classList.add("is-on");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => node.classList.remove("is-on"), 2200);
  }

  function announce(message) {
    $("announcer").textContent = message;
  }

  async function writeClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_error) {
      const area = document.createElement("textarea");
      area.value = text;
      area.className = "sr-only";
      document.body.append(area);
      area.select();
      try {
        return document.execCommand("copy");
      } catch (_error) {
        return false;
      } finally {
        area.remove();
      }
    }
  }

  async function copyFrom(button) {
    const copied = await writeClipboard(button.dataset.copy);
    button.focus({ preventScroll: true });
    if (!copied) {
      toast(t("common.copyFailed"));
      return;
    }
    toast(t("common.copied"));
    const use = button.querySelector("use");
    const label = button.querySelector("[data-i18n]");
    use.setAttribute("href", "#i-check");
    if (label) label.textContent = t("common.copied");
    button.classList.add("is-copied");
    window.clearTimeout(button.copyTimer);
    button.copyTimer = window.setTimeout(() => {
      use.setAttribute("href", "#i-copy");
      if (label) label.textContent = t(label.dataset.i18n);
      button.classList.remove("is-copied");
    }, 1600);
  }

  function download(filename, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(t("common.downloaded", { file: filename }));
  }

  // --------------------------------------------------------------- local API

  class UiError extends Error {
    constructor(key, params) {
      super(key);
      this.key = key;
      this.params = params;
    }
  }

  class ServerError extends Error {}
  const errorText = (error) => {
    if (error instanceof UiError) return t(error.key, error.params);
    return error instanceof ServerError ? error.message : t("error.generic");
  };

  async function request(path, options = {}) {
    const headers = { "X-IRPF-Token": token, ...options.headers };
    let response;
    try {
      response = await fetch(`${path}?lang=${encodeURIComponent(lang)}`, {
        ...options, headers, signal: AbortSignal.timeout(60000),
      });
    } catch (_error) {
      throw new UiError("error.offline");
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      if (payload && payload.erro) throw new ServerError(payload.erro);
      throw new UiError("error.generic");
    }
    return response;
  }

  const getJson = async (path) => (await request(path)).json();
  const postJson = async (path, body = {}) => (await request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })).json();

  async function postFiles(path, files) {
    const data = new FormData();
    files.forEach((file) => data.append("file", file, file.name));
    return (await request(path, { method: "POST", headers: { "X-IRPF-Year": String(YEAR) }, body: data })).json();
  }

  // ------------------------------------------------------------------- slots
  // A slot is one result area. It keeps the request that filled it, so a language
  // change replays the request and every server sentence comes back translated.

  const slots = {};

  function defineSlot(name, { render, onError, onClear, summary }) {
    slots[name] = { name, target: document.querySelector(`[data-slot="${name}"]`), render, onError, onClear, summary, turn: 0, data: null, request: null };
  }

  async function load(name, makeRequest) {
    const slot = slots[name];
    slot.turn += 1;
    const turn = slot.turn;
    slot.request = makeRequest;
    if (slot.target) {
      slot.target.inert = true;
      slot.target.setAttribute("aria-busy", "true");
    }
    if (name === "dossier") {
      $("dossier").hidden = true;
      $("dossier-error").hidden = true;
    }
    try {
      const data = await makeRequest();
      if (turn !== slot.turn) return null;
      slot.data = data;
      slot.render(data, slot);
      if (slot.summary && !slot.target.closest("[hidden]")) announce(slot.summary(data));
      return data;
    } catch (error) {
      if (turn !== slot.turn) return null;
      slot.data = null;
      if (slot.onError) {
        slot.onError(error, slot);
      } else {
        paint(slot.target, html`<p class="notice danger" role="alert">${errorText(error)}</p>`);
      }
      return null;
    } finally {
      if (turn === slot.turn && slot.target) {
        slot.target.hidden = false;
        slot.target.inert = false;
        slot.target.removeAttribute("aria-busy");
      }
    }
  }

  function clearSlot(name) {
    const slot = slots[name];
    slot.turn += 1;
    slot.data = null;
    slot.request = null;
    if (slot.target) {
      slot.target.hidden = false;
      slot.target.inert = false;
      slot.target.removeAttribute("aria-busy");
      paint(slot.target, "");
    }
    if (slot.onClear) slot.onClear();
  }

  // ------------------------------------------------------------- form fields

  const fieldErrors = new Map();

  function setFieldError(input, key) {
    const node = $(`${input.id}-error`);
    input.closest(".field").classList.toggle("is-invalid", Boolean(key));
    input.setAttribute("aria-invalid", key ? "true" : "false");
    node.hidden = !key;
    node.textContent = key ? t(key) : "";
    if (key) fieldErrors.set(input, key);
    else fieldErrors.delete(input);
  }

  // Returns a canonical decimal string, or null when the field needs attention.
  function readMoney(id) {
    const input = $(id);
    const parsed = parseMoney(input.value, input.id);
    let error = parsed.error;
    if (parsed.empty && "required" in input.dataset) error = "error.required";
    setFieldError(input, error);
    if (error) return null;
    return parsed.empty ? "0.00" : parsed.value;
  }

  function writeMoney(id, value) {
    $(id).value = amount(value);
    setFieldError($(id), null);
  }

  function readCount(id) {
    const input = $(id);
    const text = input.value.trim();
    const valid = input.validity.valid && /^\d{0,2}$/.test(text);
    setFieldError(input, valid ? null : "error.integer");
    return valid ? String(Number(text || "0")) : null;
  }

  function reformatMoney(input) {
    const parsed = parseMoney(input.value, input.id);
    if (parsed.value) input.value = amount(parsed.value);
    else if (parsed.empty && !("required" in input.dataset)) input.value = amount("0");
  }

  function debounce(action, wait) {
    let timer = 0;
    const schedule = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(action, wait);
    };
    schedule.cancel = () => window.clearTimeout(timer);
    return schedule;
  }

  function editing(name) {
    const slot = slots[name];
    slot.turn += 1;
    slot.request = null;
    slot.data = null;
    slot.target.inert = true;
    slot.target.setAttribute("aria-busy", "true");
    if (name === "deducoes") clearWarnings();
  }

  // -------------------------------------------------------------- simulator

  let annualLinked = true;

  function setSlider(id, value) {
    const slider = $(`${id}-slider`);
    slider.value = String(cents(value) / 100n);
    const span = Number(slider.max) - Number(slider.min);
    slider.style.setProperty("--fill", `${((Number(slider.value) - Number(slider.min)) / span) * 100}%`);
    slider.setAttribute("aria-valuetext", money(slider.value));
  }

  function setAnnualLinked(linked) {
    annualLinked = linked;
    const note = $("annual-note");
    note.dataset.i18n = linked ? "sim.annualLinked" : "sim.annualCustom";
    note.textContent = t(note.dataset.i18n);
    $("annual-relink").hidden = linked;
  }

  function linkAnnual(monthly) {
    const annual = fixed(cents(monthly) * 12n, 2, ["", "."]);
    writeMoney("renda-anual", annual);
    setSlider("renda-anual", annual);
  }

  function simulate() {
    const monthly = readMoney("renda-mensal");
    const annual = readMoney("renda-anual");
    const dividends = readMoney("dividendos");
    if (monthly === null || annual === null || dividends === null) {
      clearSlot("simulador");
      return null;
    }
    const body = { renda_mensal: monthly, renda_anual: annual, dividendos_mensais: dividends };
    return load("simulador", () => postJson("/api/simular-2026", body));
  }

  const simulateSoon = debounce(simulate, 180);

  function onSimInput(id, value) {
    editing("simulador");
    if (value !== null) setSlider(id, value);
    if (id === "renda-anual") setAnnualLinked(false);
    if (id === "renda-mensal" && value !== null && annualLinked) linkAnnual(value);
    simulateSoon();
  }

  function incomeBand(income, bands) {
    const exempt = cents(bands.isencao_efetiva_ate);
    const partial = cents(bands.reducao_ate);
    const scale = exempt * 2n;
    const value = cents(income);
    const current = value <= exempt ? 0 : value <= partial ? 1 : 2;
    const parts = [
      { size: exempt, label: t("sim.bandExempt"), note: `≤\u00a0${money(bands.isencao_efetiva_ate)}` },
      { size: partial - exempt, label: t("sim.bandPartial"), note: `≤\u00a0${money(bands.reducao_ate)}` },
      { size: scale - partial, label: t("sim.bandFull"), note: `>\u00a0${money(bands.reducao_ate)}` },
    ];
    return html`
      <div class="band">
        <span class="band-marker" data-left="${perMille(value > scale ? scale : value, scale) / 10}" aria-hidden="true"></span>
        <div class="band-track" data-columns="${parts.map((part) => `${part.size}fr`).join(" ")}">${parts.map((part, index) => html`
          <span class="${index === current ? "is-current" : ""}">${part.label}<small>${part.note}</small></span>`)}</div>
      </div>
      <p class="legend">${t("sim.bandYou", { value: money(income) })}</p>`;
  }

  function renderSimulation(result, slot) {
    const monthly = result.comparacao.mensal;
    const annual = result.comparacao.anual;
    const income = result.itens.find((item) => item.codigo === "renda_mensal").valor;
    const saves = cents(monthly.economia) > 0n;
    const taxFree = cents(monthly.lei_15270) === 0n && !saves;
    const minimum = $("alta-renda").checked;
    const line = (label, value, total) => html`<div class="${total ? "is-total" : ""}"><dt>${label}</dt><dd>${money(value)}${copyButton(copyMoney(value))}</dd></div>`;
    paint(slot.target, html`
      <div class="panel">
        <div class="verdict">
          ${heroFigure(t("sim.monthlyTax"), money(monthly.lei_15270), monthly.lei_15270)}
          <p class="${saves ? "saving" : ""}">${saves ? icon("check") : null}${
            saves ? t("sim.monthlySaving", { value: money(monthly.economia) }) : t(taxFree ? "sim.zeroTax" : "sim.noSaving")}</p>
        </div>
        <div class="block"><h3>${t("sim.compare")}</h3>${compareBars([
          { label: t("sim.before"), value: monthly.regra_anterior },
          { label: t("sim.after"), value: monthly.lei_15270, main: true },
        ], "sim")}</div>
        <div class="block"><h3>${t("sim.band")}</h3>${incomeBand(income, result.faixas.mensal)}</div>
      </div>
      <div class="two">
        <div class="panel">
          <h2>${t("sim.breakdown")}</h2>
          <dl class="lines">
            ${line(t("sim.annualSaving"), annual.economia)}
            <div><dt>${t("sim.rate")}</dt><dd>${percent(monthly.aliquota_efetiva)}</dd></div>
            ${line(t("sim.dividendTax"), result.totais.irrf_dividendos_mensal)}
            ${minimum ? line(t("sim.minimumTax"), result.totais.tributacao_minima_devida) : null}
            ${line(t("sim.annualTax"), result.totais.imposto_anual_devido, true)}
          </dl>
        </div>
        <div class="panel">
          <h2>${t("common.legal")}</h2>
          <div class="accordion">${["art_3a", "art_6a", "art_11a", ...(minimum ? ["art_16a"] : [])].map((article) => html`
            <details data-key="${article}"><summary>${t(`sim.${article}`)}</summary><ul class="citation">${
              (result.citacoes[article] || []).map((note) => html`<li>${note}</li>`)}</ul></details>`)}</div>
        </div>
      </div>`);
  }

  // ------------------------------------------------------------- deductions

  const DEDUCTION_INPUTS = {
    renda_tributavel_anual: "ded-renda",
    despesas_medicas: "ded-medicas",
    inss: "ded-inss",
    pgbl: "ded-pgbl",
    pensao_alimenticia: "ded-pensao",
    livro_caixa: "ded-livro",
    irrf_retido: "ded-irrf",
    carne_leao: "ded-carne",
  };

  function compareModels() {
    const body = {};
    Object.entries(DEDUCTION_INPUTS).forEach(([key, id]) => { body[key] = readMoney(id); });
    body.dependentes = readCount("ded-dependentes");
    const education = [readMoney("ded-edu-titular"), readMoney("ded-edu-dep")];
    if ([...Object.values(body), ...education].includes(null)) {
      clearSlot("deducoes");
      return null;
    }
    body.despesas_educacao = [
      { pessoa: "titular", valor: education[0] },
      { pessoa: "dependente_1", valor: education[1] },
    ];
    return load("deducoes", () => postJson("/api/deducoes", body));
  }

  const compareSoon = debounce(compareModels, 220);

  function clearWarnings() {
    for (const id of ["ded-edu-titular", "ded-edu-dep", "ded-pgbl"]) fieldWarning(id, "0", "0");
  }

  function fieldWarning(id, cap, excess) {
    const node = $(`${id}-warning`);
    const over = cents(excess) > 0n;
    node.hidden = !over;
    node.textContent = over ? t("ded.capped", { cap: money(cap), excess: money(excess) }) : "";
  }

  function renderDeductions(result, slot) {
    if (result.aviso) fillDemoDeductions(result);
    const standard = result.simplificada;
    const itemized = result.completa;
    const best = result.recomendacao.modelo;
    const parts = result.deducoes;
    const people = Object.fromEntries((parts.educacao_por_pessoa || []).map((item) => [item.pessoa, item]));
    [["ded-edu-titular", people.titular], ["ded-edu-dep", people.dependente_1]].forEach(([id, item]) => {
      fieldWarning(id, item ? item.teto : "0", item ? item.excesso : "0");
    });
    fieldWarning("ded-pgbl", parts.pgbl_teto, parts.pgbl_excesso);

    const verdict = { completa: "ded.verdictCompleta", simplificada: "ded.verdictSimplificada", empate: "ded.verdictEmpate" }[best];
    const rows = [
      ["ded.deduction", "deducao"],
      ["ded.base", "base_calculo"],
      ["ded.tableTax", "imposto_tabela"],
      ["ded.reduction", "reducao_art_11a"],
      ["ded.due", "imposto_devido", true],
      ["ded.prepaid", "irrf_e_carne_leao"],
      ["ded.toPay", "imposto_a_pagar", true],
      ["ded.refund", "imposto_a_restituir", true],
    ];
    const mark = (model) => (best === model ? " is-best" : "");
    const components = [
      ["ded.partDependents", parts.dependentes_valor],
      ["ded.partMedical", parts.despesas_medicas],
      ["ded.partEducation", parts.educacao_dedutivel],
      ["ded.partInss", parts.inss],
      ["ded.partPgbl", parts.pgbl_dedutivel],
      ["ded.partAlimony", parts.pensao_alimenticia],
      ["ded.partCashbook", parts.livro_caixa],
    ].filter(([, value]) => cents(value) > 0n);

    paint(slot.target, html`
      ${demoNotice(result)}
      <div class="panel">
        <div class="verdict">
          ${best === "empate"
            ? heroFigure(t(verdict), money(itemized.imposto_devido), itemized.imposto_devido)
            : heroFigure(t(verdict), t("ded.saving", { value: money(result.recomendacao.economia) }), result.recomendacao.economia)}
          ${best === "empate" ? html`<p>${t("ded.savingNone")}</p>` : null}
        </div>
        <div class="block"><h3>${t("ded.taxDue")}</h3>${compareBars([
          { label: t("ded.standard"), value: standard.imposto_devido, main: best === "simplificada" },
          { label: t("ded.itemized"), value: itemized.imposto_devido, main: best === "completa" },
        ], "ded")}</div>
      </div>
      ${(result.avisos || []).length ? html`<div class="notice warn"><h3>${icon("alert")}${t("ded.warnings")}</h3>${result.avisos.map((note) => html`<p>${note}</p>`)}</div>` : null}
      <div class="panel table-panel">
        <div class="table-head"><h2>${t("ded.table")}</h2></div>
        <div class="table-scroll" tabindex="0"><table class="compare">
          <thead><tr><th scope="col"><span class="sr-only">${t("ded.line")}</span></th><th scope="col" class="num${mark("simplificada")}">${t("ded.standard")}</th><th scope="col" class="num${mark("completa")}">${t("ded.itemized")}</th></tr></thead>
          <tbody>${rows.map(([label, field, key]) => html`<tr class="${key ? "is-key" : ""}"><th scope="row">${t(label)}</th>
            <td class="num${mark("simplificada")}">${cell(money(standard[field]), copyMoney(standard[field]))}</td>
            <td class="num${mark("completa")}">${cell(money(itemized[field]), copyMoney(itemized[field]))}</td></tr>`)}
            <tr><th scope="row">${t("ded.rate")}</th><td class="num${mark("simplificada")}">${percent(standard.aliquota_efetiva)}</td><td class="num${mark("completa")}">${percent(itemized.aliquota_efetiva)}</td></tr>
          </tbody>
        </table></div>
      </div>
      <div class="panel">
        <h2>${t("ded.parts")}</h2>
        <p>${t("ded.partsNote", { value: money(parts.desconto_simplificado) })}</p>
        <div class="block">${components.length
          ? compareBars(components.map(([label, value]) => ({ label: t(label), value, main: true })), "part")
          : html`<p>${t("common.none")}</p>`}</div>
        <div class="block">${legalNotes(result.legal_basis, "ded-legal")}</div>
      </div>`);
  }

  function demoDeductions() {
    compareSoon.cancel();
    clearWarnings();
    return load("deducoes", () => postJson("/api/deducoes-demo"));
  }

  function fillDemoDeductions(result) {
    const parts = result.deducoes;
    const education = parts.educacao_por_pessoa || [];
    writeMoney("ded-renda", result.renda_tributavel_anual);
    $("ded-dependentes").value = String(parts.dependentes);
    setFieldError($("ded-dependentes"), null);
    writeMoney("ded-medicas", parts.despesas_medicas);
    writeMoney("ded-edu-titular", education[0] ? education[0].informado : "0");
    writeMoney("ded-edu-dep", education[1] ? education[1].informado : "0");
    writeMoney("ded-inss", parts.inss);
    writeMoney("ded-pgbl", parts.pgbl_informado);
    writeMoney("ded-pensao", parts.pensao_alimenticia);
    writeMoney("ded-livro", parts.livro_caixa);
    writeMoney("ded-irrf", result.irrf_e_carne_leao);
    writeMoney("ded-carne", "0");
  }

  // ------------------------------------------------------------------ files

  const drops = {};

  class DropArea {
    constructor(name, { endpoint, countEvents }) {
      this.node = $(`drop-${name}`);
      this.input = this.node.querySelector("input");
      this.slot = name;
      this.endpoint = endpoint;
      this.countEvents = countEvents;
      this.types = this.input.accept.split(",");
      this.label = null;
      this.error = null;
      this.input.addEventListener("change", () => {
        const files = [...this.input.files];
        this.input.value = "";
        this.accept(files);
      });
      ["dragenter", "dragover"].forEach((type) => this.node.addEventListener(type, (event) => {
        event.preventDefault();
        this.node.classList.add("is-hot");
      }));
      this.node.addEventListener("dragleave", (event) => {
        if (!this.node.contains(event.relatedTarget)) this.node.classList.remove("is-hot");
      });
      this.node.addEventListener("drop", (event) => {
        event.preventDefault();
        this.node.classList.remove("is-hot");
        this.accept([...event.dataTransfer.files]);
      });
      this.node.querySelector('[data-drop-action="replace"]').addEventListener("click", () => this.input.click());
      this.node.querySelector('[data-drop-action="clear"]').addEventListener("click", () => {
        clearSlot(this.slot);
        this.input.focus();
      });
    }

    validate(files) {
      const wrong = files.find((file) => !this.types.some((type) => file.name.toLowerCase().endsWith(type)));
      if (wrong) return new UiError("error.fileType", { name: wrong.name, types: this.types.join(", ") });
      const empty = files.find((file) => file.size === 0);
      if (empty) return new UiError("error.fileEmpty", { name: empty.name });
      // Leaves room for the multipart envelope inside the server limit.
      const total = files.reduce((sum, file) => sum + file.size + 512, 0);
      return total > MAX_UPLOAD_BYTES ? new UiError("error.fileSize") : null;
    }

    async accept(chosen) {
      if (!chosen.length) return;
      if (!this.input.multiple && chosen.length > 1) {
        this.fail(new UiError("error.oneFile"));
        return;
      }
      const files = chosen;
      const invalid = this.validate(files);
      if (invalid) {
        this.fail(invalid);
        return;
      }
      // Kept in memory so a language change can ask again for the same files.
      const copies = Promise.all(files.map(async (file) => {
        try {
          return new File([await file.arrayBuffer()], file.name, { type: file.type });
        } catch (_error) {
          throw new UiError("error.fileRead", { name: file.name });
        }
      }));
      const label = () => files.map((file) => file.name).join(", ");
      await load(this.slot, async () => {
        this.show(label);
        const result = await postFiles(this.endpoint, await copies);
        if (this.countEvents(result) === 0) throw new UiError("error.noEvents");
        return result;
      });
    }

    demo(path, body) {
      return load(this.slot, () => {
        this.show(() => t("drop.demoFile"));
        return postJson(path, body);
      });
    }

    fail(error) {
      clearSlot(this.slot);
      this.label = null;
      this.error = error;
      this.refresh();
    }

    show(label) {
      this.label = label;
      this.error = null;
      this.refresh();
    }

    reset() {
      this.label = null;
      this.error = null;
      this.refresh();
    }

    refresh() {
      const loaded = Boolean(this.label);
      const hadFocus = this.node.contains(document.activeElement);
      this.node.classList.toggle("is-loaded", loaded);
      this.node.querySelector(".drop-loaded").hidden = !loaded;
      this.node.querySelector(".drop-names").textContent = loaded ? this.label() : "";
      const message = this.node.querySelector(".drop-error");
      message.hidden = !this.error;
      message.textContent = this.error ? errorText(this.error) : "";
      if (hadFocus && !document.activeElement.getClientRects().length) {
        (loaded ? this.node.querySelector('[data-drop-action="replace"]') : this.input).focus();
      }
    }
  }

  // Server errors keep their request, so they are translated again on a language change.
  function dropError(name) {
    return (error, slot) => {
      paint(slot.target, "");
      const drop = drops[name];
      drop.label = null;
      drop.error = error;
      drop.refresh();
    };
  }

  // --------------------------------------------------------------------- B3

  function renderB3(result, slot) {
    const losses = result.prejuizo_acumulado;
    const citations = [...new Set(result.meses.flatMap((item) => item.legal_basis))];
    const stat = (label, value) => html`<div><dt>${label}</dt><dd>${value}</dd></div>`;
    paint(slot.target, html`
      ${demoNotice(result)}
      <dl class="panel stats">
        ${stat(t("b3.darfTotal"), money(result.kpis.darf_6015_total))}
        ${stat(t("b3.exemptMonths"), String(result.kpis.meses_isentos))}
        ${stat(t("b3.withheld"), money(result.kpis.irrf_dedo_duro))}
        ${stat(t("b3.residual"), money(result.kpis.darf_acumulado))}
      </dl>
      <div class="two">
        <div class="panel">
          <h2>${t("b3.sales")}</h2><p>${t("b3.salesNote", { value: money(result.limite_isencao) })}</p>
          <div class="block">${result.meses.length
            ? limitChart(result.meses.map((item) => ({ month: item.ano_mes, value: item.vendas_acoes_swing })), result.limite_isencao, "b3")
            : t("b3.noMonths")}</div>
        </div>
        <div class="panel">
          <h2>${t("b3.losses")}</h2><p>${t("b3.lossesNote")}</p>
          <dl class="lines block">
            ${[["b3.common", losses.operacoes_comuns], ["b3.dayTrade", losses.day_trade], ["b3.fii", losses.fii_fiagro]].map(([label, value]) => html`
              <div><dt>${t(label)}</dt><dd>${money(value)}${copyButton(copyMoney(value))}</dd></div>`)}
          </dl>
        </div>
      </div>
      <div class="panel table-panel">
        <div class="table-head"><h2>${t("b3.ledger")}</h2><div class="page-actions">
          <button type="button" class="button small" data-action="b3-json">${icon("download")}${t("common.exportJson")}</button>
          <button type="button" class="button small" data-action="b3-csv">${icon("download")}${t("common.exportCsv")}</button>
        </div></div>
        ${table({
          columns: [
            { label: t("common.month") },
            { label: t("b3.stockSales"), num: true },
            { label: t("b3.taxAfter"), num: true },
            { label: t("b3.darf"), num: true },
            { label: t("b3.carried"), num: true },
            { label: t("b3.situation") },
          ],
          rows: result.meses.map((item) => [
            month(item.ano_mes),
            cell(money(item.vendas_acoes_swing), copyMoney(item.vendas_acoes_swing)),
            cell(money(item.imposto_apos_irrf), copyMoney(item.imposto_apos_irrf)),
            cell(money(item.darf_a_pagar), copyMoney(item.darf_a_pagar)),
            cell(money(item.darf_acumulado_proximo), copyMoney(item.darf_acumulado_proximo)),
            item.status.length
              ? html`<span class="pills">${item.status.map((label, index) => html`<span class="pill ${item.status_codigos[index]}">${label}</span>`)}</span>`
              : "–",
          ]),
          empty: t("b3.noMonths"),
        })}
      </div>
      ${citations.length ? html`<div class="panel">${legalNotes(citations, "b3-legal")}</div>` : null}`);
  }

  function exportB3Csv() {
    const fields = ["ano_mes", "vendas_acoes_swing", "isencao_acoes", "imposto_apos_irrf", "darf_a_pagar", "darf_acumulado_proximo"];
    const lines = slots.b3.data.meses.map((item) => (
      [...fields.map((field) => item[field]), `"${item.status.join(" | ")}"`].join(",")
    ));
    download("darf-6015.csv", [[...fields, "status"].join(","), ...lines].join("\n"), "text/csv");
  }

  // ------------------------------------------------- crypto, foreign, holdings

  function holdings(items) {
    return html`
      <div class="panel table-panel holdings">
        <div class="table-head"><h2>${t("pgd.assets")}</h2><p>${t("pgd.copyHint")}</p></div>
        ${table({
          columns: [
            { label: t("pgd.code") },
            { label: t("pgd.ticker") },
            { label: t("pgd.qty"), num: true },
            { label: t("pgd.avg"), num: true },
            { label: t("pgd.balance"), num: true },
            { label: t("pgd.description"), block: true },
          ],
          rows: items.map((item) => {
            const ticker = item.ticker || item.ativo;
            const average = item.custo_medio || item.custo_medio_brl;
            return [
              cell(item.grupo_codigo, item.grupo_codigo),
              cell(ticker, ticker),
              cell(quantity(item.quantidade), copyPgdQuantity(item.quantidade)),
              cell(money(average), copyPgd(average)),
              cell(money(item.situacao_31_12), copyPgd(item.situacao_31_12)),
              cell(item.discriminacao_traduzida || item.discriminacao, item.discriminacao, { long: true, label: t("pgd.copyOfficial", { ticker }) }),
            ];
          }),
          empty: t("pgd.noAssets"),
        })}
      </div>`;
  }

  function renderCrypto(result, slot) {
    const totals = result.totais;
    paint(slot.target, html`
      ${demoNotice(result)}
      <dl class="panel stats">
        ${[["cripto.tax", totals.imposto_devido], ["cripto.taxableGain", totals.ganho_tributavel], ["cripto.exemptGain", totals.ganho_isento], ["cripto.lossCarry", totals.prejuizo_a_compensar]].map(([label, value]) => html`<div><dt>${t(label)}</dt><dd>${money(value)}</dd></div>`)}
      </dl>
      ${result.meses.length ? html`<div class="panel"><h2>${t("cripto.sales")}</h2><p>${t("cripto.salesNote", { value: money(result.limite_isencao) })}</p>
        <div class="block">${limitChart(result.meses.map((item) => ({ month: item.ano_mes, value: item.vendas })), result.limite_isencao, "cripto")}</div></div>` : null}
      <div class="panel table-panel">
        <div class="table-head"><h2>${t("cripto.ledger")}</h2></div>
        ${table({
          columns: [
            { label: t("common.month") },
            { label: t("cripto.colSales"), num: true },
            { label: t("cripto.colStatus") },
            { label: t("cripto.colGain"), num: true },
            { label: t("cripto.colLoss"), num: true },
            { label: t("cripto.colNet"), num: true },
            { label: t("cripto.colTax"), num: true },
          ],
          rows: result.meses.map((item) => [
            month(item.ano_mes),
            cell(money(item.vendas), copyMoney(item.vendas)),
            html`<span class="pill ${item.isencao_35k ? "isento" : "darf"}">${t(item.isencao_35k ? "cripto.exempt" : "cripto.taxable")}</span>`,
            cell(money(item.ganho), copyMoney(item.ganho)),
            cell(money(item.prejuizo), copyMoney(item.prejuizo)),
            cell(money(item.resultado_liquido), copyMoney(item.resultado_liquido)),
            cell(money(item.imposto), copyMoney(item.imposto)),
          ]),
          empty: t("cripto.noMonths"),
        })}
      </div>
      <div class="panel">${legalNotes(result.legal_basis, "crypto-legal")}</div>
      ${holdings(result.bens_e_direitos)}`);
  }

  function renderForeign(result, slot) {
    const totals = result.totais;
    const lines = [
      ["ext.gains", totals.ganhos_realizados],
      ["ext.dividends", totals.dividendos],
      ["ext.losses", totals.perdas_realizadas],
      ["ext.previousLoss", totals.prejuizo_compensado],
      ["ext.base", totals.base_calculo],
      ["ext.gross", totals.imposto_bruto],
      ["ext.credit", totals.credito_imposto_exterior],
      ["ext.taxDue", totals.imposto_a_pagar, true],
      ["ext.carry", totals.prejuizo_a_transportar],
    ];
    paint(slot.target, html`
      ${demoNotice(result)}
      <div class="two">
        <div class="panel">
          <div class="verdict">${heroFigure(t("ext.taxDue"), money(totals.imposto_a_pagar), totals.imposto_a_pagar)}</div>
          <div class="block">${compareBars([
            { label: t("ext.gross"), value: totals.imposto_bruto, main: true },
            { label: t("ext.credit"), value: totals.credito_imposto_exterior },
          ], "ext")}</div>
          <div class="block">${legalNotes(result.legal_basis, "ext-legal")}</div>
        </div>
        <div class="panel"><h2>${t("ext.statement")}</h2><dl class="lines">${lines.map(([label, value, total]) => html`
          <div class="${total ? "is-total" : ""}"><dt>${t(label)}</dt><dd>${money(value)}${copyButton(copyMoney(value))}</dd></div>`)}</dl></div>
      </div>
      ${holdings(result.bens_e_direitos)}`);
  }

  // -------------------------------------------------------------- PGD forms

  function renderPgd(result, slot) {
    const alerts = result.proventos.alertas_art_6a || [];
    const pgdMoney = (value) => cell(money(value), copyPgd(value));
    const incomeRows = (items, fields) => items.map((item) => [
      cell(item.codigo, item.codigo),
      item.descricao,
      ...fields.map((field) => pgdMoney(item[field])),
    ]);
    paint(slot.target, html`
      ${demoNotice(result)}
      <div class="page-actions">
        <button type="button" class="button small" data-action="pgd-json">${icon("download")}${t("common.exportJson")}</button>
        <button type="button" class="button small" data-action="pgd-csv">${icon("download")}${t("common.exportCsv")}</button>
        <button type="button" class="button small" data-action="pgd-txt">${icon("download")}${t("common.exportTxt")}</button>
      </div>
      ${alerts.length ? html`<div class="notice warn"><h3>${icon("alert")}${t("pgd.alerts")}</h3>${alerts.map((item) => html`
        <p>${t("pgd.alert", { payer: item.pagador, amount: money(item.dividendos), month: month(item.ano_mes), tax: money(item.irrf_art_6a) })}</p>`)}</div>` : null}
      ${holdings(result.bens_e_direitos)}
      <div class="two">
        <div class="panel table-panel">
          <div class="table-head"><h2>${t("pgd.exempt")}</h2></div>
          ${table({
            columns: [{ label: t("pgd.incomeCode") }, { label: t("pgd.incomeType"), block: true }, { label: t("pgd.amount"), num: true }],
            rows: incomeRows(result.rendimentos_isentos, ["valor"]),
          })}
        </div>
        <div class="panel table-panel">
          <div class="table-head"><h2>${t("pgd.exclusive")}</h2></div>
          ${table({
            columns: [
              { label: t("pgd.incomeCode") },
              { label: t("pgd.incomeType"), block: true },
              { label: t("pgd.gross"), num: true },
              { label: t("pgd.withheld"), num: true },
              { label: t("pgd.net"), num: true },
            ],
            rows: incomeRows(result.rendimentos_exclusivos, ["valor_bruto", "irrf", "valor_liquido"]),
          })}
        </div>
      </div>
      <div class="panel table-panel">
        <div class="table-head"><h2>${t("pgd.variable")}</h2></div>
        ${table({
          columns: [
            { label: t("common.month") },
            { label: t("pgd.common"), num: true },
            { label: t("pgd.dayTrade"), num: true },
            { label: t("pgd.fii"), num: true },
            { label: t("pgd.lossCommon"), num: true },
            { label: t("pgd.lossDayTrade"), num: true },
            { label: t("pgd.lossFii"), num: true },
            { label: t("pgd.reporting"), num: true },
            { label: t("b3.darf"), num: true },
          ],
          rows: result.renda_variavel.map((item) => [
            month(item.ano_mes),
            pgdMoney(item.operacoes_comuns.resultado),
            pgdMoney(item.day_trade.resultado),
            pgdMoney(item.fii_fiagro.resultado),
            pgdMoney(item.operacoes_comuns.prejuizo_acumulado),
            pgdMoney(item.day_trade.prejuizo_acumulado),
            pgdMoney(item.fii_fiagro.prejuizo_acumulado),
            pgdMoney(item.irrf_dedo_duro),
            pgdMoney(item.darf_6015),
          ]),
          empty: t("pgd.noTrades"),
        })}
      </div>
      <div class="panel">${legalNotes(result.legal_basis, "pgd-legal")}</div>`);
  }

  // ------------------------------------------------------------------ audit

  const reviewed = new Set();
  let severity = "todos";

  function renderAudit(result, slot) {
    $("audit-empty").hidden = true;
    const labels = { alta: t("audit.high"), media: t("audit.medium"), info: t("audit.info") };
    const filters = [["todos", t("audit.all"), result.resumo.total], ...Object.entries(labels).map(([key, label]) => [key, label, result.resumo[key]])];
    paint(slot.target, html`
      <div class="filters">
        <div class="segmented" role="group" aria-label="${t("audit.filter")}">${filters.map(([key, label, count]) => html`
          <button type="button" data-severity="${key}">${label} ${count}</button>`)}</div>
        <div class="progress"><span id="audit-progress"></span>${bar(0, "accent", "audit-progress")}</div>
      </div>
      <div class="panel findings">${result.achados.length ? result.achados.map((item, index) => html`
        <article class="finding" data-finding="${index}" data-level="${item.severidade}">
          <span class="pill ${item.severidade}">${labels[item.severidade]}</span>
          <div>
            <h3>${item.titulo}</h3><p>${item.detalhe}</p>
            <p class="next"><strong>${t("audit.next")}:</strong> ${item.remediacao}</p>
            ${legalNotes(item.legal_basis, `finding-${index}`)}
          </div>
          <label class="check"><input type="checkbox" data-review="${index}"><span>${t("audit.reviewed")}</span></label>
        </article>`) : html`<p class="finding">${t("audit.none")}</p>`}
        <p class="finding" id="audit-none" hidden>${t("audit.noneInFilter")}</p>
      </div>`);
    refreshAudit();
  }

  function refreshAudit() {
    const { target, data } = slots.audit;
    if (!data) return;
    let visible = 0;
    target.querySelectorAll("[data-finding]").forEach((node) => {
      const done = reviewed.has(node.dataset.finding);
      node.hidden = severity !== "todos" && node.dataset.level !== severity;
      if (!node.hidden) visible += 1;
      node.classList.toggle("is-done", done);
      node.querySelector("[data-review]").checked = done;
    });
    target.querySelectorAll("[data-severity]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.severity === severity));
    });
    $("audit-none").hidden = visible > 0 || !data.achados.length;
    const total = data.achados.length;
    $("audit-progress").textContent = t("audit.progress", { done: reviewed.size, total });
    target.querySelector('[data-key="audit-progress"]').setAttribute("width", String(total ? Math.round((reviewed.size / total) * 1000) : 0));
  }

  function demoAudit() {
    reviewed.clear();
    severity = "todos";
    return Promise.all([
      load("audit", () => postJson("/api/audit-demo")),
      load("dossier", async () => (await request("/api/dossie-demo", { method: "POST" })).text()),
    ]);
  }

  // ------------------------------------------------------------------ rules

  function renderRules(result, slot) {
    const info = result.integridade;
    const [year, number, day] = result.vigencia.split("-");
    const date = lang === "en" ? `${MONTHS.en[Number(number) - 1]} ${Number(day)}, ${year}` : `${day}/${number}/${year}`;
    paint(slot.target, html`
      <p class="notice"><strong>${t("rules.ok")}.</strong> ${result.lei} · ${t("rules.effective", { date })}</p>
      <dl class="panel stats">
        ${[["rules.year", info.ano_calendario], ["rules.version", info.versao], ["rules.darf", info.darf], ["rules.assets", info.ativos]].map(([label, value]) => html`<div><dt>${t(label)}</dt><dd>${value}</dd></div>`)}
      </dl>
      <div class="panel"><h2>${t("rules.citations")}</h2><div class="accordion block">${result.citacoes.map((item) => html`
        <details data-key="rule-${item.id}"><summary>${item.titulo}</summary><ul class="citation">${item.legal_basis.map((note) => html`<li>${note}</li>`)}</ul></details>`)}</div></div>`);
  }

  const loadRules = () => load("regras", () => getJson("/api/rules"));

  // -------------------------------------------------------------- definitions

  defineSlot("simulador", { render: renderSimulation, summary: (data) => `${t("sim.monthlyTax")}: ${money(data.totais.imposto_mensal_devido)}` });
  defineSlot("deducoes", { render: renderDeductions, summary: (data) => data.recomendacao.texto });
  defineSlot("b3", { render: renderB3, onError: dropError("b3"), onClear: () => drops.b3.reset(), summary: (data) => `${t("b3.darfTotal")}: ${money(data.kpis.darf_6015_total)}` });
  defineSlot("cripto", { render: renderCrypto, onError: dropError("cripto"), onClear: () => drops.cripto.reset(), summary: (data) => `${t("cripto.tax")}: ${money(data.totais.imposto_devido)}` });
  defineSlot("exterior", { render: renderForeign, onError: dropError("exterior"), onClear: () => drops.exterior.reset(), summary: (data) => `${t("ext.taxDue")}: ${money(data.totais.imposto_a_pagar)}` });
  defineSlot("pgd", { render: renderPgd, onError: dropError("pgd"), onClear: () => drops.pgd.reset(), summary: () => t("nav.pgd") });
  defineSlot("audit", { render: renderAudit, summary: (data) => `${t("audit.findings")}: ${data.resumo.total}` });
  defineSlot("regras", { render: renderRules });
  const dossierFrame = $("dossier-frame");
  const printButton = document.querySelector('[data-action="print-dossier"]');
  dossierFrame.addEventListener("load", () => {
    const doc = dossierFrame.contentDocument;
    printButton.disabled = doc?.documentElement?.lang !== lang || !doc.body?.querySelector("h1");
  });
  defineSlot("dossier", {
    render: (text) => {
      printButton.disabled = true;
      dossierFrame.srcdoc = text;
      $("dossier").hidden = false;
    },
    onError: () => { $("dossier-error").hidden = false; },
  });

  drops.b3 = new DropArea("b3", { endpoint: "/api/b3-upload", countEvents: (r) => r.eventos + r.acoes_corporativas + r.proventos });
  drops.cripto = new DropArea("cripto", { endpoint: "/api/cripto-upload", countEvents: (r) => r.eventos });
  drops.exterior = new DropArea("exterior", { endpoint: "/api/exterior-upload", countEvents: (r) => r.eventos });
  drops.pgd = new DropArea("pgd", { endpoint: "/api/pgd-upload", countEvents: (r) => r.eventos + r.acoes_corporativas + r.proventos_lidos });

  const demoCrypto = () => drops.cripto.demo("/api/cripto-demo");
  const demoForeign = () => drops.exterior.demo("/api/exterior-demo", { year: YEAR });

  const actions = {
    "demo-simulador": () => {
      simulateSoon.cancel();
      writeMoney("renda-mensal", "6500.00");
      setSlider("renda-mensal", "6500.00");
      setAnnualLinked(true);
      linkAnnual("6500.00");
      writeMoney("dividendos", "55000.00");
      setSlider("dividendos", "55000.00");
      toast(t("common.demoNote"));
      return simulate();
    },
    "demo-deducoes": demoDeductions,
    "demo-b3": () => drops.b3.demo("/api/b3-demo"),
    "demo-cripto": demoCrypto,
    "demo-exterior": demoForeign,
    "demo-cripto-exterior": () => Promise.all([demoCrypto(), demoForeign()]),
    "demo-pgd": () => drops.pgd.demo("/api/pgd-demo", { year: YEAR }),
    "demo-pgd-completo": () => drops.pgd.demo("/api/pgd-completo-demo", { year: YEAR }),
    "demo-audit": demoAudit,
    "b3-json": () => download("darf-6015.json", JSON.stringify(slots.b3.data, null, 2), "application/json"),
    "b3-csv": exportB3Csv,
    "pgd-json": () => download("fichas-pgd.json", JSON.stringify(slots.pgd.data, null, 2), "application/json"),
    "pgd-csv": () => download("fichas-pgd.csv", slots.pgd.data.csv, "text/csv"),
    "pgd-txt": () => download("fichas-pgd.txt", slots.pgd.data.texto, "text/plain"),
    "download-dossier": () => {
      if (slots.dossier.data) download(t("audit.fileName", { year: YEAR }), slots.dossier.data, "text/html");
    },
    "print-dossier": () => {
      const frame = dossierFrame.contentWindow;
      frame.focus();
      frame.print();
    },
  };

  // ------------------------------------------------------ navigation and shell

  const modules = [...document.querySelectorAll("[data-nav]")].map((link) => link.dataset.nav);
  let current = null;

  const moneyIds = [...document.querySelectorAll("[data-money]")].map((input) => input.id);

  function validProject(project) {
    const state = project?.state;
    if (project?.schema_version !== 1 || typeof project.app_version !== "string"
        || !/^\d+\.\d+\.\d+$/.test(project.app_version) || !modules.includes(state?.tab)
        || typeof state.linked !== "boolean" || typeof state.minimum !== "boolean"
        || typeof state.dependents !== "string" || !/^\d{1,2}$/.test(state.dependents)
        || !state.amounts || Object.keys(state.amounts).length !== moneyIds.length
        || !["todos", "alta", "media", "info"].includes(state.severity)
        || typeof state.audit !== "boolean" || !Array.isArray(state.reviewed)
        || !state.reviewed.every((id) => typeof id === "string" && /^\d{1,3}$/.test(id))) return false;
    return moneyIds.every((id) => {
      const value = state.amounts[id];
      return typeof value === "string" && parseMoney(value, id).value === value;
    }) && (!state.linked || cents(state.amounts["renda-anual"]) === cents(state.amounts["renda-mensal"]) * 12n);
  }

  $("save-project").addEventListener("click", () => {
    const state = {
      tab: current, linked: annualLinked, minimum: $("alta-renda").checked,
      amounts: Object.fromEntries(moneyIds.map((id) => [id, readMoney(id)])),
      dependents: readCount("ded-dependentes"),
      audit: Boolean(slots.audit.data), severity, reviewed: [...reviewed],
    };
    const project = { schema_version: 1, app_version: version.slice(1), state };
    if (!validProject(project)) return toast(t("project.invalid"));
    download("projeto.irpf.json", JSON.stringify(project, null, 2), "application/json");
  });

  $("load-project").addEventListener("click", () => $("project-file").click());
  $("project-file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    let project;
    try {
      if (file.size > 65536) throw new Error();
      project = JSON.parse(await file.text());
      if (project?.schema_version != null && project.schema_version !== 1) return toast(t("project.version"));
      if (!validProject(project)) throw new Error();
    } catch (_error) {
      return toast(t("project.invalid"));
    }
    const state = project.state;
    simulateSoon.cancel();
    compareSoon.cancel();
    [...Object.keys(drops), "audit", "dossier"].forEach(clearSlot);
    $("audit-empty").hidden = false;
    $("dossier").hidden = true;
    $("dossier-error").hidden = true;
    dossierFrame.removeAttribute("srcdoc");
    reviewed.clear();
    severity = "todos";
    moneyIds.forEach((id) => writeMoney(id, state.amounts[id]));
    ["renda-mensal", "renda-anual", "dividendos"].forEach((id) => setSlider(id, state.amounts[id]));
    $("ded-dependentes").value = state.dependents;
    $("alta-renda").checked = state.minimum;
    setAnnualLinked(state.linked);
    simulate();
    compareModels();
    window.location.hash = state.tab;
    if (state.audit) {
      demoAudit();
      severity = state.severity;
      state.reviewed.forEach((id) => reviewed.add(id));
    }
    toast(t("project.done"));
  });

  $("check-update").addEventListener("click", async () => {
    const button = $("check-update");
    const result = $("update-result");
    button.disabled = true;
    result.replaceChildren();
    try {
      const info = await postJson("/api/check-update");
      if (!info.ok || !info.release_encontrada) throw new Error();
      if (!info.atualizacao_disponivel) {
        result.textContent = t("update.current");
      } else {
        const link = document.createElement("a");
        link.href = info.release_url;
        link.rel = "noreferrer";
        link.target = "_blank";
        link.textContent = t("update.new", { version: info.versao_remota });
        const command = document.createElement("code");
        command.textContent = info.comando_atualizacao;
        result.append(link, " · ", command);
      }
    } catch (_error) {
      result.textContent = t("update.failed");
    } finally {
      button.disabled = false;
    }
  });

  function labelNavigation() {
    const collapsed = root.dataset.rail === "1" && !compactLayout.matches;
    document.querySelectorAll("[data-nav]").forEach((link) => {
      if (collapsed) link.title = link.querySelector("span").textContent;
      else link.removeAttribute("title");
    });
    if (root.dataset.mode === "guided") document.title = t("guide.title") + " · " + t("app.title");
    else if (current) document.title = `${t(`nav.${current}`)} · ${t("app.title")} ${version}`;
  }

  function showModule(name) {
    const first = current === null;
    if (name === current) return;
    current = name;
    document.querySelectorAll(".workspace").forEach((section) => {
      section.hidden = section.id !== `workspace-${name}`;
    });
    document.querySelectorAll("[data-nav]").forEach((link) => {
      if (link.dataset.nav === name) {
        link.setAttribute("aria-current", "page");
        $("crumb-group").dataset.i18n = link.closest(".nav-group").querySelector(".nav-heading").dataset.i18n;
      } else {
        link.removeAttribute("aria-current");
      }
    });
    $("crumb-title").dataset.i18n = `nav.${name}`;
    [$("crumb-group"), $("crumb-title")].forEach((node) => { node.textContent = t(node.dataset.i18n); });
    labelNavigation();
    if (name === "regras" && !slots.regras.data) loadRules();
    if (name === "deducoes" && !slots.deducoes.request) compareModels();
    if (!first) {
      setDrawer(false, false);
      window.scrollTo(0, 0);
      $("main").focus({ preventScroll: true });
    }
  }

  let preferredMode = root.dataset.mode;
  function route() {
    const name = location.hash.slice(1);
    const guided = !modules.includes(name) && preferredMode === "guided";
    root.dataset.mode = guided ? "guided" : "complete";
    $("guided").setAttribute("aria-pressed", String(guided));
    $("complete").setAttribute("aria-pressed", String(!guided));
    showModule(modules.includes(name) ? name : current || "simulador");
    labelNavigation();
  }

  for (const mode of ["guided", "complete"]) {
    $(mode).onclick = () => {
      preferredMode = mode;
      remember("irpf-local-mode", mode);
      history.replaceState(null, "", location.pathname + location.search);
      setDrawer(false, false);
      route();
      window.scrollTo(0, 0);
    };
  }

  // Guided forms are separate from the complete view's versioned project fields.
  const [income, deductions] = $("guide").querySelectorAll("form");
  const steps = [income, deductions, $("guide-result")];
  function step(index) {
    steps.forEach((node, i) => { node.hidden = i !== index; });
    $("guide").querySelectorAll("li").forEach((node, i) => {
      node.setAttribute("aria-current", i === index ? "step" : "false");
    });
    const heading = $("guide-title");
    heading.dataset.i18n = ["guide.income", "guide.deductions", "guide.result"][index];
    heading.textContent = t(heading.dataset.i18n);
    heading.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  $("guide").querySelectorAll('[data-i18n="guide.back"]').forEach((button, index) => {
    button.onclick = () => step(index);
  });
  $("guide").querySelectorAll("input[inputmode=decimal]").forEach(input => {
    input.onblur = () => { if (input.value) reformatMoney(input); };
  });
  const monthly = $("guide-month");
  const annual = $("guide-year");
  annual.dataset.required = "";
  monthly.oninput = () => {
    const parsed = parseMoney(monthly.value, monthly.id);
    annual.value = parsed.value ? amount(fixed(cents(parsed.value) * 12n, 2, ["", "."])) : "";
    setFieldError(annual, null);
  };
  annual.oninput = () => {
    monthly.value = "";
    setFieldError(monthly, null);
  };
  $("sample").onclick = () => {
    writeMoney(monthly.id, "5800");
    writeMoney(annual.id, "69600");
    writeMoney("guide-tax", "3200");
  };

  let earnings;
  income.onsubmit = event => {
    event.preventDefault();
    const month = readMoney(monthly.id);
    const year = readMoney(annual.id);
    const tax = readMoney("guide-tax");
    if ([month, year, tax].includes(null)) return income.querySelector('[aria-invalid="true"]')?.focus();
    earnings = { renda_tributavel_anual: year, irrf_retido: tax };
    step(1);
  };

  $("skip").onclick = () => {
    deductions.reset();
    deductions.requestSubmit();
  };
  deductions.onsubmit = event => {
    event.preventDefault();
    const body = {
      ...earnings, inss: readMoney("guide-inss"), dependentes: readCount("guide-people"),
      despesas_medicas: readMoney("guide-health"), pgbl: readMoney("guide-pension"),
    };
    const school = readMoney("guide-school");
    if ([...Object.values(body), school].includes(null)) return deductions.querySelector('[aria-invalid="true"]')?.focus();
    body.despesas_educacao = [{ pessoa: "titular", valor: school }];
    step(2);
    slots.guide.target.textContent = t("guide.wait");
    load("guide", () => postJson("/api/deducoes", body));
  };

  defineSlot("guide", { render(result, slot) {
    const best = result.recomendacao.modelo;
    const model = best === "completa" ? result.completa : result.simplificada;
    const refund = cents(model.imposto_a_restituir) > 0n;
    const verdict = refund ? "guide.refund" : cents(model.imposto_a_pagar) > 0n
      ? "guide.pay" : cents(model.imposto_devido) === 0n ? "guide.zero" : "guide.settled";
    paint(slot.target, html`
      <div class="panel guide-balance">
        <p>${t("guide.estimate")}</p>
        <h2>${t(verdict)}</h2>
        <strong>${money(refund ? model.imposto_a_restituir : model.imposto_a_pagar)}</strong>
      </div>
      <div class="panel form">
        <h2>${result.recomendacao.texto}</h2>
        <p>${t("guide.compare")}</p>
        ${compareBars([
          { label: t("ded.standard"), value: result.simplificada.imposto_devido, main: best === "simplificada" },
          { label: t("ded.itemized"), value: result.completa.imposto_devido, main: best === "completa" },
        ], "guide")}
        ${(result.avisos || []).map(note => html`<p class="notice warn">${note}</p>`)}
        <p>${t("guide.copy")}</p>
        ${legalNotes(result.legal_basis, "guide-legal")}
      </div>`);
  } });

  function setDrawer(open, restoreFocus = true) {
    if ((root.dataset.drawer === "open") === open) return;
    root.dataset.drawer = open ? "open" : "closed";
    $("scrim").hidden = !open;
    $("stage").inert = open;
    $("skip-link").inert = open;
    $("menu-button").setAttribute("aria-expanded", String(open));
    if (open) $("nav").querySelector('[aria-current="page"]').focus();
    else if (restoreFocus) $("menu-button").focus();
  }

  function setRail(collapsed) {
    root.dataset.rail = collapsed ? "1" : "0";
    const button = $("rail-toggle");
    button.setAttribute("aria-expanded", String(!collapsed));
    button.dataset.i18nAriaLabel = collapsed ? "nav.expand" : "nav.collapse";
    button.setAttribute("aria-label", t(button.dataset.i18nAriaLabel));
    button.title = t(button.dataset.i18nAriaLabel);
    labelNavigation();
  }

  function setTheme(theme) {
    root.dataset.theme = theme;
    const button = $("theme-toggle");
    button.dataset.i18nAriaLabel = theme === "dark" ? "theme.toLight" : "theme.toDark";
    button.setAttribute("aria-label", t(button.dataset.i18nAriaLabel));
    button.title = t(button.dataset.i18nAriaLabel);
  }

  function setLanguage(next) {
    if (next === lang || !dictionaries[next]) return;
    lang = next;
    $("update-result").replaceChildren();
    remember("irpf-local-lang", next);
    // An explicit choice replaces ?lang=, which would otherwise win on reload.
    const url = new URL(window.location.href);
    url.searchParams.delete("lang");
    window.history.replaceState(null, "", url);
    translatePage();
    document.querySelectorAll("[data-money], #guide input[inputmode=decimal]:not(:placeholder-shown)").forEach(reformatMoney);
    fieldErrors.forEach((key, input) => { $(`${input.id}-error`).textContent = t(key); });
    ["renda-mensal", "renda-anual", "dividendos"].forEach((id) => {
      const { value } = parseMoney($(id).value, id);
      if (value) setSlider(id, value);
    });
    Object.values(drops).forEach((drop) => drop.refresh());
    $("toast").classList.remove("is-on");
    $("toast").textContent = "";
    announce("");
    clearWarnings();
    Object.values(slots).forEach((slot) => {
      if (!slot.request) return;
      if (slot.target) slot.target.hidden = true;
      load(slot.name, slot.request);
    });
  }

  // ------------------------------------------------------------------ events

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.copy !== undefined) {
      copyFrom(button);
    } else if (button.dataset.lang) {
      setLanguage(button.dataset.lang);
    } else if (button.dataset.severity) {
      severity = button.dataset.severity;
      refreshAudit();
    } else if (button.dataset.action) {
      if (button.getAttribute("aria-busy") === "true") return;
      button.setAttribute("aria-busy", "true");
      try {
        await actions[button.dataset.action]();
      } finally {
        button.removeAttribute("aria-busy");
      }
    }
  });

  document.addEventListener("change", (event) => {
    const index = event.target.dataset.review;
    if (index === undefined) return;
    if (event.target.checked) reviewed.add(index);
    else reviewed.delete(index);
    refreshAudit();
  });

  // A file dropped outside a zone must not make the browser leave the page.
  ["dragover", "drop"].forEach((type) => window.addEventListener(type, (event) => event.preventDefault()));

  document.querySelectorAll("[data-money]").forEach((input) => {
    input.addEventListener("blur", () => reformatMoney(input));
  });
  ["renda-mensal", "renda-anual", "dividendos"].forEach((id) => {
    $(id).addEventListener("input", () => onSimInput(id, readMoney(id)));
    $(`${id}-slider`).addEventListener("input", (event) => {
      const value = `${event.target.value}.00`;
      writeMoney(id, value);
      onSimInput(id, value);
    });
  });
  $("annual-relink").addEventListener("click", () => {
    const monthly = readMoney("renda-mensal");
    if (monthly === null) return;
    setAnnualLinked(true);
    linkAnnual(monthly);
    $("renda-anual").focus();
    simulate();
  });
  $("alta-renda").addEventListener("change", () => {
    if (slots.simulador.data) renderSimulation(slots.simulador.data, slots.simulador);
  });
  $("deducoes-form").addEventListener("input", () => {
    editing("deducoes");
    compareSoon();
  });
  ["sim-form", "deducoes-form"].forEach((id) => $(id).addEventListener("submit", (event) => event.preventDefault()));

  $("menu-button").addEventListener("click", () => setDrawer(true));
  $("drawer-close").addEventListener("click", () => setDrawer(false));
  $("scrim").addEventListener("click", () => setDrawer(false));
  $("nav").addEventListener("click", (event) => {
    const link = event.target.closest("[data-nav]");
    if (link && link.dataset.nav === current) setDrawer(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setDrawer(false);
    if (event.key !== "Tab" || root.dataset.drawer !== "open") return;
    const first = $("drawer-close");
    const last = $("nav").querySelector('[data-nav="regras"]');
    if (event.shiftKey ? document.activeElement === first : document.activeElement === last) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  });
  compactLayout.addEventListener("change", () => {
    const sidebarFocus = $("sidebar").contains(document.activeElement);
    setDrawer(false, false);
    if (compactLayout.matches && sidebarFocus) $("menu-button").focus();
    if (!compactLayout.matches && (document.activeElement === $("menu-button") || document.activeElement === $("drawer-close"))) {
      $("nav").querySelector('[aria-current="page"]').focus();
    }
    labelNavigation();
  });
  $("rail-toggle").addEventListener("click", () => {
    const collapsed = root.dataset.rail !== "1";
    remember("irpf-local-rail", collapsed ? "1" : "0");
    setRail(collapsed);
  });
  $("theme-toggle").addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    remember("irpf-local-theme", next);
    setTheme(next);
  });
  $("skip-link").addEventListener("click", (event) => {
    event.preventDefault();
    $("main").focus();
  });
  window.addEventListener("hashchange", route);

  // ------------------------------------------------------------------- start

  setTheme(root.dataset.theme);
  setRail(root.dataset.rail === "1");
  document.querySelectorAll("[data-money]").forEach(reformatMoney);
  ["renda-mensal", "renda-anual", "dividendos"].forEach((id) => setSlider(id, parseMoney($(id).value, id).value));
  route();
  translatePage();

  simulate();
})();
