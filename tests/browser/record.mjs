// Record a short real walkthrough of a running dashboard as a video.
//   node record.mjs http://127.0.0.1:8642/ out-dir
// Convert to a GIF with ffmpeg afterwards (see docs/development.md).
import { chromium } from "playwright-core";

const base = process.argv[2] || "http://127.0.0.1:8642/";
const dir = process.argv[3] || "video";
const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({
  viewport: { width: 1280, height: 800 }, colorScheme: "dark",
  recordVideo: { dir, size: { width: 1280, height: 800 } },
});
const page = await context.newPage();
await page.goto(base, { waitUntil: "networkidle" });
await page.waitForTimeout(1800);
await page.mouse.move(520, 330); await page.waitForTimeout(500);
await page.mouse.move(760, 330, { steps: 12 }); await page.waitForTimeout(900);
for (const name of ["experiments", "compare", "performance"]) {
  await page.goto(`${base}#/${name}`);
  await page.waitForTimeout(1900);
  if (name === "experiments") { await page.locator("tbody tr").first().click(); await page.waitForTimeout(1500); }
  if (name === "compare") { await page.mouse.move(500, 300); await page.mouse.move(900, 300, { steps: 16 }); await page.waitForTimeout(700); }
}
await page.goto(`${base}#/overview`); await page.waitForTimeout(1200);
await context.close();
await browser.close();
console.log("video written to", dir);
