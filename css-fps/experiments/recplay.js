// recplay.js captures/<name> [page]: replays a capture's camera (tools/rec) at its own timing, the pose pinned per frame on
// .cam as pose.js does, with the capture's start state (#INI from its first frame), at the capture's view size and
// device scale; traces the cc tile manager as tilemem.js does and prints the frames drawn with missing tiles (a layer
// drawn as nothing: what shows behind it), with the capture's times; SHOTS=dir saves the screencast's frames. GPU=1
// for GPU compositing (a real Chrome with a GPU), GPU_ARGS=--force-gpu-mem-available-mb=N for a small tile budget.
// Harness only.
const L = require('../tools/lib.js');
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
(async () => {
  const [dir, pageArg] = process.argv.slice(2);
  const meta = JSON.parse(fs.readFileSync(path.join(dir, 'frames.json'), 'utf8'));
  const st = JSON.parse(fs.readFileSync(path.join(dir, 'state.json'), 'utf8'));
  const page = pageArg || meta.page.replace(/^css-fps\//, '');
  const ini = {};
  st.cols.forEach((c, j) => { const n = st.ini && st.ini[j], v = st.rows[meta.frames[0].st][j]; if (n && v != null) ini[n] = v; });
  const col = n => st.cols.indexOf(n);
  const fr = n => meta.frames[Math.min(meta.frames.length, Math.max(1, n)) - 1];
  const tFrom = process.env.FROM ? fr(+process.env.FROM).t : 0, tTo = process.env.TO ? fr(+process.env.TO).t : Infinity, tb = st.rows[meta.frames[0].st][col('t')];
  const rows = st.rows.filter(r => r[col('t')] >= tb + tFrom && r[col('t')] <= tb + tTo).map(r =>
    [r[col('t')], r[col('cam.ex')], r[col('cam.ey')], r[col('cam.ez')], r[col('cam.vyt')], r[col('cam.cpt')], r[col('cam.crr')]]);
  const [vw, vh] = meta.view || [1280, 720], dpr = +(process.env.DPR || meta.dpr || 1);
  const t = await L.openAt(page, ini, {page: {viewport: {width: vw, height: vh}, deviceScaleFactor: dpr}});
  const A = await L.arena(t);
  await t.p.mouse.move(A.cx, A.cy);
  await t.p.waitForTimeout(1500);
  const EYE = +(t.info.consts.EYE || 50);
  await t.p.evaluate(() => { const s = document.createElement('style'); s.id = 'pose'; document.head.append(s); });
  const shots = [];
  if (process.env.SHOTS) {
    fs.mkdirSync(process.env.SHOTS, {recursive: true});
    t.cdp.on('Page.screencastFrame', async f => { shots.push({ts: f.metadata.timestamp, data: f.data}); t.cdp.send('Page.screencastFrameAck', {sessionId: f.sessionId}).catch(() => {}); });
    await t.cdp.send('Page.startScreencast', {format: 'jpeg', quality: 80, everyNthFrame: 1});
  }
  const events = [];
  t.cdp.on('Tracing.dataCollected', d => events.push(...d.value));
  const done = new Promise(r => t.cdp.once('Tracing.tracingComplete', r));
  await t.cdp.send('Tracing.start', {traceConfig: {includedCategories: ['cc', 'disabled-by-default-cc.debug', 'blink.user_timing']}, transferMode: 'ReportEvents'});
  // (in the page: each frame, the row at the capture's time; a user-timing mark per row reached, named by its time)
  await t.p.evaluate(([rows, EYE]) => new Promise(res => {
    const s = document.getElementById('pose'), t0 = performance.now(), r0 = rows[0][0];
    let k = -1;
    const f = () => {
      const now = performance.now() - t0 + r0;
      let j = k; while (j + 1 < rows.length && rows[j + 1][0] <= now) j++;
      if (j !== k) { k = j; const [tt, ex, ey, ez, yaw, pitch, roll] = rows[k];
        s.textContent = `.cam{--cox:0 !important;--coy:0 !important;--coz:0 !important;--yp:0 !important;--exr:${ex} !important;--eyc:${ey + EYE} !important;--ezr:${ez} !important;--yo:${yaw} !important;--cpt:${pitch} !important;--crr:${roll} !important}.look{--cpt:${pitch} !important;--crr:${roll} !important}`;
        performance.mark('r' + Math.round(tt)); }
      if (k + 1 >= rows.length) res(); else requestAnimationFrame(f);
    };
    requestAnimationFrame(f);
  }), [rows, EYE]);
  await t.p.waitForTimeout(300);
  await t.cdp.send('Tracing.end'); await done;
  if (process.env.SHOTS) await t.cdp.send('Page.stopScreencast');
  // capture time of each trace event: the last row mark at or before it
  const marks = events.filter(e => /^r\d+$/.test(e.name)).map(e => [e.ts, +e.name.slice(1)]).sort((a, b) => a[0] - b[0]);
  const ct = ts => { let v = null; for (const [m, c] of marks) { if (m <= ts) v = c; else break; } return v; };
  const ft = c => { if (c == null) return '?'; let b = meta.frames[0]; for (const f of meta.frames) if (f.t + st.rows[meta.frames[0].st][col('t')] <= c) b = f; return b.f.slice(1, 5); };
  const crp = events.filter(e => e.name === 'LayerTreeHostImpl::CalculateRenderPasses' && e.args && 'missing tiles' in e.args);
  const miss = crp.filter(e => e.args['missing tiles'] > 0);
  const prep = events.filter(e => e.name === 'DidPrepareTiles' && e.args.state);
  const oom = prep.filter(e => e.args.state.did_oom_on_last_assign);
  const lim = prep.length ? prep[0].args.state.global_state.hard_memory_limit_in_bytes / 2 ** 20 : 0;
  console.log(`${path.basename(dir)}: ${vw}x${vh} at ${dpr}x, ${process.env.GPU === '1' ? 'GPU' : 'software'} compositing; tile budget ${lim} MB, ${oom.length} of ${prep.length} assignments ran out`);
  console.log(`${crp.length} frames built, ${miss.length} with missing tiles` + (miss.length ? ': ' + miss.map(e => `${ft(ct(e.ts))}:${e.args['missing tiles']}${e.args.draw_result === 1 ? '' : '(aborted)'}`).join(' ') : ''));
  console.log('(frame:tiles, frame = the capture frame the replay was at)');
  const gs = prep.map(e => e.args.state.global_state);
  if (process.env.V) console.log(JSON.stringify(prep[prep.length - 1].args.state).slice(0, 1500));
  const mem = prep.map(e => { const s = e.args.state; return s.memory_usage || (s.global_state && s.global_state.memory_usage) || null; });
  if (gs.length) console.log('tile memory needed (MB) max:', Math.max(...prep.map(e => (e.args.state.total_gpu_memory_used_bytes || e.args.state.memory_required_bytes || 0) / 2 ** 20)).toFixed(0));
  if (process.env.SHOTS) {
    shots.forEach((s, i) => fs.writeFileSync(path.join(process.env.SHOTS, `s${String(i + 1).padStart(4, '0')}.jpg`), Buffer.from(s.data, 'base64')));
    console.log(`${shots.length} screencast frames in ${process.env.SHOTS}`);
  }
  await t.b.close();
})();
