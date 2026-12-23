(() => {
  const token = document.querySelector('meta[name="irpf-token"]').content;
  const themeToggle = document.getElementById("theme-toggle");
  const THEME_KEY = "irpf-local-theme";
  let lastSim = null;
  let lastB3 = null;
  let debounceTimer = 0;

  function applyTheme(theme) {
    const dark = theme === "dark";
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    themeToggle.setAttribute("aria-pressed", dark ? "true" : "false");
    themeToggle.textContent = dark ? "Papel Claro" : "Tinta Escura";
    localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
  }

  applyTheme(localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light");
  themeToggle.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
  });

  function moneyBR(value) {
    const text = String(value ?? "0");
    const negative = text.startsWith("-");
    const raw = negative ? text.slice(1) : text;
    const [whole, frac = "00"] = raw.split(".");
    const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    const cents = (frac + "00").slice(0, 2);
    return `${negative ? "-" : ""}R$ ${grouped},${cents}`;
  }

  function percentBR(value) {
    const text = String(value ?? "0");
    const [whole, frac = ""] = text.split(".");
    const decimals = (frac + "00").slice(0, 2);
    return `${whole},${decimals}%`.replace(/^0,/, "0,");
  }

  function rateAsPercent(value) {
    const text = String(value ?? "0");
    const negative = text.startsWith("-");
    const raw = negative ? text.slice(1) : text;
    const [whole, frac = ""] = raw.split(".");
    const digits = (whole + (frac + "0000").slice(0, 4)).replace(/^0+(?=\d)/, "");
    const padded = digits.padStart(5, "0");
    const intPart = padded.slice(0, -2).replace(/^0+(?=\d)/, "") || "0";
    const fracPart = padded.slice(-2);
    return `${negative ? "-" : ""}${intPart},${fracPart}%`;
  }

  function centsOf(value) {
    const text = String(value ?? "0");
    const negative = text.startsWith("-");
    const raw = negative ? text.slice(1) : text;
    const [whole, frac = "00"] = raw.split(".");
    const cents = BigInt(whole || "0") * 100n + BigInt((frac + "00").slice(0, 2));
    return negative ? -cents : cents;
  }

  function barWidth(value, maxValue) {
    const current = centsOf(value);
    const max = centsOf(maxValue);
    if (max <= 0n) return 0;
    const width = Number((current * 280n) / max);
    return width < 0 ? 0 : width;
  }

  async function api(path, options = {}) {
    const headers = Object.assign({ "X-IRPF-Token": token }, options.headers || {});
    const response = await fetch(path, Object.assign({}, options, { headers }));
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.erro || `falha HTTP ${response.status}`);
    }
    return payload;
  }

  function itemValue(result, codigo) {
    const item = (result.itens || []).find((entry) => entry.codigo === codigo);
    return item ? item.valor : "0";
  }

  function scheduleSim() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(runSim, 220);
  }

  function wholeAmount(text) {
    const digits = String(text || "").replace(/[^\d,.-]/g, "").replace(",", ".");
    return digits.split(".")[0] || "0";
  }

  function formatMoneyInput(text) {
    return `${wholeAmount(text)}.00`;
  }

  function syncAnnualFromMonthly(monthlyWhole) {
    const anual = document.getElementById("renda-anual");
    const anualSlider = document.getElementById("renda-anual-slider");
    const estimated = String(BigInt(monthlyWhole || "0") * 12n);
    anualSlider.value = estimated;
    anual.value = `${estimated}.00`;
  }

  function syncSlider(sliderId, inputId) {
    const slider = document.getElementById(sliderId);
    const input = document.getElementById(inputId);
    slider.addEventListener("input", () => {
      input.value = `${slider.value}.00`;
      if (inputId === "renda-mensal") syncAnnualFromMonthly(slider.value);
      scheduleSim();
    });
    input.addEventListener("input", () => {
      const whole = wholeAmount(input.value);
      slider.value = whole;
      if (inputId === "renda-mensal") syncAnnualFromMonthly(whole);
      scheduleSim();
    });
    input.addEventListener("blur", () => {
      input.value = formatMoneyInput(input.value);
    });
  }

  async function runSim() {
    const status = document.getElementById("sim-status");
    status.textContent = "Calculando no motor Decimal local…";
    const body = {
      renda_mensal: document.getElementById("renda-mensal").value,
      renda_anual: document.getElementById("renda-anual").value,
      dividendos_mensais: document.getElementById("dividendos").value,
    };
    try {
      const result = await api("/api/simular-2026", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      lastSim = result;
      renderSim(result);
      status.textContent = result.lei;
    } catch (error) {
      status.textContent = error.message;
    }
  }

  function renderSim(result) {
    const monthly = (result.comparacao && result.comparacao.mensal) || {
      regra_anterior: itemValue(result, "imposto_tabela_mensal"),
      lei_15270: result.totais.imposto_mensal_devido,
      economia: "0.00",
      aliquota_efetiva: "0",
    };
    const annual = (result.comparacao && result.comparacao.anual) || {
      economia: "0.00",
    };
    const maxBar = centsOf(monthly.regra_anterior) > centsOf(monthly.lei_15270)
      ? monthly.regra_anterior
      : monthly.lei_15270;
    document.getElementById("bar-old").setAttribute("width", String(barWidth(monthly.regra_anterior, maxBar) || 2));
    document.getElementById("bar-new").setAttribute("width", String(barWidth(monthly.lei_15270, maxBar) || 2));
    document.getElementById("bar-old-label").textContent = moneyBR(monthly.regra_anterior);
    document.getElementById("bar-new-label").textContent = moneyBR(monthly.lei_15270);
    document.getElementById("bar-save-label").textContent = moneyBR(monthly.economia);
    document.getElementById("kpi-mensal").textContent = moneyBR(result.totais.imposto_mensal_devido);
    document.getElementById("kpi-anual").textContent = moneyBR(result.totais.imposto_anual_devido);
    document.getElementById("kpi-economia-anual").textContent = moneyBR(annual.economia);
    document.getElementById("kpi-aliquota").textContent = rateAsPercent(monthly.aliquota_efetiva);
    document.getElementById("kpi-div").textContent = moneyBR(result.totais.irrf_dividendos_mensal);
    const showMin = document.getElementById("alta-renda").checked;
    document.getElementById("kpi-minimo").textContent = showMin
      ? moneyBR(result.totais.tributacao_minima_devida)
      : "oculto";
  }

  document.getElementById("legal-tags").addEventListener("click", (event) => {
    const button = event.target.closest("[data-article]");
    if (!button || !lastSim) return;
    const panel = document.getElementById("citation-panel");
    const notes = (lastSim.citacoes && lastSim.citacoes[button.dataset.article]) || [];
    panel.hidden = false;
    panel.innerHTML = notes.map((note) => `<p>${escapeHtml(note)}</p>`).join("");
  });

  document.getElementById("alta-renda").addEventListener("change", () => {
    if (lastSim) renderSim(lastSim);
  });

  function escapeHtml(text) {
    return String(text)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function setWorkspace(name) {
    document.querySelectorAll(".tab").forEach((tab) => {
      const active = tab.dataset.workspace === name;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".workspace").forEach((panel) => {
      const active = panel.id === `workspace-${name}`;
      panel.classList.toggle("is-active", active);
      panel.hidden = !active;
    });
    if (name === "regras") loadRules();
  }

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => setWorkspace(tab.dataset.workspace));
  });

  function pillClass(label) {
    if (label.startsWith("Isento")) return "isento";
    if (label.startsWith("DARF")) return "darf";
    return "acumulado";
  }

  function renderB3(result) {
    lastB3 = result;
    const status = document.getElementById("b3-status");
    status.textContent = result.aviso || `${result.eventos} eventos lidos neste computador.`;
    const kpis = document.getElementById("b3-kpis");
    kpis.hidden = false;
    kpis.innerHTML = `
      <article><span>DARF 6015 total</span><strong class="mono">${moneyBR(result.kpis.darf_6015_total)}</strong></article>
      <article><span>Meses isentos ≤ R$ 20k</span><strong class="mono">${result.kpis.meses_isentos}</strong></article>
      <article><span>IRRF dedo-duro</span><strong class="mono">${moneyBR(result.kpis.irrf_dedo_duro)}</strong></article>
      <article><span>DARF residual</span><strong class="mono">${moneyBR(result.kpis.darf_acumulado)}</strong></article>
    `;
    const buckets = document.getElementById("b3-buckets");
    buckets.hidden = false;
    const labels = {
      operacoes_comuns: "Operações Comuns",
      day_trade: "Day Trade",
      fii_fiagro: "FII/FIAGRO",
    };
    buckets.innerHTML = Object.entries(result.prejuizo_acumulado).map(([key, value]) => (
      `<article><span>${labels[key] || key}</span><strong class="mono">${moneyBR(value)}</strong></article>`
    )).join("");
    const card = document.getElementById("b3-table-card");
    card.hidden = false;
    const tbody = document.querySelector("#b3-table tbody");
    tbody.innerHTML = result.meses.map((month) => {
      const pills = (month.status || []).map((label) => (
        `<span class="status-pill ${pillClass(label)}">${escapeHtml(label)}</span>`
      )).join("");
      return `<tr>
        <td class="mono">${escapeHtml(month.ano_mes)}</td>
        <td class="mono">${moneyBR(month.vendas_acoes_swing)}</td>
        <td class="mono">${moneyBR(month.imposto_apos_irrf)}</td>
        <td class="mono">${moneyBR(month.darf_a_pagar)}</td>
        <td class="mono">${moneyBR(month.darf_acumulado_proximo)}</td>
        <td><div class="status-pills">${pills || "—"}</div></td>
      </tr>`;
    }).join("");
  }

  async function loadDemo() {
    const status = document.getElementById("b3-status");
    status.textContent = "Montando a carteira demonstrativa Zero-PII…";
    try {
      const result = await api("/api/b3-demo", { method: "POST" });
      renderB3(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const status = document.getElementById("b3-status");
    status.textContent = "Lendo os arquivos neste computador…";
    const data = new FormData();
    files.forEach((file) => data.append("file", file, file.name));
    try {
      const result = await api("/api/b3-upload", { method: "POST", body: data });
      renderB3(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  dropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    dropzone.classList.add("is-hot");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("is-hot"));
  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropzone.classList.remove("is-hot");
    uploadFiles(event.dataTransfer.files);
  });
  fileInput.addEventListener("change", () => uploadFiles(fileInput.files));
  document.getElementById("btn-demo").addEventListener("click", loadDemo);

  function download(filename, text, type) {
    const blob = new Blob([text], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }

  document.getElementById("btn-json").addEventListener("click", () => {
    if (!lastB3) return;
    download("darf-6015.json", JSON.stringify(lastB3, null, 2), "application/json");
  });

  document.getElementById("btn-csv").addEventListener("click", () => {
    if (!lastB3) return;
    const header = [
      "ano_mes",
      "vendas_acoes_swing",
      "isencao_acoes",
      "imposto_apos_irrf",
      "darf_a_pagar",
      "darf_acumulado_proximo",
      "status",
    ];
    const lines = [header.join(",")];
    lastB3.meses.forEach((month) => {
      lines.push([
        month.ano_mes,
        month.vendas_acoes_swing,
        month.isencao_acoes,
        month.imposto_apos_irrf,
        month.darf_a_pagar,
        month.darf_acumulado_proximo,
        `"${(month.status || []).join(" | ")}"`,
      ].join(","));
    });
    download("darf-6015.csv", lines.join("\n"), "text/csv");
  });

  async function loadRules() {
    const status = document.getElementById("rules-status");
    try {
      const result = await fetch("/api/rules").then((response) => response.json());
      if (!result.ok) throw new Error(result.erro || "falha na integridade");
      status.textContent = `${result.lei} · vigência ${result.vigencia}`;
      document.getElementById("rules-kpis").innerHTML = `
        <div><dt>Ano-calendário</dt><dd class="mono">${result.integridade.ano_calendario}</dd></div>
        <div><dt>Versão das regras</dt><dd class="mono">${escapeHtml(result.integridade.versao)}</dd></div>
        <div><dt>DARF</dt><dd class="mono">${escapeHtml(result.integridade.darf)}</dd></div>
        <div><dt>Ativos classificados</dt><dd class="mono">${result.integridade.ativos}</dd></div>
      `;
      document.getElementById("rules-citations").innerHTML = result.citacoes.map((block) => (
        `<article><h3>${escapeHtml(block.titulo)}</h3>${
          block.legal_basis.map((note) => `<p>${escapeHtml(note)}</p>`).join("")
        }</article>`
      )).join("");
    } catch (error) {
      status.textContent = error.message;
    }
  }

  syncSlider("renda-mensal-slider", "renda-mensal");
  syncSlider("renda-anual-slider", "renda-anual");
  syncSlider("dividendos-slider", "dividendos");
  runSim();
})();
