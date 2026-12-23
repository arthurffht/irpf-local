// Run in a fresh local UI tab with synthetic data only. Repeat at desktop,
// tablet and phone widths. The promise rejects on the first failed check.
(async () => {
  const one = (selector) => document.querySelector(selector);
  const all = (selector) => [...document.querySelectorAll(selector)];
  const click = (selector) => one(selector).click();
  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const check = (condition, message) => {
    if (!condition) throw new Error(message);
  };
  async function until(ready, message) {
    for (let i = 0; i < 200; i++) {
      if (ready()) return;
      await delay(25);
    }
    throw new Error(message);
  }
  function input(id, value) {
    const field = one("#" + id);
    field.value = value;
    field.dispatchEvent(new Event("input", { bubbles: true }));
  }
  async function visit(name) {
    location.hash = name;
    await until(() => !one("#workspace-" + name).hidden, "Navigation to " + name);
  }
  const compact = matchMedia("(max-width: 960px)").matches;
  const violations = [];
  const record = (event) => violations.push(event.violatedDirective);
  document.addEventListener("securitypolicyviolation", record);
  try {
    await visit("simulador");
    const theme = document.documentElement.dataset.theme;
    click("#theme-toggle");
    check(document.documentElement.dataset.theme !== theme, "Theme switch");
    click("#theme-toggle");
    if (compact) {
      click("#menu-button");
      check(one("#stage").inert && one("#skip-link").inert, "Drawer background");
      check(document.activeElement.matches("[aria-current=page]"), "Drawer focus");
      document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
      check(document.activeElement === one("#menu-button") && !one("#stage").inert, "Escape");
      click("#menu-button");
      click('[data-nav="deducoes"]');
      await until(() => document.activeElement === one("#main"), "Drawer route focus");
    } else {
      click("#rail-toggle");
      check(one("#rail-toggle").getAttribute("aria-expanded") ===
        String(document.documentElement.dataset.rail === "0"), "Rail state");
      click("#rail-toggle");
    }
    for (const action of ["simulador", "deducoes", "b3", "cripto-exterior", "pgd-completo", "audit"]) {
      click('[data-action="demo-' + action + '"]');
    }
    await visit("regras");
    await until(() => !one("[aria-busy]") && one("[data-review]"), "Demo load");
    click("[data-review]");
    click('[data-severity="media"]');
    for (const lang of ["en", "pt-BR"]) {
      click('[data-lang="' + lang + '"]');
      const en = lang === "en";
      const frame = () => one("#dossier-frame").contentDocument;
      await until(() => !one("[aria-busy]") && !one("#dossier").hidden &&
        !one('[data-action="print-dossier"]').disabled &&
        frame()?.documentElement?.lang === lang && frame().styleSheets.length === 1, "Dossier " + lang);
      check(document.documentElement.lang === lang, "Page language");
      check(one("[data-review]").checked && one("[data-severity=media]").ariaPressed === "true", "Review state");
      check(frame().body.textContent.includes(en ? "R$ 3,561.50" : "R$ 3.561,50"), "Dossier amount");
      check(one("#ded-edu-titular-warning").textContent.includes(en ? "3,561.50" : "3.561,50"), "Warning");
      check(one(".holdings .long [data-copy]").dataset.copy.includes("custo médio"), "Official PGD text");
      for (const link of all("[data-nav]")) {
        await visit(link.dataset.nav);
        const page = one(".workspace:not([hidden])");
        const text = [page.innerText, ...all(".workspace:not([hidden]) [aria-label]").map(n => n.ariaLabel)].join(" ");
        const leak = en ? /\b(imposto|isenção|ações|valor|renda|dedução|arquivo|mês|custo|quantidade|anual|venda|compra)\b/i
          : /\b(tax|income|sales|cost|loss|upload|copy|download|day trade|monthly|annual|next step|reviewed)\b/i;
        check(!leak.test(text), "Language leak in " + link.dataset.nav + " " + text.match(leak)?.[0]);
        check(!page.querySelector(".notice.danger:not([hidden])"), "Error in " + link.dataset.nav);
        check(document.documentElement.scrollWidth <= document.documentElement.clientWidth, "Overflow in " + link.dataset.nav);
      }
    }
    await visit("simulador");
    input("renda-mensal", "1.234,56");
    check(one("#renda-anual").value === "14.814,72", "Linked annual amount");
    input("renda-mensal", "1..2");
    await delay(300);
    click('[data-lang="en"]');
    await delay(300);
    check(one("#renda-mensal-error").textContent.includes("Enter an amount"), "Translated validation");
    check(!one("[data-slot=simulador]").textContent && !one("[data-slot=simulador]").ariaBusy, "Stale amount");
    input("renda-mensal", "6,500.01");
    await until(() => one("[data-slot=simulador] .figure"), "Recovery after invalid input");
    check(one("#renda-anual").value === "78,000.12", "Exact cents");
    await visit("b3");
    const transfer = new DataTransfer();
    transfer.items.add(new File(["date,side,ticker,quantity,price\n2026-02-03,buy,PETR4,2,10.01\n"], "example.csv"));
    one("#drop-b3").dispatchEvent(new DragEvent("drop", { dataTransfer: transfer, bubbles: true }));
    await until(() => !one("#b3-results").ariaBusy && one("#b3-results .stats"), "CSV upload");
    click('#drop-b3 [data-drop-action="clear"]');
    check(!one("#b3-results").textContent && document.activeElement === one("#file-b3"), "Clear upload");
    check(!violations.length, "CSP violation " + violations.join(", "));
    check(performance.getEntriesByType("resource").every(entry =>
      entry.name === "about:srcdoc" || new URL(entry.name).origin === location.origin), "External request");
    return { width: innerWidth, modules: all("[data-nav]").length, languages: 2 };
  } finally {
    document.removeEventListener("securitypolicyviolation", record);
  }
})();
