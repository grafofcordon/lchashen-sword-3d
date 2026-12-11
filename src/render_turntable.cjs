#!/usr/bin/env node
/*
 * Render a seamless 360° turntable video of the sword for Telegram channels.
 *
 * Drives index.html in its UI-free "?turntable" mode with headless Chromium
 * (Playwright), captures each frame and pipes the PNGs straight into ffmpeg:
 * H.264 (libx264, High profile), yuv420p, +faststart, 30 fps.
 *
 * Frame i shows the sword at 2π·i/N, so frame N would equal frame 0 and the
 * clip loops seamlessly (Telegram autoplays and loops channel videos).
 *
 *   node src/render_turntable.cjs                       # 300 frames, 1080x1350, subtype A
 *   node src/render_turntable.cjs --subtype C --width 1080 --height 1920
 *   node src/render_turntable.cjs --offline-modules ./node_modules   # no CDN access
 *   node src/render_turntable.cjs --no-hdri          # procedural softbox studio instead of assets/studio.hdr
 *   node src/render_turntable.cjs --no-plinth        # sword floating, without the slate display base
 *
 * Requires: playwright (npm i playwright && npx playwright install chromium), ffmpeg.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => {
  if (a.startsWith('--')) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith('--') ? all[i + 1] : true]);
  return acc;
}, []));
const opt = {
  subtype: (args.subtype || 'A').toUpperCase(),
  frames: +(args.frames || 300),
  fps: +(args.fps || 30),
  width: +(args.width || 1080),
  height: +(args.height || 1350),
  crf: +(args.crf || 17),
  out: path.resolve(args.out || path.join(ROOT, 'assets', 'turntable_360.mp4')),
  hdri: !args['no-hdri'],                // default: assets/studio.hdr (ships with the page)
  plinth: !args['no-plinth'],            // default: on the slate display base
  gpu: !!args.gpu,                       // default: SwiftShader (works on any server)
  offlineModules: args['offline-modules'] ? path.resolve(args['offline-modules']) : null,
};

const MIME = { '.html': 'text/html', '.js': 'application/javascript', '.json': 'application/json',
  '.glb': 'model/gltf-binary', '.png': 'image/png', '.mp4': 'video/mp4', '.hdr': 'application/octet-stream' };

function serve() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const p = path.join(ROOT, decodeURIComponent(new URL(req.url, 'http://x').pathname));
      if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) {
        res.writeHead(404); return res.end();
      }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' });
      fs.createReadStream(p).pipe(res);
    }).listen(0, '127.0.0.1', () => resolve(srv));
  });
}

(async () => {
  const srv = await serve();
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const browser = await chromium.launch({
    args: opt.gpu ? [] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  const page = await browser.newPage({ viewport: { width: opt.width, height: opt.height }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.error('page error:', e.message));

  await page.route(/telegram\.org/, (r) => r.fulfill({ body: '', contentType: 'application/javascript' }));
  if (opt.offlineModules) {
    await page.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)/, (r) => {
      const rel = r.request().url().replace(/^.*three@[^/]+\//, '');
      r.fulfill({ path: path.join(opt.offlineModules, 'three', rel), contentType: 'application/javascript' });
    });
  }

  const url = `${base}index.html?turntable=1&subtype=${opt.subtype}&w=${opt.width}&h=${opt.height}` + (opt.hdri ? '' : '&hdri=0') + (opt.plinth ? '' : '&plinth=0');
  await page.goto(url);
  await page.waitForFunction(() => window.__ready !== undefined, null, { timeout: 60000 });
  await page.evaluate(() => window.__ready);
  await page.waitForTimeout(500);

  fs.mkdirSync(path.dirname(opt.out), { recursive: true });
  const ff = spawn('ffmpeg', [
    '-y', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(opt.fps), '-c:v', 'png', '-i', '-',
    // keyframe every second: the loop point (frame N-1 -> 0) is then an
    // ordinary GOP boundary, so quality does not "pop" when the clip loops
    '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', String(opt.crf),
    '-g', String(opt.fps), '-keyint_min', String(opt.fps), '-sc_threshold', '0',
    '-pix_fmt', 'yuv420p', '-r', String(opt.fps), '-movflags', '+faststart',
    '-metadata', 'title=Lchashen-type sword (Late Bronze Age) — 360° turntable',
    '-metadata', 'comment=3D reconstruction after Semyan et al. 2026, Open Archaeology 12(1): 20250093, CC BY 4.0',
    opt.out,
  ], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', (c) => (c === 0 ? res() : rej(new Error('ffmpeg exit ' + c)))));

  const t0 = Date.now();
  for (let i = 0; i < opt.frames; i++) {
    await page.evaluate(([k, n]) => window.__frame(k, n), [i, opt.frames]);
    const png = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(png)) await new Promise((r) => ff.stdin.once('drain', r));
    if (i % 30 === 0 || i === opt.frames - 1) {
      const s = (Date.now() - t0) / 1000;
      console.log(`frame ${i + 1}/${opt.frames}  ${s.toFixed(0)} s elapsed, ~${((s / (i + 1)) * (opt.frames - i - 1)).toFixed(0)} s left`);
    }
  }
  ff.stdin.end();
  await done;
  await browser.close();
  srv.close();
  console.log(`wrote ${opt.out}`);
})().catch((e) => { console.error(e); process.exit(1); });
