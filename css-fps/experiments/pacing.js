// pacing.js page.html ... : physics steps per drawn frame at a screen's refresh rate, load-independent: the page's clock
// (#LT's clk) is paused and moved by one refresh period per animation frame (HZ=60,120; NOISE=0.2 ms of jitter), while ↑
// walks the player; steps are counted from the walk (each is its speed / RATE long). Harness only.
const L = require('../tools/lib.js');
(async () => {
  for (const page of process.argv.slice(2)) for (const hz of (process.env.HZ || '60,120').split(',').map(Number)) {
    const t = await L.open(page), {RATE = 90} = t.info.consts;
    await L.ready(t, 30000);
    await t.p.waitForTimeout(1500);     // (what the slow frames of the load left in the bank ran as two steps more: 1.11x)
    const ctl = {}, walk = L.hold(t, 'ArrowUp', 60000, {ctl, delay: 0});
    await t.p.waitForTimeout(400);
    const st = await t.p.evaluate(([hz, noise]) => new Promise(res => {
      const LT = document.getElementById('LT'), LS = getComputedStyle(document.getElementById('LS'));
      const clk = LT.getAnimations().find(a => a.animationName === 'clk'); clk.pause();
      const t0 = clk.currentTime, out = []; let k = 0;
      const f = () => { out.push([+LS.getPropertyValue('--Z0'), +LS.getPropertyValue('--Y0'), +LS.getPropertyValue('--VZ0')]); if (++k > 100) return res(out);
        clk.currentTime = t0 + k * 1000 / hz + (Math.random() + Math.random() - 1) * noise; requestAnimationFrame(f); };
      requestAnimationFrame(f); }), [hz, +(process.env.NOISE || 0.2)]);
    const z = st.map(r => r[0]);
    ctl.stop = true; await walk; await t.b.close();
    // (a frame's move over the speed it has: a step's length changes when it bumps into something)
    const n = z.slice(1).map((v, i) => [Math.abs(v - z[i]), Math.abs(st[i + 1][2])]).slice(10).filter(r => r[1] > 60).map(([d, v]) => Math.round(d / (v / RATE))), c = {};
    n.forEach(x => { c[x] = (c[x] || 0) + 1; });
    console.log(`${page} at ${hz} Hz: steps per frame ${JSON.stringify(c)}, speed ${(n.reduce((a, b) => a + b, 0) / n.length * hz / RATE).toFixed(2)}x, ` +
                `pattern ${n.slice(0, 40).join('')} (${n.length} frames)`);
  }
})();
