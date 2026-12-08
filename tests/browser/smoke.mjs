// Browser smoke test: every page renders its heading and content with no console errors.
//   node smoke.mjs http://127.0.0.1:8642/
import { open, PAGES } from "./shots.mjs";

const base = process.argv[2] || "http://127.0.0.1:8642/";
let failed = 0;
for (const theme of ["dark", "light"]) {
  const { browser, page, errors } = await open(base, { theme });
  for (const name of PAGES) {
    await page.goto(`${base}#/${name}`);
    await page.waitForTimeout(500);
    const heading = (await page.locator("main h1").textContent()) || "";
    const cards = await page.locator("main .card").count();
    const ok = heading.toLowerCase() === name && cards > 0;
    if (!ok) failed++;
    console.log(`${ok ? "ok  " : "FAIL"} ${theme.padEnd(5)} ${name.padEnd(16)} heading="${heading}" cards=${cards}`);
  }
  // charts: the overview draws a line, compare draws bars
  await page.goto(`${base}#/overview`); await page.waitForTimeout(400);
  const paths = await page.locator("main .chart svg path").count();
  await page.goto(`${base}#/compare`); await page.waitForTimeout(600);
  const bars = await page.locator("main .chart svg path").count();
  // a pass/fail project has no per-case scores, so no bars are expected there
  // and a project with no experiments has nothing to draw at all
  const info = await page.evaluate(() => fetch("api/state").then((r) => r.json()).then((s) => ({ scored: s.objective !== "none", count: s.experiments.length })));
  const chartsOk = info.count === 0 || (paths > 0 && (bars > 0 || !info.scored || info.count < 2));
  console.log(`${chartsOk ? "ok  " : "FAIL"} ${theme.padEnd(5)} charts            overview paths=${paths} compare bars=${bars}`);
  if (!chartsOk) failed++;
  // nothing may spill past the right edge of the window
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (overflow > 1) { failed++; console.log(`FAIL ${theme.padEnd(5)} page overflows horizontally by ${overflow}px`); }
  if (errors.length) { failed++; console.log("FAIL console errors:", errors); }
  await browser.close();
}
// a phone-width window: every page must still fit
{
  const { browser, page, errors } = await open(base, { width: 420, height: 800 });
  for (const name of PAGES) {
    await page.goto(`${base}#/${name}`);
    await page.waitForTimeout(400);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    const ok = overflow <= 1;
    if (!ok) failed++;
    console.log(`${ok ? "ok  " : "FAIL"} narrow ${name.padEnd(16)} horizontal overflow ${overflow}px`);
  }
  if (errors.length) { failed++; console.log("FAIL console errors:", errors); }
  await browser.close();
}
console.log(failed ? `${failed} check(s) failed` : "all checks passed");
process.exit(failed ? 1 : 0);
