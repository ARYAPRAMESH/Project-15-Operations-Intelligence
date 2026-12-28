// Consolidated product walkthrough (assessment evidence only; synthetic local runtime; no source change).
// Usage: node walkthrough.cjs <outDir>   env: PLAYWRIGHT_CORE, BROWSER_PATH, BASE (default http://127.0.0.1:3000)
// 1. Role views: each approved demo persona signs in; the landing page and navigation are captured and measured.
// 2. Functional areas: representative list, detail, configuration and action screens per delivered capability.
// 3. States: restricted, empty, stale and failed.
// 4. Business journey: recorded browser sessions (JPEG frames at 2 per second, piped to ffmpeg and encoded to WebM afterwards).
const fs = require("fs");
const path = require("path");
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const BASE = process.env.BASE || "http://127.0.0.1:3000";
const OUT = process.argv[2];

const ROLES = [
  ["customer-administrator", "admin@demo", "Customer Administrator (org_admin)"],
  ["data-steward", "steward@demo", "Data Steward"],
  ["operations-manager", "manager@demo", "Operations Manager"],
  ["technical-lead", "lead.identity@demo", "Technical Lead (offering_lead, Identity)"],
  ["senior-leadership", "leader@demo", "Senior Leadership"],
  ["auditor", "auditor@demo", "Auditor"],
];

// [area, file, persona, path, detail-link pattern (optional: open the first matching link)]
const SCREENS = [
  ["P01", "p01-service-portfolio", "admin@demo", "/services"],
  ["P01", "p01-service-detail", "admin@demo", "/services", /^\/services\/[^/]+$/],
  ["P01", "p01-administration", "admin@demo", "/admin"],
  ["P02", "p02-data-intake", "steward@demo", "/intake"],
  ["P02", "p02-intake-batch-detail", "steward@demo", "/intake", /^\/intake\/[^/]+$/],
  ["P02", "p02-incidents", "manager@demo", "/incidents"],
  ["P02", "p02-work-item-detail", "manager@demo", "/incidents", /^\/work-items\/[^/]+$/],
  ["P02", "p02-data-quality", "steward@demo", "/quality"],
  ["P03", "p03-executive-dashboard", "manager@demo", "/portfolio"],
  ["P03", "p03-offering-drilldown", "manager@demo", "/portfolio", /^\/portfolio\/(?!signals|policy|evidence)[^/]+$/],
  ["P03", "p03-signals", "manager@demo", "/portfolio/signals"],
  ["P03", "p03-review-briefs", "manager@demo", "/briefs"],
  ["P03", "p03-measurement-policy", "manager@demo", "/portfolio/policy"],
  ["P04", "p04-investigations", "manager@demo", "/investigations"],
  ["P04", "p04-investigation-detail", "manager@demo", "/investigations", /^\/investigations\/[^/]+$/],
  ["P04", "p04-findings", "manager@demo", "/findings"],
  ["P04", "p04-finding-detail", "manager@demo", "/findings", /^\/findings\/[^/]+$/],
  ["P05", "p05-decision-inbox", "manager@demo", "/decisions"],
  ["P05", "p05-decision-detail", "manager@demo", "/decisions", /^\/decisions\/[^/]+$/],
  ["P05", "p05-interventions", "manager@demo", "/interventions"],
  ["P05", "p05-intervention-detail", "manager@demo", "/interventions", /^\/interventions\/(?!escalations)[^/]+$/],
  ["P06", "p06-recurring-issues", "manager@demo", "/improvement"],
  ["P06", "p06-improvement-register", "manager@demo", "/improvements"],
  ["P06", "p06-improvement-detail", "manager@demo", "/improvements", /^\/improvements\/[^/]+$/],
  ["P07", "p07-coverage", "manager@demo", "/workforce"],
  ["P07", "p07-skills-dependencies", "manager@demo", "/workforce/skills"],
  ["P07", "p07-team-workload", "manager@demo", "/workforce/workload"],
  ["P07", "p07-support-requests", "lead.developer@demo", "/workforce/requests"],
  ["P08", "p08-leadership-centre", "leader@demo", "/leadership"],
  ["P08", "p08-operating-reviews", "leader@demo", "/leadership/reviews"],
  ["P08", "p08-review-detail", "leader@demo", "/leadership/reviews", /^\/leadership\/reviews\/[^/]+$/],
  ["P08", "p08-staffing-scenarios", "manager@demo", "/leadership/scenarios"],
  ["P08", "p08-scenario-detail", "manager@demo", "/leadership/scenarios", /^\/leadership\/scenarios\/[^/]+$/],
  ["P09", "p09-integration-centre", "steward@demo", "/integrations"],
  ["P09", "p09-connection-detail", "steward@demo", "/integrations", /^\/integrations\/(?!jobs)[^/]+$/],
  ["P09", "p09-sync-job-detail", "steward@demo", "/integrations", /^\/integrations\/(?!jobs)[^/]+$/, /^\/integrations\/jobs\/[^/]+$/],
  ["GOV", "gov-audit-trail", "auditor@demo", "/audit"],
  ["GOV", "gov-system-status", "admin@demo", "/system"],
  ["STATE", "state-restricted-integrations-lead", "lead.identity@demo", "/integrations"],
  ["STATE", "state-restricted-admin-manager", "manager@demo", "/admin"],
  ["STATE", "state-empty-other-org-portfolio", "manager@other", "/portfolio"],
];

async function signIn(context, persona) {
  const [subject, org] = persona.split("@");
  const page = await context.newPage();
  await page.goto(`${BASE}/login`, { waitUntil: "networkidle" });
  const form = page.locator(`form:has(input[name="subject"][value="${persona}"]):has(input[name="org"][value="${org}"])`);
  await Promise.all([page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20000 }), form.locator("button").click()]);
  return page;
}

async function measure(page) {
  return page.evaluate(() => {
    const nav = [...document.querySelectorAll("nav a")].map((a) => a.textContent.trim()).filter(Boolean);
    const groups = [...document.querySelectorAll("nav")].flatMap((n) => [...n.querySelectorAll("h2,h3,h4,.group,[data-group],p,span")]
      .filter((e) => e.children.length === 0 && e.closest("a") === null).map((e) => e.textContent.trim())).filter((t) => t && t.length < 40);
    const main = document.querySelector("main") || document.body;
    return {
      title: (main.querySelector("h1") || {}).textContent || "",
      nav_items: nav.length, nav, nav_groups: [...new Set(groups)],
      headings: main.querySelectorAll("h1,h2,h3").length, buttons: main.querySelectorAll("button").length,
      links_in_main: main.querySelectorAll("a").length, tables: main.querySelectorAll("table").length,
      words_in_main: main.innerText.split(/\s+/).filter(Boolean).length,
      page_height_px: document.documentElement.scrollHeight,
    };
  });
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(OUT, "screens", `${name}.png`), fullPage: false });
}

async function firstLink(page, rx) {
  const hrefs = await page.evaluate(() => [...document.querySelectorAll("main a[href]")].map((a) => a.getAttribute("href")));
  return hrefs.find((h) => rx.test(h.split("?")[0]));
}

async function main() {
  fs.mkdirSync(path.join(OUT, "screens"), { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.BROWSER_PATH, headless: true });
  const log = { base: BASE, roles: [], screens: [], journey: null };
  const vp = { width: 1440, height: 900 };

  // Entry
  { const ctx = await browser.newContext({ viewport: vp }); const p = await ctx.newPage();
    await p.goto(`${BASE}/login`, { waitUntil: "networkidle" }); await shot(p, "entry-login");
    log.screens.push({ area: "ENTRY", name: "entry-login", path: "/login" }); await ctx.close(); }

  // 1. Role views
  for (const [key, persona, label] of ROLES) {
    const ctx = await browser.newContext({ viewport: vp });
    const p = await signIn(ctx, persona);
    await p.waitForLoadState("networkidle");
    await shot(p, `role-${key}-landing`);
    await p.screenshot({ path: path.join(OUT, "screens", `role-${key}-landing-full.png`), fullPage: true });
    log.roles.push({ role: label, persona, landing: p.url().replace(BASE, ""), ...(await measure(p)) });
    await ctx.close();
  }

  // 2 and 3. Functional areas and states
  const contexts = {};
  for (const [area, name, persona, route, rx, rx2] of SCREENS) {
    if (!contexts[persona]) { contexts[persona] = await browser.newContext({ viewport: vp }); await signIn(contexts[persona], persona); }
    const p = await contexts[persona].newPage();
    const r = { area, name, persona };
    try {
      const resp = await p.goto(BASE + route, { waitUntil: "networkidle" });
      r.status = resp.status();
      for (const x of [rx, rx2].filter(Boolean)) {
        const href = await firstLink(p, x);
        if (!href) { r.note = `no link matching ${x}`; break; }
        await p.goto(BASE + href, { waitUntil: "networkidle" });
      }
      r.path = p.url().replace(BASE, "").replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g, "<id>");
      Object.assign(r, await measure(p));
      delete r.nav; delete r.nav_groups;
      await shot(p, name);
    } catch (e) { r.error = String(e).slice(0, 200); }
    log.screens.push(r);
    await p.close();
  }
  for (const c of Object.values(contexts)) await c.close();

  // 4. Business journey (video): intake -> portfolio -> investigation -> decision -> intervention -> outcome -> leadership
  const steps = [];
  let clip = 0;
  const rec = async (persona, plan) => {
    clip += 1;
    const dir = path.join(OUT, "video", `frames-${clip}`); fs.mkdirSync(dir, { recursive: true });
    let n = 0;
    const frame = async (p, count) => { for (let i = 0; i < count; i++) await p.screenshot({ path: path.join(dir, `f${String(n++).padStart(4, "0")}.jpg`), type: "jpeg", quality: 85 }); };
    const ctx = await browser.newContext({ viewport: vp });
    const p = await signIn(ctx, persona);
    for (const [label, route, rx] of plan) {
      await p.goto(BASE + route, { waitUntil: "networkidle" });
      await p.evaluate((t) => { const d = document.createElement("div"); d.id = "wt-caption"; d.textContent = t;
        d.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;background:#14263a;color:#fff;padding:8px 14px;border-radius:6px;font:600 14px system-ui;opacity:.92";
        document.body.appendChild(d); }, `${persona.split("@")[0]} · ${label}`);
      await frame(p, 4);
      if (rx) {
        const h = await firstLink(p, rx);
        if (h) { await p.goto(BASE + h, { waitUntil: "networkidle" });
          await p.evaluate((t) => { const d = document.createElement("div"); d.textContent = t;
            d.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;background:#14263a;color:#fff;padding:8px 14px;border-radius:6px;font:600 14px system-ui;opacity:.92";
            document.body.appendChild(d); }, `${persona.split("@")[0]} · ${label} (detail)`); }
      }
      await frame(p, 4); await p.mouse.wheel(0, 600); await p.waitForTimeout(300); await frame(p, 4); await p.mouse.wheel(0, -600);
      steps.push({ persona, step: label, path: p.url().replace(BASE, "").replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g, "<id>"), clicks_from_nav: rx ? 2 : 1 });
    }
    await ctx.close(); return dir;
  };
  const v1 = await rec("steward@demo", [["Data intake: batches and reconciliation", "/intake"], ["Intake batch detail", "/intake", /^\/intake\/[^/]+$/],
    ["Integration health", "/integrations"]]);
  const v2 = await rec("manager@demo", [["Portfolio review", "/portfolio"], ["Offering drill-down", "/portfolio", /^\/portfolio\/(?!signals|policy|evidence)[^/]+$/],
    ["Investigation", "/investigations", /^\/investigations\/[^/]+$/], ["Decision", "/decisions", /^\/decisions\/[^/]+$/],
    ["Intervention", "/interventions", /^\/interventions\/(?!escalations)[^/]+$/], ["Outcome measurement", "/improvements", /^\/improvements\/[^/]+$/]]);
  const v3 = await rec("leader@demo", [["Leadership review", "/leadership"], ["Operating review", "/leadership/reviews", /^\/leadership\/reviews\/[^/]+$/]]);
  const names = ["1-steward-data-intake.webm", "2-manager-portfolio-to-outcome.webm", "3-leadership-review.webm"];
  log.journey = { steps, videos: names, frames: [v1, v2, v3].map((d) => path.basename(d)) };

  fs.writeFileSync(path.join(OUT, "walkthrough.json"), JSON.stringify(log, null, 2));
  await browser.close();
  const bad = log.screens.filter((s) => s.error || s.note);
  console.log(`roles=${log.roles.length} screens=${log.screens.length} journey_steps=${steps.length} issues=${bad.length}`);
  for (const b of bad) console.log("  ", b.name, b.error || b.note);
}

main().catch((e) => { console.error(e); process.exit(1); });
