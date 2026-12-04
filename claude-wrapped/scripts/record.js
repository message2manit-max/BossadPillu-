// Record a walkthrough video of a built Wrapped page: phone frame centred on a light grey page,
// a visible cursor that stirs the background and taps through every slide.
// Frames are rendered on a virtual clock (so nothing stutters) and encoded as H.264.
// The cursor path is deterministic, so the timeline can be split across several browsers that
// each render one stretch of it; the pieces are then joined without re-encoding.
//
// Usage: node scripts/record.js <page.html> <out.mp4> [fps] [--workers N] [--frames N]
//   --workers  parallel browsers (default: cores - 1, at most 3)   --frames  stop after N frames (quick test)
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const { once } = require("events");
const fs = require("fs");
const os = require("os");
const path = require("path");

const argv = process.argv.slice(2);
const flag = k => { const i = argv.indexOf(k); return i < 0 ? null : argv.splice(i, 2)[1]; };
const LIMIT = parseInt(flag("--frames") || "0", 10);
const WORKERS = Math.max(1, parseInt(flag("--workers") || String(Math.max(1, Math.min(3, os.cpus().length - 1))), 10));
const RANGE = flag("--range");                       // internal: "a:b" frames this process encodes
const COUNT_ONLY = argv.includes("--count") && argv.splice(argv.indexOf("--count"), 1);
const [SRC, OUT, fpsArg = "30"] = argv;
if (!SRC || (!OUT && !COUNT_ONLY)) { console.error("usage: node record.js <page.html> <out.mp4> [fps] [--workers N] [--frames N]"); process.exit(2); }
const FPS = parseInt(fpsArg, 10), DT = 1000 / FPS;
const easeInOut = x => x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
const BROWSER_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"];

// Play the whole story. Every frame is stepped; only frames inside [from, to) are captured.
async function play({ from = 0, to = Infinity, out = null, log = false }) {
  let seed = 20261204;
  const rand = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const browser = await chromium.launch({ args: BROWSER_ARGS });
  const page = await browser.newPage({ viewport: { width: 540, height: 960 }, deviceScaleFactor: 2 });
  page.on("pageerror", e => console.error("page error:", String(e)));
  await page.goto("file://" + path.resolve(SRC) + "?capture&bg=f2f2f1");
  await page.waitForFunction(() => document.documentElement.dataset.ready === "1");
  const info = await page.evaluate(() => {
    window.__wrap.hold = true;                                  // the cursor drives every slide change
    const r = document.getElementById("frame").getBoundingClientRect();
    return { durs: window.__wrap.durations, r: { x: r.left, y: r.top, w: r.width, h: r.height }, gl: window.__wrap.state.gl };
  });
  const R = info.r;
  if (log) console.log(`frame ${R.w}x${R.h} at ${R.x},${R.y}; webgl ${info.gl}; ${info.durs.length} slides`);
  const fx = u => R.x + u * R.w, fy = v => R.y + v * R.h;
  const cdp = await page.context().newCDPSession(page);   // direct screenshots, about twice as fast as page.screenshot

  let ff = null, ffDone = null;
  if (out) {
    ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
      "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", String(FPS), out],
      { stdio: ["pipe", "inherit", "inherit"] });
    ffDone = once(ff, "close");
  }
  let frames = 0, stop = false;
  const t0 = Date.now();
  async function frame() {
    if (stop) return;
    await page.evaluate(dt => window.__wrap.step(dt), DT);
    if (out && frames >= from) {
      const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 92 });
      const buf = Buffer.from(data, "base64");
      if (!ff.stdin.write(buf)) await once(ff.stdin, "drain");
    }
    frames++;
    if (log && frames % (FPS * 10) === 0) console.log(`${(frames / FPS).toFixed(0)} s of video, ${((Date.now() - t0) / 1000).toFixed(0)} s elapsed`);
    if (frames >= to || (LIMIT && frames >= LIMIT)) stop = true;
  }

  // cursor motion: curved, eased paths with a slight hand wobble
  let pos = { x: fx(1.12), y: fy(.92) };
  async function moveTo(x, y, secs, bend = .18) {
    const n = Math.max(1, Math.round(secs * FPS)), sx = pos.x, sy = pos.y;
    const dx = x - sx, dy = y - sy, cx = sx + dx / 2 - dy * bend, cy = sy + dy / 2 + dx * bend;
    const ph = rand() * 6.28;
    for (let k = 1; k <= n && !stop; k++) {
      const e = easeInOut(k / n), a = 1 - e;
      const wob = Math.sin(k / n * Math.PI) * 1.6;
      pos = { x: a * a * sx + 2 * a * e * cx + e * e * x + Math.sin(ph + k * .21) * wob, y: a * a * sy + 2 * a * e * cy + e * e * y + Math.cos(ph + k * .17) * wob };
      await page.mouse.move(pos.x, pos.y);
      await frame();
    }
  }
  async function idle(secs) { for (let k = Math.round(secs * FPS); k > 0 && !stop; k--) await frame(); }
  async function press(secs) { await page.mouse.down(); await idle(secs); await page.mouse.up(); }
  const pick = (lo, hi) => lo + rand() * (hi - lo);

  // story
  await idle(.5);
  const durs = info.durs, last = durs.length - 1;
  for (let i = 0; i < last && !stop; i++) {
    const d = durs[i];
    const wander = Math.max(.6, d - 1.15);
    if (i === 0) { await moveTo(fx(.66), fy(.62), 1.0, .1); }
    // drift through a few points so the background bends and glows, resting between moves so the slide can be read
    const legs = Math.max(2, Math.round(wander / 3.4));
    for (let j = 0; j < legs && !stop; j++) {
      const seg = wander / legs - (i === 0 && j === 0 ? 1.0 : 0);
      if (i === 8 && j === Math.floor(legs / 2)) {            // show hold to pause once
        await moveTo(fx(.55), fy(.5), .35);
        await press(1.5);
      }
      await moveTo(fx(pick(.25, .8)), fy(pick(.25, .78)), Math.max(.4, seg * .62));
      await idle(seg * .38);
    }
    await moveTo(fx(pick(.76, .86)), fy(pick(.42, .66)), .75, .12);   // tap the right side to go on
    await press(.13);
  }
  // summary: look around, then press Replay so the video loops back to the start
  await moveTo(fx(.5), fy(.42), 1.4);
  await moveTo(fx(.7), fy(.6), 1.0);
  const btn = await page.evaluate(() => { const b = document.getElementById("replay").getBoundingClientRect(); return { x: b.left + b.width * .55, y: b.top + b.height * .55 }; });
  await moveTo(btn.x, btn.y, .8, .1);
  await idle(.5);
  await press(.13);
  await moveTo(fx(.62), fy(.55), 1.0);
  await idle(.7);

  if (ff) { ff.stdin.end(); await ffDone; }
  await browser.close();
  return frames;
}

(async () => {
  if (COUNT_ONLY) { console.log(await play({})); return; }
  if (RANGE) { const [a, b] = RANGE.split(":").map(Number); await play({ from: a, to: b, out: OUT }); return; }
  const t0 = Date.now();
  if (WORKERS === 1 || LIMIT) {
    const n = await play({ out: OUT, log: true });
    console.log(`wrote ${OUT}: ${n} frames, ${(n / FPS).toFixed(1)} s, rendered in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    return;
  }
  // 1. a quick pass without screenshots to learn how many frames the story has
  const total = await play({});
  console.log(`${total} frames (${(total / FPS).toFixed(1)} s); rendering in ${WORKERS} parts`);
  // 2. render the parts side by side
  const chunk = Math.ceil(total / WORKERS), parts = [];
  const procs = [];
  for (let k = 0; k < WORKERS; k++) {
    const a = k * chunk, b = Math.min(total, a + chunk);
    if (a >= b) break;
    const part = `${OUT}.part${k}.mp4`; parts.push(part);
    const p = spawn(process.execPath, [__filename, SRC, part, String(FPS), "--range", `${a}:${b}`], { stdio: ["ignore", "inherit", "inherit"] });
    procs.push(once(p, "close").then(([code]) => { if (code) throw new Error(`part ${k} failed (${code})`); console.log(`part ${k + 1}/${WORKERS} done after ${((Date.now() - t0) / 1000).toFixed(0)} s`); }));
  }
  await Promise.all(procs);
  // 3. join without re-encoding
  const list = `${OUT}.parts.txt`;
  fs.writeFileSync(list, parts.map(p => `file '${path.resolve(p).replace(/'/g, "'\\''")}'`).join("\n") + "\n");
  const cat = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", list, "-c", "copy", "-movflags", "+faststart", OUT], { stdio: "inherit" });
  const [code] = await once(cat, "close");
  if (code) throw new Error("joining the parts failed");
  for (const p of [...parts, list]) fs.unlinkSync(p);
  console.log(`wrote ${OUT}: ${total} frames, ${(total / FPS).toFixed(1)} s, rendered in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
})().catch(e => { console.error(e); process.exit(1); });
