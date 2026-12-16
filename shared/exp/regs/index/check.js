// check.js page.html… — correctness: for F frames, every reader's --out must equal (t mod 1000) + k, with t and k read
// from the same frame's computed style (READ=post: after the frame instead of in rAF). Prints one JSON line per page: frames, bad reads, frames where t / reader 0's
// k changed, and the first wrong read.
//   NODE_PATH=/workspaces/css-energy/css-physics/node_modules taskset -c 6,7 node check.js pages/*.html
const B = require('/workspaces/css-energy/shared/js/browser.js').profile('physics');
const path = require('path');
const F = +(process.env.F || 30), POST = process.env.READ === 'post';
(async () => {
  const b = await B.launch(); const p = await b.newPage();
  for (const f of process.argv.slice(2)) {
    await p.goto('file://' + path.resolve(f));
    await p.waitForTimeout(300);
    const r = await p.evaluate(([F, POST]) => new Promise(res => {
      const [m, N, R, where] = document.querySelector('meta[name=regidx]').content.split(' ');
      const rds = [...document.querySelectorAll('.rd')];
      let frames = 0, bad = 0, tch = 0, kch = 0, first = null, lt = null, lk = null;
      const step = () => {
        const t = +getComputedStyle(rds[0]).getPropertyValue('--t');
        rds.forEach((rd, j) => {
          const k = +getComputedStyle(rd).getPropertyValue('--k');
          const el = where === 'o' ? rd.firstChild : where === 'rd' ? rd : rd.querySelector('.' + where);
          const out = +getComputedStyle(el).getPropertyValue('--out');
          const want = (t % 1000) + k;
          if (Math.abs(out - want) > 1e-6) { bad++; if (!first) first = { frame: frames, j, t, k, out, want }; }
          if (j === 0) { if (lk !== null && k !== lk) kch++; lk = k; }
        });
        if (lt !== null && t !== lt) tch++; lt = t;
        if (++frames < F) next(); else res({ m, N: +N, R: +R, frames, reads: frames * rds.length, bad, tChanged: tch, k0Changed: kch, first });
      };
      // READ=post reads after the frame (a task queued from rAF): a view-timeline read settles only after the
      // frame's post-layout snapshot check, so a style flush inside rAF sees it unsettled
      const next = POST ? () => requestAnimationFrame(() => setTimeout(step, 0)) : () => requestAnimationFrame(step);
      next();
    }), [F, POST]);
    console.log(JSON.stringify(r));
  }
  await b.close();
})();
