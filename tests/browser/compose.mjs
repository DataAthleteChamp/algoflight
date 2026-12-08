// Build the README images from real dashboard captures: nothing is drawn by hand.
// The dashboards must be running (see docs/development.md):
//   node compose.mjs <scored-project-url> <counterexample-project-url> <out-dir>
// It captures 16:9 views and sets them in a plain window frame on a dark page.
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const main = process.argv[2] || "http://127.0.0.1:8642/";
const vault = process.argv[3] || "http://127.0.0.1:8662/";
const out = process.argv[4] || "../../assets";
const work = mkdtempSync(join(tmpdir(), "algoflight-shots-"));
const browser = await chromium.launch({ channel: "chrome", headless: true });

async function capture(url, file, width = 1440, height = 810) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, colorScheme: "dark" });
  const page = await context.newPage();
  await page.goto(url, { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  await page.screenshot({ path: join(work, file) });
  await context.close();
}
await capture(`${main}#/overview`, "overview.png");
await capture(`${main}#/experiments`, "experiments.png", 1200, 760);
await capture(`${main}#/compare`, "compare.png", 1200, 760);
await capture(`${vault}#/counterexamples`, "counterexamples.png", 1200, 760);

const data = (file) => "data:image/png;base64," + readFileSync(join(work, file)).toString("base64");
const frame = (file, label) => `
  <figure>
    <div class="win"><div class="bar"><i></i><i></i><i></i><span>${label}</span></div><img src="${data(file)}"></div>
  </figure>`;
const css = `
  * { box-sizing: border-box; margin: 0; }
  body { background: #08090a; font: 13px ui-monospace, "SF Mono", Menlo, monospace; color: #7d848c; }
  .stage { padding: 56px 64px; background: radial-gradient(120% 90% at 50% 0%, #15181b 0%, #08090a 62%); }
  .win { border: 1px solid rgba(255,255,255,.10); border-radius: 12px; overflow: hidden; background: #0d0e10;
         box-shadow: 0 30px 80px rgba(0,0,0,.55), 0 2px 0 rgba(255,255,255,.03) inset; }
  .bar { height: 34px; display: flex; align-items: center; gap: 7px; padding: 0 14px; border-bottom: 1px solid rgba(255,255,255,.07); background: #111315; }
  .bar i { width: 10px; height: 10px; border-radius: 50%; background: #2a2e33; }
  .bar span { margin-left: 10px; font-size: 12px; color: #6a7078; }
  img { display: block; width: 100%; }
  .row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px; }
`;
async function render(html, file, width) {
  const context = await browser.newContext({ viewport: { width, height: 400 }, deviceScaleFactor: 2 });
  const page = await context.newPage();
  await page.setContent(`<style>${css}</style><div class="stage" id="s">${html}</div>`);
  await page.waitForTimeout(300);
  await page.locator("#s").screenshot({ path: join(out, file) });
  await context.close();
  console.log("wrote", join(out, file));
}
await render(frame("overview.png", "algoflight dashboard · 127.0.0.1"), "hero.png", 1280);
await render(`<div class="row">${frame("experiments.png", "experiments")}${frame("compare.png", "compare")}${frame("counterexamples.png", "counterexamples")}</div>`, "strip.png", 1600);
await browser.close();
