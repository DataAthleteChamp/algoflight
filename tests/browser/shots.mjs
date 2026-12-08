// Shared helpers: open the dashboard in the system Chrome and collect console errors.
import { chromium } from "playwright-core";

export async function open(url, { theme = "dark", width = 1360, height = 860 } = {}) {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({
    viewport: { width, height },
    deviceScaleFactor: 2,
    colorScheme: theme,
  });
  const page = await context.newPage();
  const errors = [];
  page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
  page.on("pageerror", (error) => errors.push(String(error)));
  await page.goto(url, { waitUntil: "networkidle" });
  return { browser, page, errors };
}

export const PAGES = ["overview", "experiments", "compare", "counterexamples", "performance"];
