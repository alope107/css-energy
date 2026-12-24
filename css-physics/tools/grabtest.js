// node tools/grabtest.js page.html : regression test: holding one body must not move any other (exit 1 on failure)
// PLAIN single-engine page; the field scene (SCENE=field FIELD_GAP=30: bodies spread apart) covers every pair.
// The bug this guards: body 0's grab block was gated by style(--GIr), true whenever anything was held, so every drag
// also pulled body 0 (BOOLQ=1 without the multi-valued-flag guard in rigid3d.gate_query). A live drag tested it badly: a pair counted only while the
// other body was in free flight, and under load 9 to 21 of 30 presses checked no body at all.
// Here the page's state is frozen (lib/physics.js bakeRegisters, exact: the next state is a pure function of it,
// so the result doesn't depend on timing or machine load), with the pointer set through inline styles, and the
// next state each configuration writes back (the register offsets) compared with the next state of the same state
// with nothing pressed. Two states: the scene as loaded (asleep) and the same bodies all awake and moving.
//   pick   a press at each body's centre (--att 1, GI 0, the pointer on its projection) latches that body, or one
//          nearer the camera, into GI
//   miss   a press that picked nothing (GI = N+1) changes no body's next state
//   hold   holding body k (GI = k+1, the grab point latched by its pick, the pointer moved away) changes k's next
//          state, and no other body's: every held/other pair not linked by near pairs (the broadphase's near flags,
//          directly or through other bodies: contacts pass the held body's pull along a chain within one step)
// Live pressing (:active, the pick on a real press, the drag following the pointer) is overlaycheck.js's (all
// browsers) and touchcheck.js's (Chromium). Exit 1 on a failure, 2 if the harness breaks.
const {launch,open,vars,pollUntil,bodyInfo,registerNames,bakeRegisters,viewPoint,onFrames}=require('./lib/physics');onFrames();
const fs=require('fs'),path=require('path');
const V=require('../../shared/js/verdict.js')();
const f=process.argv[2];
(async()=>{const src=fs.readFileSync(f,'utf8');const info=bodyInfo(src);if(!info)throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const N=info.length,names=registerNames(src);
// each register element's two offsets, top then left: calc((a - var(--N<x>) * k) * 1px) (cssgraph.readback.offset), so
// the value at an offset is (a - offset) / k
const regs={};for(const m of src.matchAll(/#(r\d+)\{view-timeline:[^;]*;top:([^;]*);left:([^}]*)\}/g))
 regs[m[1]]=[m[2],m[3]].map(e=>{const q=e.match(/calc\(\((-?[\d.e]+) - var\(--(\w+)(?:, var\(--(\w+)\))?\) \* ([\d.e]+)\) \* 1px\)/);
  if(!q)throw new Error(`can't read register ${m[1]}: ${e.slice(0,120)}`);return {a:+q[1],name:q[3]||q[2].replace(/^N/,''),k:+q[4]}});
const HALF=[];for(const [id,[t,l]] of Object.entries(regs)){HALF.push([id,0,t],[id,1,l])}
const body=n=>{const m=n.match(/^[A-Z]+(\d+)$/);return m?+m[1]:-1};
const decode=(h,off)=>(h.a-off)/h.k;
const GRAB=/^(TP|DB|GI|GOX|GOY|GOZ|GT)$/;   // the clock's and the grab latch's: they differ by design
const b=await launch();
// the scene as loaded, once it holds still (registers read twice 200 ms apart agree)
const p0=await open(b,f,{viewport:{width:1000,height:900}});
let vals,prev=null;await pollUntil(p0,async()=>{vals=await vars(p0,'#LS',names);
 const same=prev&&names.every((n,i)=>GRAB.test(n)||vals[i]===prev[i]);prev=vals;return same},{interval:200,timeout:30000});
await p0.close();
const states={
 resting:names.map((n,i)=>+vals[i]),
 // every body awake (SC 0) and moving: velocities and spins from a fixed pattern
 moving:names.map((n,i)=>{const m=n.match(/^([A-Z]+)(\d+)$/);if(!m)return +vals[i];if(m[1]==='SC')return 0;
  if(/^[VW][XYZ]$/.test(m[1]))return (m[1][0]==='V'?40:1)*Math.sin(+m[2]*3.1+'XYZ'.indexOf(m[1][1])*1.7);return +vals[i]})};
for(const [st,v] of Object.entries(states)){
 const out=path.join(path.dirname(f),`grabtest_${st}_${path.basename(f)}`);
 // the clock's registers out (TP = DB = 0: every pass steps, as in xcheck.js), the pointer's animation off
 fs.writeFileSync(out,bakeRegisters(src,names,v,true).replace('</style>','#LT{animation-name:clk;--TP:0;--DB:0}.ptr{animation:none!important}</style>'));
 const p=await open(b,out,{viewport:{width:1000,height:900}});
 const t=await pollUntil(p,()=>p.evaluate(()=>+getComputedStyle(document.getElementById('LT')).getPropertyValue('--now')>0.3),{interval:100,timeout:60000});
 if(!t.value)throw new Error(`${st}: the frozen page's clock didn't start in 60 s`);
 // set the press (--att on #app; on .ptr too, which has its own in WebKit: src/webkit_mouse.py), the latch (on #LS) and the pointer (on .ptr) inline, then read the next state
 // until two reads a couple of frames apart agree
 const press=async c=>{await p.evaluate(c=>{const S=(sel,k,v)=>document.querySelector(sel).style.setProperty('--'+k,v);
   S('#app','att',c.att);S('.ptr','att',c.att);for(const k of ['GI','GT','GOX','GOY','GOZ'])S('#LS',k,c[k]??0);S('.ptr','sx',c.sx??0);S('.ptr','sy',c.sy??0)},c);
  let last=null;for(let k=0;k<30;k++){const r=await p.evaluate(()=>new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(()=>
    res(Object.fromEntries([...document.querySelectorAll('.regs i[id]')].map(e=>{const a=e.getBoundingClientRect(),c=e.parentElement.getBoundingClientRect();return [e.id,[a.top-c.top,a.left-c.left]]})))))));
   if(last&&HALF.every(([id,j,h])=>h.name==='TP'||h.name==='DB'||r[id][j]===last[id][j]))return r;last=r}
  throw new Error(`${st}: the next state didn't settle`)};
 const val=(r,n)=>{const x=HALF.find(([,,h])=>h.name===n);return decode(x[2],r[x[0]][x[1]])};
 // registers of body set `who` (a predicate) that differ between two next states by more than 2 LayoutUnits
 const diff=(r,ref,who)=>HALF.filter(([id,j,h])=>!GRAB.test(h.name)&&who(body(h.name))&&Math.abs(r[id][j]-ref[id][j])>2/64)
  .map(([id,j,h])=>[h.name,decode(h,r[id][j])-decode(h,ref[id][j])]);
 const ref=await press({att:0});
 // near pairs in the reference (the broadphase's flags on #L0)
 const near=await p.evaluate(N=>{const c=getComputedStyle(document.getElementById('L0'));const o=[];
  for(let i=0;i<N;i++)for(let j=i+1;j<N;j++)if(+c.getPropertyValue(`--np${i}_${j}`)>0)o.push([i,j]);return o},N);
 // linked bodies: components of the near graph
 const comp=info.map((_,i)=>i);const root=i=>comp[i]===i?i:(comp[i]=root(comp[i]));for(const [a,c] of near)comp[root(a)]=root(c);
 const linked=(i,j)=>root(i)===root(j);
 const B=info.map((_,i)=>['X','Y','Z'].map(a=>v[names.indexOf(a+i)]));
 const pts=B.map(q=>viewPoint(q));
 // miss
 {const d=diff(await press({att:1,GI:N+1,sx:pts[0][0],sy:pts[0][1]}),ref,()=>true);
  V.ok(`${st} miss`,!d.length,d.length?`a press that picked nothing changed ${d.slice(0,6).map(([n,x])=>`${n} by ${x.toPrecision(3)}`).join(', ')}`:
   `a press that picked nothing changes no body's next state`)}
 // pick and hold each body
 const badPick=[],badHold=[],weak=[];let pairs=0,exact=0,dvMin=Infinity,dvMax=0;
 for(let k=0;k<N;k++){const [sx,sy,dk]=pts[k];
  const r=await press({att:1,GI:0,sx,sy});const h=Math.round(val(r,'GI'))-1;
  if(h===k)exact++;else if(!(h>=0&&h<N&&pts[h][2]>dk))badPick.push(`body ${k}: ${h>=0&&h<N?'body '+h+', which is farther':'nothing'}`);
  // the grab point: the pick's latch when it picked k, else k's centre (offset 0, the ray parameter at its closest point)
  let g={GT:val(r,'GT'),GOX:val(r,'GOX'),GOY:val(r,'GOY'),GOZ:val(r,'GOZ')};
  if(h!==k){const [x,y,z]=B[k];
   const c=await p.evaluate(()=>{const s=getComputedStyle(document.getElementById('L0'));return ['rox','roy','roz','rdx','rdy','rdz'].map(k=>+s.getPropertyValue('--'+k))});
   const o=c.slice(0,3),d=c.slice(3);g={GT:((x-o[0])*d[0]+(y-o[1])*d[1]+(z-o[2])*d[2])/(d[0]**2+d[1]**2+d[2]**2),GOX:0,GOY:0,GOZ:0}}
  // hold with the pointer moved 40 view units right and 60 up: the grab spring pulls
  const r2=await press({att:1,GI:k+1,...g,sx:sx+40,sy:sy-60});
  const mine=diff(r2,ref,i=>i===k);const dv=Math.hypot(...['VX','VY','VZ'].map(a=>val(r2,a+k)-val(ref,a+k)));
  dvMin=Math.min(dvMin,dv);dvMax=Math.max(dvMax,dv);if(!mine.length||dv<1)weak.push(k);
  const others=diff(r2,ref,i=>i>=0&&i!==k&&!linked(i,k));pairs+=info.filter((_,i)=>i!==k&&!linked(i,k)).length;
  for(const [n,x] of others)if(badHold.length<8)badHold.push(`holding ${k} changed ${n} by ${x.toPrecision(3)}`);
  else badHold.push('…')}
 V.ok(`${st} pick`,!badPick.length,badPick.length?`a press at the centre of ${badPick.slice(0,6).join('; ')}`:
  `a press at each body's centre picks it or a nearer one (${exact}/${N} itself)`);
 V.ok(`${st} hold`,!badHold.length&&!weak.length&&pairs>=N*(N-1)/2,
  (badHold.length?[...new Set(badHold)].join('; ')+'; ':'')+(weak.length?`held bodies not pulled: ${weak.join(', ')}; `:'')+
  `${pairs} held/other pairs apart checked (of ${N*(N-1)}; ${near.length} near pairs), held body's velocity change ${dvMin.toFixed(0)}–${dvMax.toFixed(0)} px/s`);
 await p.close()}
await b.close();V.done()})().catch(V.crash);
