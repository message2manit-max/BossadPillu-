// Screenshot every slide of a built Wrapped page at phone size, for checking by eye.
// Usage: node scripts/shoot.js <page.html> <out-dir> [settleSeconds] [WIDTHxHEIGHT]
// Opens the page in capture mode (virtual clock), jumps to each slide, lets its
// entrance animations finish, and reports any text that overflows the frame.
const { chromium } = require("playwright");
const path = require("path");
const fs = require("fs");

(async () => {
  const [page_, outDir, settle = "4", size = "402x874"] = process.argv.slice(2);
  const [W, H] = size.split("x").map(Number);
  if (!page_ || !outDir) { console.error("usage: node shoot.js <page.html> <out-dir> [settleSeconds]"); process.exit(2); }
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error" || m.type() === "warning") errors.push(m.text()); });
  await page.goto("file://" + path.resolve(page_) + "?capture");
  await page.waitForFunction(() => document.documentElement.dataset.ready === "1");
  await page.addStyleTag({ content: "#cursor{display:none!important}" });
  const { n, gl } = await page.evaluate(() => { window.__wrap.hold = true; return window.__wrap.state; });
  console.log(`slides: ${n}, webgl: ${gl}`);
  for (let i = 0; i < n; i++) {
    await page.evaluate(([i, s]) => { window.__wrap.go(i); for (let t = 0; t < s * 30; t++) window.__wrap.step(1000 / 30); }, [i, parseFloat(settle)]);
    const file = path.join(outDir, `slide-${String(i + 1).padStart(2, "0")}.png`);
    await page.screenshot({ path: file });
    const issues = await page.evaluate(i => {
      const frame = document.getElementById("frame").getBoundingClientRect();
      const slide = document.querySelectorAll(".slide")[i];
      const out = [];
      slide.querySelectorAll("*").forEach(el => {
        if (!el.getClientRects().length) return;
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return;
        if (r.left < frame.left - 1 || r.right > frame.right + 1 || r.top < frame.top - 1 || r.bottom > frame.bottom + 1)
          out.push(`${el.tagName.toLowerCase()}.${el.className || ""} outside frame`);
        if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow !== "visible")
          out.push(`${el.tagName.toLowerCase()}.${el.className || ""} clipped`);
      });
      // main content running into the footer
      const main = slide.querySelector(".main"), foot = slide.querySelector(".foot");
      if (main && main.scrollHeight > main.clientHeight + 1) out.push(`.main overflows by ${main.scrollHeight - main.clientHeight}px`);
      if (main && foot) { const kids = [...main.children].map(c => c.getBoundingClientRect().bottom); const fb = foot.getBoundingClientRect().top;
        if (kids.length && Math.max(...kids) > fb + 1) out.push(`.main content overlaps .foot by ${Math.round(Math.max(...kids) - fb)}px`); }
      return out;
    }, i);
    console.log(`${file}${issues.length ? "  ISSUES: " + [...new Set(issues)].join("; ") : "  ok"}`);
  }
  if (errors.length) console.log("console:", [...new Set(errors)].join("\n"));
  await browser.close();
})();
