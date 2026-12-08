// Capture real screenshots of a running dashboard.
//   node screenshots.mjs http://127.0.0.1:8642/ ../../assets/screenshots [prefix]
import { mkdirSync } from "node:fs";
import { open, PAGES } from "./shots.mjs";

const base = process.argv[2] || "http://127.0.0.1:8642/";
const out = process.argv[3] || "../../assets/screenshots";
const prefix = process.argv[4] || "";
const only = process.argv[5] ? process.argv[5].split(",") : PAGES;
mkdirSync(out, { recursive: true });

for (const theme of ["dark", "light"]) {
  const { browser, page, errors } = await open(base, { theme });
  for (const name of only) {
    await page.goto(`${base}#/${name}`);
    await page.waitForTimeout(700);
    const file = `${out}/${prefix}${name}${theme === "light" ? "-light" : ""}.png`;
    await page.screenshot({ path: file, fullPage: true });
    console.log("wrote", file);
  }
  if (errors.length) console.log("console errors:", errors);
  await browser.close();
}
