#!/usr/bin/env node
/*
 * UI-free 3D camera clips for the editorial video pack.
 *
 * Drives index.html (?turntable&plinth=0: floating sword, no HUD) in headless
 * Chromium, moves the camera with *linear* interpolation (steady dolly/pan/
 * orbit speeds, no ease-in/out ramps), captures every frame and encodes with
 * ffmpeg: 1920x1080, 30 fps, H.264 High, yuv420p, 1 s GOP, +faststart.
 * Cross-fades (casting stages, subtypes) are rendered as overlapping segments
 * on one continuous camera path and blended with ffmpeg's xfade, so the
 * camera never stutters across a transition.
 *
 *   node video_assets/src/render_clips.cjs                       # all four clips
 *   node video_assets/src/render_clips.cjs --only clip2 --stills /tmp/stills  # a few PNG stills, no video
 *   node video_assets/src/render_clips.cjs --offline-modules ./node_modules  # three.js without CDN
 *
 * Requires playwright (Chromium) and ffmpeg.
 */
const http = require('http');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..', '..');
const OUT = path.resolve(__dirname, '..', '3d_clips');
const args = Object.fromEntries(process.argv.slice(2).reduce((acc, a, i, all) => {
  if (a.startsWith('--')) acc.push([a.slice(2), all[i + 1] && !all[i + 1].startsWith('--') ? all[i + 1] : true]);
  return acc;
}, []));
const W = 1920, H = 1080, FPS = 30;
const STILLS = args.stills ? path.resolve(args.stills) : null;   // review mode: 5 stills per segment
const offline = args['offline-modules'] ? path.resolve(args['offline-modules']) : null;
const FADE = 0.8;                                  // cross-fade length, s

// Each clip: duration and the segments it is built from.  A segment covers
// [t0, t1) of the clip's single continuous camera path; consecutive segments
// overlap by FADE seconds and are blended there.
const seg = (n, dur) => {                          // n equal segments with FADE overlaps
  const d = (dur + (n - 1) * FADE) / n;
  return [...Array(n)].map((_, k) => ({ t0: k * (d - FADE), t1: k * (d - FADE) + d }));
};
const CLIPS = {
  clip1_excavated_reveal: { dur: 10, segments: [{ t0: 0, t1: 10, setup: { subtype: 'A', excavated: true, stage: 'finished' } }],
    title: 'Excavated artifact (Burial I): slow reveal' },
  clip2_guard_macro: { dur: 12, segments: [{ t0: 0, t1: 12, setup: { subtype: 'A', excavated: false, stage: 'finished' } }],
    title: 'Newly finished: guard recess, herringbone fullers and oak inlays' },
  clip3_casting_sequence: { dur: 10, segments: seg(4, 10).map((s, k) => ({ ...s,
    setup: { subtype: 'A', excavated: false, stage: ['wax', 'mould', 'rough', 'finished'][k], holdLift: true } })),
    title: 'Lost-wax casting: wax, mould, raw cast, finished' },
  clip4_subtypes_orbit: { dur: 10, segments: seg(3, 10).map((s, k) => ({ ...s,
    setup: { subtype: 'ABC'[k], excavated: false, stage: 'finished' } })),
    title: 'Subtypes A, B and C: 360° orbit' },
};

// Camera paths, evaluated in the page.  t = seconds into the clip.  All
// motion is linear in t.  The sword lies along world X (pommel left), blade
// face up; local(x, y, z) maps sword coordinates (m, y along the blade,
// origin at the guard crown) to world space.
const PAGE_SETUP = `
window.__clip = (() => {
  const C = window.__cine, T = C.THREE;
  const lerp = (a, b, u) => a + (b - a) * u;
  const orbit = (tgt, d, el, az) => {
    el = T.MathUtils.degToRad(el); az = T.MathUtils.degToRad(az);
    return tgt.clone().add(new T.Vector3(Math.cos(el) * Math.sin(az), Math.sin(el), Math.cos(el) * Math.cos(az)).multiplyScalar(d));
  };
  // editorial backdrop: matte warm charcoal, a soft pool of light behind the object
  const c = document.createElement('canvas'); c.width = 1024; c.height = 576;
  const g = c.getContext('2d');
  const r = g.createRadialGradient(512, 300, 40, 512, 300, 640);
  r.addColorStop(0, '#26272a'); r.addColorStop(0.55, '#17181a'); r.addColorStop(1, '#0d0e0f');
  g.fillStyle = r; g.fillRect(0, 0, 1024, 576);
  const img = g.getImageData(0, 0, 1024, 576);              // fine grain against banding
  for (let i = 0; i < img.data.length; i += 4) { const n = (Math.random() - 0.5) * 3; img.data[i] += n; img.data[i + 1] += n; img.data[i + 2] += n; }
  g.putImageData(img, 0, 0);
  const bg = new T.CanvasTexture(c); bg.colorSpace = T.SRGBColorSpace; C.scene.background = bg;

  // documentary palette for the casting stages: the viewer's teal wax and pink
  // sprues follow the experimental wax of Fig. 7; here they are muted
  C.MAT.wax.color.set(0x2f4d52); C.MAT.wax.sheenColor.set(0x5b7f84); C.MAT.wax.clearcoat = 0.25; C.MAT.wax.roughness = 0.55;
  C.MAT.waxSprue.color.set(0x6e4d58); C.MAT.waxSprue.clearcoat = 0.2;
  C.MAT.clay.color.set(0x7f6450); C.MAT.clay.opacity = 0.45;
  C.MAT.rough.color.set(0x5a4430);

  let liftFinished = null;
  const look = (pos, tgt, fov) => {
    C.camera.fov = fov; C.camera.updateProjectionMatrix();
    C.camera.position.copy(pos); C.camera.lookAt(tgt);
  };
  const paths = {
    // slow rise from a low raking angle, dolly in, the object emerging from darkness
    // a three-quarter view from the hilt end: pommel and guard in the foreground,
    // the blade receding; the light comes up over the first 3.5 s
    clip1_excavated_reveal(t) {
      const u = t / 10;
      const tgt = C.exhibitCenter.clone().lerp(C.local(0, -0.02, 0), 0.6);
      C.renderer.toneMappingExposure = 0.92 * Math.min(1, t / 3.5);
      look(orbit(tgt, lerp(0.86, 0.66, u), lerp(12, 24, u), lerp(-52, -30, u)), tgt, 24);
    },
    // steady macro track from the pommel over the oak-inlaid grip, through the
    // U-shaped recess and down the herringbone fullers
    clip2_guard_macro(t) {
      const u = t / 12;
      const tgt = C.local(0, lerp(0.068, -0.115, u), 0);
      const pos = tgt.clone().add(new T.Vector3(lerp(-0.012, 0.012, u), 0.072, 0.088));
      C.renderer.toneMappingExposure = 0.85;
      look(pos, tgt, 30);
    },
    // gentle arc while the object passes through the four casting stages
    clip3_casting_sequence(t) {
      const u = t / 10, tgt = C.exhibitCenter.clone();
      look(orbit(tgt, lerp(0.98, 0.90, u), lerp(26, 32, u), lerp(-16, 12, u)), tgt, 24);
    },
    // one full turn of the exhibit at constant angular speed
    clip4_subtypes_orbit(t) {
      const u = t / 10;
      C.display.rotation.y = Math.PI / 2 - 2 * Math.PI * u;
      C.display.updateMatrixWorld(true);
      const tgt = C.exhibitCenter.clone();
      look(orbit(tgt, 0.86, 24, 0), tgt, 24);
    },
  };
  return {
    async setup(s) {
      C.display.rotation.y = Math.PI / 2; C.display.updateMatrixWorld(true);
      C.renderer.toneMappingExposure = 0.95;
      await C.setSubtype(s.subtype);
      C.setExcavated(!!s.excavated);
      C.setStage('finished');
      if (liftFinished === null) liftFinished = C.lay.position.y;
      C.setStage(s.stage);
      if (s.holdLift) {           // keep the object still while its casting stage changes
        C.lay.position.y = liftFinished; C.display.updateMatrixWorld(true);
      }
    },
    frame(name, t) { paths[name](t); C.draw(); return true; },
  };
})();`;

const MIME = { '.html': 'text/html', '.js': 'application/javascript', '.json': 'application/json',
  '.glb': 'model/gltf-binary', '.png': 'image/png', '.hdr': 'application/octet-stream' };
function serve() {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const p = path.join(ROOT, decodeURIComponent(new URL(req.url, 'http://x').pathname));
      if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
      res.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' });
      fs.createReadStream(p).pipe(res);
    }).listen(0, '127.0.0.1', () => resolve(srv));
  });
}

const ffmpeg = (argv) => {
  const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...argv], { stdio: 'inherit' });
  if (r.status !== 0) throw new Error('ffmpeg failed: ' + argv.join(' '));
};
const FINAL = (title) => ['-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', '16',
  '-g', String(FPS), '-keyint_min', String(FPS), '-sc_threshold', '0', '-pix_fmt', 'yuv420p', '-r', String(FPS),
  '-movflags', '+faststart', '-metadata', `title=Lchashen-type sword: ${title}`,
  '-metadata', 'comment=3D reconstruction after Semyan et al. 2026, Open Archaeology 12(1): 20250093, CC BY 4.0'];

async function renderSegment(page, name, s, file, final, title) {
  await page.evaluate((x) => window.__clip.setup(x), s.setup);
  const n = Math.round((s.t1 - s.t0) * FPS);           // frame i shows t = t0 + i / FPS
  if (STILLS) {
    for (const f of [0, 0.25, 0.5, 0.75, 1]) {
      const t = s.t0 + Math.min(Math.round(f * n), n - 1) / FPS;
      await page.evaluate(([nm, tt]) => window.__clip.frame(nm, tt), [name, t]);
      await page.screenshot({ path: path.join(STILLS, `${name}_t${t.toFixed(2)}.png`) });
    }
    return n;
  }
  const enc = final ? FINAL(title) : ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '6', '-pix_fmt', 'yuv420p'];
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS),
    '-c:v', 'png', '-i', '-', ...enc, file], { stdio: ['pipe', 'inherit', 'inherit'] });
  const done = new Promise((res, rej) => ff.on('close', (c) => (c === 0 ? res() : rej(new Error('ffmpeg exit ' + c)))));
  for (let i = 0; i < n; i++) {
    await page.evaluate(([nm, tt]) => window.__clip.frame(nm, tt), [name, s.t0 + i / FPS]);
    const png = await page.screenshot({ type: 'png' });
    if (!ff.stdin.write(png)) await new Promise((r) => ff.stdin.once('drain', r));
  }
  ff.stdin.end();
  await done;
  return n;
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  if (STILLS) fs.mkdirSync(STILLS, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'clips-'));
  const srv = await serve();
  const browser = await chromium.launch({ args: args.gpu ? [] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.error('page error:', e.message));
  await page.route(/telegram\.org/, (r) => r.fulfill({ body: '', contentType: 'application/javascript' }));
  if (offline) {
    await page.route(/cdn\.jsdelivr\.net\/npm\/three@[^/]+\/(.*)/, (r) => r.fulfill({
      path: path.join(offline, 'three', r.request().url().replace(/^.*three@[^/]+\//, '')), contentType: 'application/javascript' }));
  }
  await page.goto(`http://127.0.0.1:${srv.address().port}/index.html?turntable=1&plinth=0&subtype=A&w=${W}&h=${H}`);
  // no HUD at all: hide every overlay, keep only the WebGL canvas
  await page.addStyleTag({ content: 'body > *:not(canvas) { display: none !important; } canvas#c { display: block !important; }' });
  await page.waitForFunction(() => window.__ready !== undefined && window.__cine, null, { timeout: 60000 });
  await page.evaluate(() => window.__ready);
  await page.evaluate(() => window.__cine.preload(['A', 'B', 'C']));
  await page.evaluate(PAGE_SETUP);

  const only = args.only ? String(args.only).split(',') : null;
  for (const [name, clip] of Object.entries(CLIPS)) {
    if (only && !only.some((o) => name.startsWith(o))) continue;
    const t0 = Date.now();
    const out = path.join(OUT, `${name}.mp4`);
    if (STILLS) {
      for (const s of clip.segments) await renderSegment(page, name, s, null, false);
      continue;
    }
    if (clip.segments.length === 1) {
      await renderSegment(page, name, clip.segments[0], out, true, clip.title);
    } else {
      const files = [];
      for (const [k, s] of clip.segments.entries()) {
        const f = path.join(tmp, `${name}_${k}.mp4`);
        await renderSegment(page, name, s, f, false);
        files.push(f);
      }
      // chain of linear cross-fades; offsets are the segments' start times
      const parts = [];
      let prev = '0:v';
      clip.segments.slice(1).forEach((s, k) => {
        const lab = k === clip.segments.length - 2 ? 'vout' : `x${k}`;
        parts.push(`[${prev}][${k + 1}:v]xfade=transition=fade:duration=${FADE}:offset=${s.t0.toFixed(4)}[${lab}]`);
        prev = lab;
      });
      ffmpeg([...files.flatMap((f) => ['-i', f]), '-filter_complex', parts.join(';'), '-map', '[vout]',
        '-t', String(clip.dur), ...FINAL(clip.title), out]);
    }
    console.log(`${name}.mp4  ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  }
  await browser.close();
  srv.close();
  fs.rmSync(tmp, { recursive: true, force: true });
})().catch((e) => { console.error(e); process.exit(1); });
