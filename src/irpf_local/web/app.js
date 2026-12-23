(() => {
  const token = document.querySelector('meta[name="irpf-token"]').content;
  const themeToggle = document.getElementById("theme-toggle");
  const THEME_KEY = "irpf-local-theme";
  let lastSim = null;
  let lastB3 = null;
  let lastPgd = null;
  let lastDeducoes = null;
  let lastCripto = null;
  let lastExterior = null;
  let lastAudit = null;
  let lastDossieHtml = "";
  let debounceTimer = 0;
  let deducoesTimer = 0;

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const toast = document.getElementById("copy-toast");

  function applyTheme(theme) {
    const dark = theme === "dark";
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    themeToggle.setAttribute("aria-pressed", dark ? "true" : "false");
    themeToggle.textContent = dark ? "Papel Claro" : "Tinta Escura";
    localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
  }

  function showToast(message) {
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("is-on");
    window.clearTimeout(toast._hide);
    toast._hide = window.setTimeout(() => toast.classList.remove("is-on"), 1800);
  }

  function setFigure(id, text) {
    const node = document.getElementById(id);
    if (!node) return;
    node.textContent = text;
    if (!reduceMotion) {
      node.animate(
        [{ opacity: 0.35, transform: "translateY(3px)" }, { opacity: 1, transform: "none" }],
        { duration: 180, easing: "cubic-bezier(0.22, 1, 0.36, 1)" }
      );
    }
  }

  applyTheme(localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light");
  themeToggle.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
  });

  function formatLooseMoney(text) {
    return String(text ?? "").replace(/-?\d+\.\d{2}(?!\d)(?!%)/g, (match) => moneyBR(match));
  }

  function severityLabel(value) {
    return { alta: "Alta", media: "Média", info: "Info" }[value] || value;
  }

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
    const width = Number((current * 250n) / max);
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
    setFigure("kpi-mensal", moneyBR(result.totais.imposto_mensal_devido));
    setFigure("kpi-anual", moneyBR(result.totais.imposto_anual_devido));
    setFigure("kpi-economia-anual", moneyBR(annual.economia));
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
    if (name === "deducoes") scheduleDeducoes();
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

  function copyButton(value) {
    return `<button type="button" class="btn-copy" data-copy="${escapeHtml(value)}">Copiar</button>`;
  }

  function copyCell(value, rendered, wrap) {
    const klass = wrap ? "copy-cell copy-cell-wrap" : "copy-cell";
    return `<div class="${klass}"><span>${rendered}</span>${copyButton(value)}</div>`;
  }

  function renderPgd(result) {
    lastPgd = result;
    const status = document.getElementById("pgd-status");
    status.textContent = result.aviso || `Fichas PGD ${result.ano_calendario} montadas neste computador.`;
    document.getElementById("pgd-export").hidden = false;
    const alertas = (result.proventos && result.proventos.alertas_art_6a) || [];
    const alertBox = document.getElementById("pgd-alertas");
    if (alertas.length) {
      alertBox.hidden = false;
      alertBox.innerHTML = alertas.map((item) => (
        `<p>Lei nº 15.270/2025, art. 6º-A: ${escapeHtml(item.pagador)} pagou ${moneyBR(item.dividendos)} em ${escapeHtml(item.ano_mes)}. IRRF estimado de 10%: ${moneyBR(item.irrf_art_6a)}.</p>`
      )).join("");
    } else {
      alertBox.hidden = true;
      alertBox.innerHTML = "";
    }

    const bensCard = document.getElementById("pgd-bens-card");
    bensCard.hidden = false;
    document.querySelector("#pgd-bens-table tbody").innerHTML = (result.bens_e_direitos || []).map((item) => (
      `<tr>
        <td>${copyCell(item.grupo_codigo, escapeHtml(item.grupo_codigo))}</td>
        <td class="mono">${copyCell(item.ticker, escapeHtml(item.ticker))}</td>
        <td class="mono">${copyCell(item.quantidade, escapeHtml(item.quantidade))}</td>
        <td class="mono">${copyCell(item.custo_medio, moneyBR(item.custo_medio))}</td>
        <td class="mono">${copyCell(item.situacao_31_12, moneyBR(item.situacao_31_12))}</td>
        <td class="discriminacao">${copyCell(item.discriminacao, escapeHtml(item.discriminacao), true)}</td>
      </tr>`
    )).join("") || `<tr><td colspan="6">Nenhum bem em 31/12.</td></tr>`;

    document.getElementById("pgd-isentos-card").hidden = false;
    document.querySelector("#pgd-isentos-table tbody").innerHTML = (result.rendimentos_isentos || []).map((item) => (
      `<tr>
        <td class="mono">${copyCell(item.codigo, escapeHtml(item.codigo))}</td>
        <td>${copyCell(item.descricao, escapeHtml(item.descricao), true)}</td>
        <td class="mono">${copyCell(item.valor, moneyBR(item.valor))}</td>
      </tr>`
    )).join("");

    document.getElementById("pgd-exclusiva-card").hidden = false;
    document.querySelector("#pgd-exclusiva-table tbody").innerHTML = (result.rendimentos_exclusivos || []).map((item) => (
      `<tr>
        <td class="mono">${copyCell(item.codigo, escapeHtml(item.codigo))}</td>
        <td>${copyCell(item.descricao, escapeHtml(item.descricao), true)}</td>
        <td class="mono">${copyCell(item.valor_bruto, moneyBR(item.valor_bruto))}</td>
        <td class="mono">${copyCell(item.valor_liquido, moneyBR(item.valor_liquido))}</td>
        <td class="mono">${copyCell(item.irrf, moneyBR(item.irrf))}</td>
      </tr>`
    )).join("");

    document.getElementById("pgd-rv-card").hidden = false;
    document.querySelector("#pgd-rv-table tbody").innerHTML = (result.renda_variavel || []).map((month) => {
      const prejuizo = `${moneyBR(month.operacoes_comuns.prejuizo_acumulado)} / ${moneyBR(month.day_trade.prejuizo_acumulado)} / ${moneyBR(month.fii_fiagro.prejuizo_acumulado)}`;
      return `<tr>
        <td class="mono nowrap">${escapeHtml(month.ano_mes)}</td>
        <td class="mono">${copyCell(month.operacoes_comuns.resultado, moneyBR(month.operacoes_comuns.resultado))}</td>
        <td class="mono">${copyCell(month.day_trade.resultado, moneyBR(month.day_trade.resultado))}</td>
        <td class="mono">${copyCell(month.fii_fiagro.resultado, moneyBR(month.fii_fiagro.resultado))}</td>
        <td class="mono">${copyCell(prejuizo, escapeHtml(prejuizo))}</td>
        <td class="mono">${copyCell(month.irrf_dedo_duro, moneyBR(month.irrf_dedo_duro))}</td>
        <td class="mono">${copyCell(month.darf_6015, moneyBR(month.darf_6015))}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="7">Nenhuma operação no ano.</td></tr>`;
  }

  async function loadPgdDemo() {
    const status = document.getElementById("pgd-status");
    status.textContent = "Montando as fichas da carteira demonstrativa Zero-PII…";
    try {
      const result = await api("/api/pgd-demo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ year: 2026 }),
      });
      renderPgd(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  async function uploadPgdFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const status = document.getElementById("pgd-status");
    status.textContent = "Lendo os arquivos neste computador…";
    const data = new FormData();
    files.forEach((file) => data.append("file", file, file.name));
    try {
      const result = await api("/api/pgd-upload", {
        method: "POST",
        headers: { "X-IRPF-Year": "2026" },
        body: data,
      });
      renderPgd(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  const pgdDropzone = document.getElementById("pgd-dropzone");
  const pgdFileInput = document.getElementById("pgd-file-input");
  pgdDropzone.addEventListener("dragover", (event) => {
    event.preventDefault();
    pgdDropzone.classList.add("is-hot");
  });
  pgdDropzone.addEventListener("dragleave", () => pgdDropzone.classList.remove("is-hot"));
  pgdDropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    pgdDropzone.classList.remove("is-hot");
    uploadPgdFiles(event.dataTransfer.files);
  });
  pgdFileInput.addEventListener("change", () => uploadPgdFiles(pgdFileInput.files));
  document.getElementById("btn-pgd-demo").addEventListener("click", loadPgdDemo);

  document.body.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    const text = button.getAttribute("data-copy") || "";
    window.clearTimeout(button._copyReset);
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "Copiado ✓";
      showToast("Copiado ✓");
    } catch (_error) {
      button.textContent = "Selecione e copie";
    }
    button._copyReset = window.setTimeout(() => { button.textContent = "Copiar"; }, 1800);
  });

  document.getElementById("btn-pgd-json").addEventListener("click", () => {
    if (!lastPgd) return;
    download("fichas-pgd.json", JSON.stringify(lastPgd, null, 2), "application/json");
  });
  document.getElementById("btn-pgd-csv").addEventListener("click", () => {
    if (!lastPgd) return;
    download("fichas-pgd.csv", lastPgd.csv || "", "text/csv");
  });
  document.getElementById("btn-pgd-txt").addEventListener("click", () => {
    if (!lastPgd) return;
    download("fichas-pgd.txt", lastPgd.texto || "", "text/plain");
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

  function scheduleDeducoes() {
    window.clearTimeout(deducoesTimer);
    deducoesTimer = window.setTimeout(runDeducoes, 220);
  }

  function modeloKpis(modelo) {
    return `
      <div><dt>Dedução</dt><dd class="mono">${copyCell(modelo.deducao, moneyBR(modelo.deducao))}</dd></div>
      <div><dt>Base de cálculo</dt><dd class="mono">${copyCell(modelo.base_calculo, moneyBR(modelo.base_calculo))}</dd></div>
      <div><dt>Imposto da tabela</dt><dd class="mono">${copyCell(modelo.imposto_tabela, moneyBR(modelo.imposto_tabela))}</dd></div>
      <div><dt>Redução art. 11-A</dt><dd class="mono">${copyCell(modelo.reducao_art_11a, moneyBR(modelo.reducao_art_11a))}</dd></div>
      <div><dt>Imposto devido</dt><dd class="mono">${copyCell(modelo.imposto_devido, moneyBR(modelo.imposto_devido))}</dd></div>
      <div><dt>A pagar<span class="th-legend">ou a restituir ${moneyBR(modelo.imposto_a_restituir)}</span></dt><dd class="mono">${copyCell(modelo.imposto_a_pagar, moneyBR(modelo.imposto_a_pagar))}</dd></div>
      <div><dt>Alíquota efetiva</dt><dd class="mono">${rateAsPercent(modelo.aliquota_efetiva)}</dd></div>
    `;
  }

  function renderDeducoes(result) {
    lastDeducoes = result;
    const recText = result.recomendacao.modelo === "empate"
      ? result.recomendacao.texto
      : `O modelo ${result.recomendacao.modelo} resulta em imposto menor, com economia de ${moneyBR(result.recomendacao.economia)}.`;
    document.getElementById("deducoes-status").textContent = result.aviso || recText;
    const banner = document.getElementById("deducoes-banner");
    banner.hidden = false;
    banner.innerHTML = `${escapeHtml(recText)} ${copyButton(result.recomendacao.economia)}`;
    const avisos = document.getElementById("deducoes-avisos");
    if ((result.avisos || []).length) {
      avisos.hidden = false;
      avisos.innerHTML = result.avisos.map((item) => `<p>${escapeHtml(formatLooseMoney(item))}</p>`).join("");
    } else {
      avisos.hidden = true;
      avisos.innerHTML = "";
    }
    document.getElementById("deducoes-cards").hidden = false;
    document.getElementById("ded-simp-kpis").innerHTML = modeloKpis(result.simplificada);
    document.getElementById("ded-comp-kpis").innerHTML = modeloKpis(result.completa);
    const bars = document.getElementById("deducoes-bars");
    bars.hidden = false;
    const simpTax = result.simplificada.imposto_devido;
    const compTax = result.completa.imposto_devido;
    const maxBar = centsOf(simpTax) > centsOf(compTax) ? simpTax : compTax;
    const simpWidth = Math.max(4, Math.round((Number(centsOf(simpTax)) / Math.max(1, Number(centsOf(maxBar)))) * 100));
    const compWidth = Math.max(4, Math.round((Number(centsOf(compTax)) / Math.max(1, Number(centsOf(maxBar)))) * 100));
    document.getElementById("bar-simplificada").style.width = `${simpWidth}%`;
    document.getElementById("bar-completa").style.width = `${compWidth}%`;
    document.getElementById("bar-simplificada-label").textContent = moneyBR(simpTax);
    document.getElementById("bar-completa-label").textContent = moneyBR(compTax);
    document.getElementById("bar-ded-save").textContent = moneyBR(result.recomendacao.economia);
    document.getElementById("card-simplificada").classList.toggle("is-cheaper", result.recomendacao.modelo === "simplificada");
    document.getElementById("card-completa").classList.toggle("is-cheaper", result.recomendacao.modelo === "completa");
  }

  async function runDeducoes() {
    const status = document.getElementById("deducoes-status");
    status.textContent = "Comparando Completa e Simplificada no motor Decimal…";
    const body = {
      renda_tributavel_anual: document.getElementById("ded-renda").value,
      dependentes: document.getElementById("ded-dependentes").value,
      despesas_medicas: document.getElementById("ded-medicas").value,
      despesas_educacao: [
        { pessoa: "titular", valor: document.getElementById("ded-edu-titular").value },
        { pessoa: "dependente_1", valor: document.getElementById("ded-edu-dep").value },
      ],
      inss: document.getElementById("ded-inss").value,
      pgbl: document.getElementById("ded-pgbl").value,
      pensao_alimenticia: document.getElementById("ded-pensao").value,
      livro_caixa: document.getElementById("ded-livro").value,
      irrf_retido: document.getElementById("ded-irrf").value,
      carne_leao: document.getElementById("ded-carne").value,
    };
    try {
      const result = await api("/api/deducoes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      renderDeducoes(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  document.getElementById("deducoes-form").addEventListener("input", scheduleDeducoes);
  document.getElementById("btn-deducoes-demo").addEventListener("click", async () => {
    try {
      const result = await api("/api/deducoes-demo", { method: "POST", body: "{}" });
      document.getElementById("ded-renda").value = result.renda_tributavel_anual;
      document.getElementById("ded-dependentes").value = String(result.deducoes.dependentes);
      document.getElementById("ded-medicas").value = result.deducoes.despesas_medicas;
      document.getElementById("ded-inss").value = result.deducoes.inss;
      document.getElementById("ded-pgbl").value = result.deducoes.pgbl_informado;
      document.getElementById("ded-irrf").value = result.irrf_e_carne_leao;
      renderDeducoes(result);
    } catch (error) {
      document.getElementById("deducoes-status").textContent = error.message;
    }
  });

  function renderCripto(result) {
    lastCripto = result;
    document.getElementById("cripto-status").textContent = result.aviso
      || `Cripto: ${result.eventos} eventos · imposto ${moneyBR(result.totais.imposto_devido)}`;
    document.getElementById("cripto-card").hidden = false;
    document.querySelector("#cripto-table tbody").innerHTML = (result.meses || []).map((month) => {
      const resultado = `${moneyBR(month.ganho)} / ${moneyBR(month.prejuizo)} / ${moneyBR(month.resultado_liquido)}`;
      return `<tr>
        <td class="mono">${escapeHtml(month.ano_mes)}</td>
        <td class="mono">${copyCell(month.vendas, moneyBR(month.vendas))}</td>
        <td>${month.isencao_35k ? "Isento ≤ R$ 35 mil" : "Tributável"}</td>
        <td class="mono">${copyCell(resultado, escapeHtml(resultado))}</td>
        <td class="mono">${copyCell(month.imposto, moneyBR(month.imposto))}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="5">Nenhuma alienação no ano.</td></tr>`;
  }

  function renderExterior(result) {
    lastExterior = result;
    const totais = result.totais;
    document.getElementById("cripto-status").textContent = result.aviso
      || `Exterior: imposto a pagar ${moneyBR(totais.imposto_a_pagar)}`;
    document.getElementById("exterior-card").hidden = false;
    document.getElementById("exterior-kpis").innerHTML = `
      <div><dt>Ganhos realizados</dt><dd class="mono">${copyCell(totais.ganhos_realizados, moneyBR(totais.ganhos_realizados))}</dd></div>
      <div><dt>Perdas realizadas</dt><dd class="mono">${copyCell(totais.perdas_realizadas, moneyBR(totais.perdas_realizadas))}</dd></div>
      <div><dt>Dividendos</dt><dd class="mono">${copyCell(totais.dividendos, moneyBR(totais.dividendos))}</dd></div>
      <div><dt>Base 15%</dt><dd class="mono">${copyCell(totais.base_calculo, moneyBR(totais.base_calculo))}</dd></div>
      <div><dt>Crédito exterior</dt><dd class="mono">${copyCell(totais.credito_imposto_exterior, moneyBR(totais.credito_imposto_exterior))}</dd></div>
      <div><dt>Imposto a pagar</dt><dd class="mono">${copyCell(totais.imposto_a_pagar, moneyBR(totais.imposto_a_pagar))}</dd></div>
      <div><dt>Prejuízo a transportar</dt><dd class="mono">${copyCell(totais.prejuizo_a_transportar, moneyBR(totais.prejuizo_a_transportar))}</dd></div>
    `;
  }

  async function uploadTabular(file, endpoint, renderer) {
    if (!file) return;
    const status = document.getElementById("cripto-status");
    status.textContent = "Lendo o arquivo neste computador…";
    const data = new FormData();
    data.append("file", file, file.name);
    try {
      const result = await api(endpoint, {
        method: "POST",
        headers: { "X-IRPF-Year": "2026" },
        body: data,
      });
      renderer(result);
    } catch (error) {
      status.textContent = error.message;
    }
  }

  function bindDrop(zoneId, inputId, endpoint, renderer) {
    const zone = document.getElementById(zoneId);
    const input = document.getElementById(inputId);
    zone.addEventListener("dragover", (event) => {
      event.preventDefault();
      zone.classList.add("is-hot");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("is-hot"));
    zone.addEventListener("drop", (event) => {
      event.preventDefault();
      zone.classList.remove("is-hot");
      uploadTabular(event.dataTransfer.files[0], endpoint, renderer);
    });
    input.addEventListener("change", () => uploadTabular(input.files[0], endpoint, renderer));
  }

  bindDrop("cripto-dropzone", "cripto-file-input", "/api/cripto-upload", renderCripto);
  bindDrop("exterior-dropzone", "exterior-file-input", "/api/exterior-upload", renderExterior);
  document.getElementById("btn-cripto-demo").addEventListener("click", async () => {
    try {
      renderCripto(await api("/api/cripto-demo", { method: "POST", body: "{}" }));
    } catch (error) {
      document.getElementById("cripto-status").textContent = error.message;
    }
  });
  document.getElementById("btn-exterior-demo").addEventListener("click", async () => {
    try {
      renderExterior(await api("/api/exterior-demo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ year: 2026 }),
      }));
    } catch (error) {
      document.getElementById("cripto-status").textContent = error.message;
    }
  });

  document.getElementById("btn-pgd-completo").addEventListener("click", async () => {
    const status = document.getElementById("pgd-status");
    status.textContent = "Montando fichas com B3, cripto e exterior demonstrativos…";
    try {
      const result = await api("/api/pgd-completo-demo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ year: 2026 }),
      });
      renderPgd(result);
    } catch (error) {
      status.textContent = error.message;
    }
  });

  function renderAudit(result) {
    lastAudit = result;
    document.getElementById("audit-status").textContent =
      `${result.resumo.total} achados · alta ${result.resumo.alta} · média ${result.resumo.media} · info ${result.resumo.info}`;
    const resumo = document.getElementById("audit-resumo");
    resumo.hidden = false;
    resumo.innerHTML = `
      <article><span>Alta</span><strong class="mono">${result.resumo.alta}</strong></article>
      <article><span>Média</span><strong class="mono">${result.resumo.media}</strong></article>
      <article><span>Info</span><strong class="mono">${result.resumo.info}</strong></article>
      <article><span>Total</span><strong class="mono">${result.resumo.total}</strong></article>
    `;
    document.getElementById("audit-cards").innerHTML = (result.achados || []).map((item) => (
      `<article class="audit-card ${escapeHtml(item.severidade)}">
        <p class="eyebrow">${escapeHtml(severityLabel(item.severidade))}</p>
        <h3>${escapeHtml(item.titulo)}</h3>
        <p>${escapeHtml(formatLooseMoney(item.detalhe))}</p>
        <p class="hint">${escapeHtml(item.remediacao)}</p>
      </article>`
    )).join("");
    document.getElementById("audit-checklist-card").hidden = false;
    document.getElementById("audit-checklist").innerHTML = (result.achados || []).map((item, index) => (
      `<label class="check-row"><input type="checkbox" data-audit-check="${index}"><span>${escapeHtml(item.titulo)}</span></label>`
    )).join("") || "<p>Nenhum risco objetivo sinalizado.</p>";
  }

  document.getElementById("btn-audit-demo").addEventListener("click", async () => {
    const status = document.getElementById("audit-status");
    status.textContent = "Auditando o caderno demonstrativo neste computador…";
    try {
      const result = await api("/api/audit-demo", { method: "POST", body: "{}" });
      renderAudit(result);
      const htmlResponse = await fetch("/api/dossie-demo", {
        method: "POST",
        headers: { "X-IRPF-Token": token },
        body: "{}",
      });
      lastDossieHtml = await htmlResponse.text();
    } catch (error) {
      status.textContent = error.message;
    }
  });
  document.getElementById("btn-print-dossie").addEventListener("click", () => {
    window.print();
  });
  document.getElementById("btn-download-dossie").addEventListener("click", () => {
    if (!lastDossieHtml) return;
    download("dossie-fiscal-2026.html", lastDossieHtml, "text/html");
    showToast("Dossiê HTML baixado");
  });

  syncSlider("renda-mensal-slider", "renda-mensal");
  syncSlider("renda-anual-slider", "renda-anual");
  syncSlider("dividendos-slider", "dividendos");
  runSim();
})();
