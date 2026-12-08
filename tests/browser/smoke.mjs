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
  console.log(`${paths > 0 && bars > 0 ? "ok  " : "FAIL"} ${theme.padEnd(5)} charts            overview paths=${paths} compare bars=${bars}`);
  if (!(paths > 0 && bars > 0)) failed++;
  if (errors.length) { failed++; console.log("FAIL console errors:", errors); }
  await browser.close();
}
console.log(failed ? `${failed} check(s) failed` : "all checks passed");
process.exit(failed ? 1 : 0);
