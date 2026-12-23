// engine/gpu.js: what does Chrome draw with on this machine, and which flags get it the real GPU? (harness only)
//
//   node engine/gpu.js            (`make gpu` at the repo root; CHROME=/path picks the build; ~30 s)
//
// Run it first in a container that was given a GPU (.devcontainer/README.md). Headless Chrome never uses one by itself:
// Playwright starts it with --use-angle=swiftshader-webgl, and Chrome composites in software on that. This starts it in
// every way that could reach the hardware, and prints for each the renderer it got (the one a page's WebGL reads), and
// whether the compositor and the raster use it (chrome://gpu's table): a renderer without those two draws no page.
//   PASS draws   every way of starting Chrome gave a renderer (the probe itself works)
//   PASS gpu     some flags get the hardware: the first ones are printed for pasting. Only asked where /dev/dri exists
//   PASS kvm     /dev/kvm opens (shared/android's emulator runs at full speed). Only asked where it exists
const fs = require('fs'), cp = require('child_process');
const { profile } = require('../shared/js/browser.js');
const V = require('../shared/js/verdict.js')();
const B = profile('physics');

const GL = ['--use-angle=gl-egl', '--ignore-gpu-blocklist'];
// (without --disable-vulkan-surface the compositor wants a window surface, which a headless Chrome and Xvfb don't have)
const VK = ['--use-angle=vulkan', '--enable-features=Vulkan', '--disable-vulkan-surface', '--ignore-gpu-blocklist'];
const SW = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'];
// [window: headless, a headful Chrome without a display (ozone), or a headful one on Xvfb; flags; note]
const WAYS = [
  ['headless', [], 'as most tools start it'], ['headless', SW, "css-fps's GPU=1"], ['headless', GL], ['headless', VK],
  ['headful', ['--ozone-platform=headless', ...GL]], ['headful', ['--ozone-platform=headless', ...VK]],
  ['Xvfb', []], ['Xvfb', GL], ['Xvfb', VK]];
const software = r => /swiftshader|llvmpipe|lavapipe|softpipe|swrast/i.test(r);

// an X server of our own on a free display number, which it picks itself
function xvfb() {
  return new Promise(res => {
    const p = cp.spawn('Xvfb', ['-displayfd', '3', '-screen', '0', '1280x900x24', '-nolisten', 'tcp'], { stdio: ['ignore', 'ignore', 'ignore', 'pipe'] });
    p.on('error', () => res(null)); p.on('exit', () => res(null));
    p.stdio[3].once('data', d => res({ display: ':' + String(d).trim(), stop: () => p.kill() }));
  });
}
async function look(args, opts) {
  const b = await B.launch({ ...opts, extraArgs: args });
  try {
    const page = await b.newPage(), { gpu } = await (await b.newBrowserCDPSession()).send('SystemInfo.getInfo');
    const webgl = await page.evaluate(() => {
      const g = document.createElement('canvas').getContext('webgl'), x = g && g.getExtension('WEBGL_debug_renderer_info');
      return g ? g.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : g.RENDERER) : '';
    });
    const on = k => /^enabled/.test(gpu.featureStatus[k] || '');
    return { webgl: webgl || (gpu.auxAttributes || {}).glRenderer || '', compositing: on('gpu_compositing'), raster: on('rasterization') };
  } finally { await b.close(); }
}
const can = f => { try { fs.accessSync(f, fs.constants.R_OK | fs.constants.W_OK); return true; } catch (e) { return false; } };

async function main() {
  const nodes = fs.existsSync('/dev/dri') ? fs.readdirSync('/dev/dri').filter(f => /^(card|renderD)/.test(f)).map(f => '/dev/dri/' + f) : [];
  const shut = nodes.filter(f => !can(f)).map(f => `${f} (group ${fs.statSync(f).gid})`);
  console.log(nodes.length ? `devices: ${nodes.join(' ')}${shut.length ? `; this user (groups ${process.getgroups().join(' ')}) can't open ${shut.join(', ')}` : ''}`
    : 'no /dev/dri here: only software renderers to find (.devcontainer/README.md has the container with a GPU)');
  const vk = cp.spawnSync('vulkaninfo', ['--summary'], { encoding: 'utf8', timeout: 20000 });
  if (!vk.error) console.log('vulkaninfo: ' + ((vk.stdout || '').match(/deviceName\s*=.*/g) || ['no device']).map(l => l.replace(/.*=\s*/, '')).join('; '));
  const x = await xvfb();
  const got = [], none = [];
  for (const [win, args, note] of WAYS) {
    const flags = args.join(' ') || 'no flags', name = `${win.padEnd(8)} ${flags}${note ? ` (${note})` : ''}`;
    if (win === 'Xvfb' && !x) { console.log(`${name}\n    skipped: no Xvfb`); continue; }
    try {
      const r = await look(args, win === 'headless' ? {} : { headless: false, env: win === 'Xvfb' ? { ...process.env, DISPLAY: x.display } : process.env });
      console.log(`${name}\n    ${r.webgl || 'no WebGL'} | page drawn ${r.compositing && r.raster ? 'with it' : r.compositing ? 'in software, composited with it' : 'in software'}`);
      if (!r.webgl) none.push(name); else if (!software(r.webgl) && r.compositing) got.push([win, args]);
    } catch (e) { none.push(name); console.log(`${name}\n    didn't start: ${e.message.split('\n')[0]}`); }
  }
  if (x) x.stop();
  V.ok('draws', !none.length, none.length ? 'no renderer from ' + none.join('; ') : 'every way of starting Chrome gave a renderer');
  if (nodes.length) {
    V.ok('gpu', got.length, got.length ? `${got.map(([w, a]) => `${w} ${a.filter(f => /angle|ozone/.test(f)).join(' ')}`).join(', ')} draw${got.length > 1 ? '' : 's'} with the hardware`
      : shut.length ? "the devices are there but this user can't open them: the image was built before .devcontainer/gpu/host.sh wrote their groups; rebuild it"
      : 'the devices open, yet Chrome found only software drivers: see vulkaninfo and `eglinfo -B` (mesa-utils)');
    const hl = got.find(([w]) => w === 'headless');
    if (hl) console.log(`For the tools: extraArgs: ${JSON.stringify(hl[1])}\n  css-fps: GPU=1 GPU_ARGS='${hl[1].join(' ')}'    css-physics's stylebench.js: ARGS='${hl[1].join(' ')}'`);
  }
  if (fs.existsSync('/dev/kvm')) V.ok('kvm', can('/dev/kvm'), can('/dev/kvm') ? 'opens' : `exists, but this user can't open it (group ${fs.statSync('/dev/kvm').gid})`);
}
main().then(V.done, V.crash);
