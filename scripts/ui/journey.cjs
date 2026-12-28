// Browser journey runner for phase UI evidence (synthetic local runtime only).
// Usage: node journey.cjs <spec.json> <outDir>
// spec: { "base": "http://127.0.0.1:3000", "steps": [ { "persona": "manager@demo", "org": "demo",
//          "path": "/services", "name": "p01-services", "narrow": true,
//          "expect": ["text that must appear"], "forbid": ["text that must not appear"],
//          "actions": [ {"fill": "selector", "value": "x"}, {"select": "selector", "value": "x"},
//                       {"click": "selector"}, {"waitFor": "text"} ] } ] }
// Requires playwright-core (PLAYWRIGHT_CORE) and a Chromium browser (BROWSER_PATH).
const fs = require("fs");
const path = require("path");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");

async function signIn(page, base, persona, org) {
  await page.goto(`${base}/login`, { waitUntil: "networkidle" });
  const form = page.locator(`form:has(input[name="subject"][value="${persona}"]):has(input[name="org"][value="${org}"])`);
  await Promise.all([page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20000 }), form.locator("button").click()]);
}

// apiExpect: { "path": "/api/v1/...", "values": ["totals.opened", ...] } — fetch the same figures from the API as the
// same persona and require each (en-GB formatted) to appear on the rendered page: UI/API consistency evidence.
async function apiValues(spec, step) {
  const api = spec.api || "http://127.0.0.1:8000";
  const login = await fetch(`${api}/api/v1/auth/synthetic-login`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject: step.persona, org: step.org || "demo" }) }).then((r) => r.json());
  const data = await fetch(api + step.apiExpect.path, { headers: { Authorization: `Bearer ${login.token}` } }).then((r) => r.json());
  return step.apiExpect.values.map((p) => {
    const v = p.split(".").reduce((o, k) => (o == null ? o : o[k]), data);
    return { path: p, value: v, text: typeof v === "number" ? v.toLocaleString("en-GB") : String(v) };
  });
}

// apiPost action: simulate a concurrent user. { "path": ".../{id}/...", "json": {...}, "get": ".../{id}", "from": "a.b", "field": "expected_version" }
// "{id}" is the last segment of the current page URL; when "get" is given, json[field] is read from that response at "from".
async function apiPost(spec, step, page, a) {
  const api = spec.api || "http://127.0.0.1:8000";
  const id = new URL(page.url()).pathname.split("/").pop();
  const login = await fetch(`${api}/api/v1/auth/synthetic-login`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ subject: a.persona || step.persona, org: step.org || "demo" }) }).then((r) => r.json());
  const auth = { Authorization: `Bearer ${login.token}` };
  const json = { ...a.json };
  if (a.get) {
    const cur = await fetch(api + a.get.replace("{id}", id), { headers: auth }).then((r) => r.json());
    json[a.field] = a.from.split(".").reduce((o, k) => o[k], cur);
  }
  const r = await fetch(api + a.path.replace("{id}", id), { method: "POST", headers: { ...auth, "Content-Type": "application/json", "Idempotency-Key": `journey-${Date.now()}` }, body: JSON.stringify(json) });
  if (!r.ok) throw new Error(`apiPost ${a.path} -> ${r.status} ${await r.text()}`);
}

async function main() {
  const [specPath, outDir] = process.argv.slice(2);
  const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH, headless: true });
  const results = [];
  let context = null, current = null;
  for (const step of spec.steps) {
    const key = `${step.persona}|${step.org}`;
    if (key !== current) {
      if (context) await context.close();
      context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      if (step.persona) await signIn(await context.newPage(), spec.base, step.persona, step.org || "demo");
      current = key;
    }
    const page = await context.newPage();
    const r = { name: step.name, persona: step.persona, path: step.path, checks: [], ok: true };
    try {
      const resp = await page.goto(spec.base + step.path, { waitUntil: "networkidle" });
      r.status = resp.status();
      for (const a of step.actions || []) {
        if (a.fill) await page.fill(a.fill, a.value);
        if (a.select) await page.selectOption(a.select, a.value);
        if (a.check) await page.check(a.check);
        if (a.apiPost) await apiPost(spec, step, page, a.apiPost);
        if (a.upload) await page.setInputFiles(a.upload, a.file);
        if (a.click) await Promise.all([page.waitForLoadState("networkidle"), page.click(a.click)]);
        if (a.waitFor) await page.getByText(a.waitFor).first().waitFor({ timeout: 20000 });
        if (a.wait) await page.waitForTimeout(a.wait);
        if (a.focus) await page.focus(a.focus);
        if (a.press) await Promise.all([page.waitForLoadState("networkidle"), page.keyboard.press(a.press)]);
        if (a.goto) await page.goto(spec.base + a.goto, { waitUntil: "networkidle" });
      }
      await page.waitForLoadState("networkidle");
      const body = await page.evaluate(() => document.body.innerText);
      for (const t of step.expect || []) { const ok = body.toLowerCase().includes(t.toLowerCase()); r.checks.push({ expect: t, ok }); if (!ok) r.ok = false; }
      if (step.apiExpect) for (const v of await apiValues(spec, step)) {
        const ok = v.value !== undefined && v.value !== null && body.includes(v.text);
        r.checks.push({ api_value_rendered: `${v.path}=${v.text}`, ok }); if (!ok) r.ok = false;
      }
      for (const t of step.forbid || []) { const ok = !body.toLowerCase().includes(t.toLowerCase()); r.checks.push({ forbid: t, ok }); if (!ok) r.ok = false; }
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
      r.checks.push({ desktop_no_horizontal_overflow: !overflow }); if (overflow) r.ok = false;
      r.url = page.url().replace(spec.base, "");
      await page.screenshot({ path: path.join(outDir, `${step.name}-desktop.png`), fullPage: true });
      if (step.narrow !== false) {
        await page.setViewportSize({ width: 390, height: 844 });
        await page.waitForTimeout(150);
        const narrowOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        r.checks.push({ narrow_no_page_overflow: !narrowOverflow }); if (narrowOverflow) r.ok = false;
        await page.screenshot({ path: path.join(outDir, `${step.name}-narrow.png`), fullPage: true });
      }
    } catch (error) {
      r.ok = false; r.error = String(error).slice(0, 400);
      await page.screenshot({ path: path.join(outDir, `${step.name}-error.png`), fullPage: true }).catch(() => {});
    }
    results.push(r);
    console.log(`${r.ok ? "PASS" : "FAIL"}: ${r.name} (${r.persona || "anonymous"} ${r.path})${r.error ? " " + r.error : ""}${r.checks.filter((c) => !c.ok && Object.values(c).includes(false)).map((c) => " " + JSON.stringify(c)).join("")}`);
    await page.close();
  }
  if (context) await context.close();
  await browser.close();
  fs.writeFileSync(path.join(outDir, "journey-results.json"), JSON.stringify(results, null, 2));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
}

main().catch((e) => { console.error(e); process.exit(2); });
