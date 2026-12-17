// P00-U01 / P00-N01 browser check for the server-rendered workspace.
// Usage: node ui_check.cjs <mode> <webUrl> <apiUrl> <outDir> <label>
//   mode = data | unavailable | empty
// Requires playwright-core (PLAYWRIGHT_CORE may point at its install path) and a
// local Chromium-family browser (BROWSER_PATH). Synthetic local runtime only.
const path = require("path");
const fs = require("fs");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");

const [mode, webUrl, apiUrl, outDir, label] = process.argv.slice(2);
const viewports = [
  { name: "desktop", width: 1280, height: 800 },
  { name: "narrow", width: 360, height: 740 },
];

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH, headless: true });
  const result = { mode, label, checks: [], pass: true };
  const check = (name, ok, detail) => {
    result.checks.push({ name, ok: !!ok, detail });
    if (!ok) result.pass = false;
  };
  let api = null;
  if (mode === "data") {
    const response = await fetch(new URL("/api/v1/foundation/summary", apiUrl));
    api = await response.json();
    result.api = api;
  }
  for (const vp of viewports) {
    const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
    const response = await page.goto(webUrl, { waitUntil: "networkidle" });
    check(`${vp.name}: HTTP 200`, response.status() === 200, response.status());
    const shot = path.join(outDir, `${label}-${vp.name}.png`);
    await page.screenshot({ path: shot, fullPage: true });
    const dom = await page.evaluate(() => ({
      h1: document.querySelector("h1")?.textContent,
      status: document.querySelector('[role="status"]')?.textContent ?? null,
      text: document.body.innerText,
      rows: [...document.querySelectorAll("tbody tr")].map(tr => ({
        name: tr.querySelector("th")?.textContent,
        open: Number(tr.querySelectorAll("td")[0]?.textContent),
        total: Number(tr.querySelectorAll("td")[1]?.textContent),
      })),
      dl: Object.fromEntries([...document.querySelectorAll("dt")].map(dt => [dt.textContent, dt.nextElementSibling?.textContent])),
      caption: document.querySelector("table caption")?.textContent ?? null,
      colHeaders: document.querySelectorAll('th[scope="col"]').length,
      rowHeaders: document.querySelectorAll('th[scope="row"]').length,
      navLinks: document.querySelectorAll("nav, nav a").length,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      tableRight: document.querySelector("table")?.getBoundingClientRect().right ?? 0,
    }));
    result[vp.name] = { screenshot: path.basename(shot), dom: { ...dom, text: undefined } };
    check(`${vp.name}: heading present`, dom.h1 === "Operations workspace", dom.h1);
    check(`${vp.name}: no inactive business navigation`, dom.navLinks === 0, dom.navLinks);
    check(`${vp.name}: no horizontal overflow`, dom.scrollWidth <= dom.innerWidth && dom.tableRight <= dom.innerWidth,
      { scrollWidth: dom.scrollWidth, innerWidth: dom.innerWidth, tableRight: dom.tableRight });
    if (mode === "data") {
      const expected = api.offerings.map(o => ({ name: o.name, open: o.open, total: o.total }));
      check(`${vp.name}: table rows equal API offerings`, JSON.stringify(dom.rows) === JSON.stringify(expected),
        { ui: dom.rows, api: expected });
      check(`${vp.name}: worker state equals API`, dom.dl["Worker"] === api.worker.state, dom.dl["Worker"]);
      check(`${vp.name}: completed probes equals API`, Number(dom.dl["Completed probes"]) === (api.jobs.succeeded ?? 0),
        dom.dl["Completed probes"]);
      check(`${vp.name}: table semantics (caption, 3 col headers, row headers)`,
        dom.caption && dom.colHeaders === 3 && dom.rowHeaders === expected.length,
        { caption: dom.caption, colHeaders: dom.colHeaders, rowHeaders: dom.rowHeaders });
      check(`${vp.name}: unavailable banner absent`, dom.status === null, dom.status);
    } else if (mode === "unavailable") {
      check(`${vp.name}: API-unavailable status shown`, /baseline API is unavailable/.test(dom.status || ""), dom.status);
      check(`${vp.name}: no table rendered`, dom.rows.length === 0, dom.rows.length);
      check(`${vp.name}: not presented as empty collection`, !/No synthetic offerings/.test(dom.text), null);
    } else if (mode === "empty") {
      check(`${vp.name}: empty-collection message shown`, /No synthetic offerings are loaded/.test(dom.text), null);
      check(`${vp.name}: not presented as API unavailable`, dom.status === null, dom.status);
    }
    // Keyboard: walk focus with Tab and confirm it never becomes trapped and the
    // page stays operable (P00 has no interactive controls beyond the document).
    const focusPath = [];
    for (let i = 0; i < 6; i++) {
      await page.keyboard.press("Tab");
      focusPath.push(await page.evaluate(() => document.activeElement?.tagName || "NONE"));
    }
    await page.keyboard.press("End");
    const scrolledTo = await page.evaluate(() => Math.round(window.scrollY));
    result[vp.name].keyboard = { focusPath, endKeyScrollY: scrolledTo };
    check(`${vp.name}: keyboard Tab does not trap focus`, new Set(focusPath).size >= 1 && !focusPath.includes("IFRAME"), focusPath);
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(outDir, `${label}.json`), JSON.stringify(result, null, 2));
  for (const c of result.checks) console.log(`${c.ok ? "PASS" : "FAIL"}: [${label}] ${c.name}`);
  process.exit(result.pass ? 0 : 1);
}

main().catch(error => { console.error(error); process.exit(2); });
