// Render a single self-contained page (for example the share card) to a PNG.
// Usage: node scripts/snap.js <page.html> <out.png> [WIDTHxHEIGHT] [scale]
// Waits until the page sets data-ready on <html> (fonts loaded), then screenshots the viewport.
const { chromium } = require("playwright");
const path = require("path");

(async () => {
  const [src, out, size = "540x960", scale = "2"] = process.argv.slice(2);
  if (!src || !out) { console.error("usage: node snap.js <page.html> <out.png> [WIDTHxHEIGHT] [scale]"); process.exit(2); }
  const [width, height] = size.split("x").map(Number);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: parseFloat(scale) });
  page.on("pageerror", e => console.error("page error:", String(e)));
  await page.goto("file://" + path.resolve(src));
  await page.waitForFunction(() => document.documentElement.dataset.ready === "1", null, { timeout: 15000 });
  const clipped = await page.evaluate(() => [...document.querySelectorAll("body *")].filter(el => {
    const r = el.getBoundingClientRect(); return el.scrollHeight > el.clientHeight + 1 && getComputedStyle(el).overflow === "hidden" && r.height > 0;
  }).map(el => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + (el.className && typeof el.className === "string" ? "." + el.className : "")));
  if (clipped.length) console.log("clipped:", clipped.join(", "));
  await page.screenshot({ path: out });
  await browser.close();
  console.log(`wrote ${out} (${width * scale}x${height * scale})`);
})();
