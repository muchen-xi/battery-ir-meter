// 逐帧渲染 scene.html -> frames/f00000.png ...
// 用法:
//   node render.js [--page scene.html] [--outdir frames] [--fps 30] [--dur 70]
//                  [--start N] [--stills 3,12,28]
// 依赖:
//   npm i playwright && npx playwright install chromium
// 可选环境变量:
//   PLAYWRIGHT_MODULE  playwright 模块路径（例如用 npx 缓存里的那份时指定）
//   CHROME_PATH        chromium / chrome-headless-shell 可执行文件路径
const fs = require("fs");
const path = require("path");

const PW = process.env.PLAYWRIGHT_MODULE || "playwright";
const { chromium } = require(PW);

const HERE = __dirname;
const PAGE_NAME = arg("page", "scene.html");
const PAGE = "file:///" + path.join(HERE, PAGE_NAME).replace(/\\/g, "/");
const FRAMES = path.join(HERE, arg("outdir", "frames"));

function arg(name, def) {
  const i = process.argv.indexOf("--" + name);
  return i >= 0 ? process.argv[i + 1] : def;
}

(async () => {
  const fps = parseInt(arg("fps", "30"), 10);
  const dur = parseFloat(arg("dur", "70"));
  const stillsArg = arg("stills", null);

  const launchOpts = {};
  if (process.env.CHROME_PATH) launchOpts.executablePath = process.env.CHROME_PATH;
  const browser = await chromium.launch(launchOpts);
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  await page.goto(PAGE);
  await page.waitForFunction("window.__ready === true");

  if (stillsArg) {
    const dir = path.join(HERE, arg("stillsdir", "stills"));
    fs.mkdirSync(dir, { recursive: true });
    for (const s of stillsArg.split(",").map(Number)) {
      await page.evaluate(t => window.renderAt(t), s);
      await page.waitForTimeout(80);
      const out = path.join(dir, `t${s.toFixed(1).padStart(5, "0")}.png`);
      await page.screenshot({ path: out });
      console.log("静帧:", out);
    }
    await browser.close();
    return;
  }

  fs.mkdirSync(FRAMES, { recursive: true });
  const total = Math.round(fps * dur);
  const start = parseInt(arg("start", "0"), 10);
  const t0 = Date.now();
  for (let i = start; i < total; i++) {
    if ((i - start) % 150 === 0) {
      const el = ((Date.now() - t0) / 1000).toFixed(0);
      console.log(`frame ${i}/${total}  (${el}s)`);
    }
    await page.evaluate(t => window.renderAt(t), i / fps);
    await page.screenshot({ path: path.join(FRAMES, `f${String(i).padStart(5, "0")}.png`) });
  }
  await browser.close();
  console.log("done", total, "frames");
})().catch(e => { console.error(e); process.exit(1); });
