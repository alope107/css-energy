// node tools/overlaycheck.js page.html : regression test: the grab overlay (ring, pin, tether) follows the drag (exit 1 on failure, 2 if the harness breaks)
// PLAIN single-engine page. Presses on a body, drags it, then holds still, and on every frame checks: the ring is centred
// on the hovered cell of the pointer grid (the pointer is that cell's centre) and its size is 16 units (--u: the arena's width / VW); the pin keeps its 8 px size and stays in the
// arena; the tether's box spans from the pin's centre to the ring's centre. (The bug this guards: in Firefox the overlay
// used --u unregistered, so its cqw resolved against #LM, the Firefox-only size container whose size changes every
// frame, and the ring, pin and tether jumped around while the drag itself worked.)
// WebKit has no hovered cell while a button is down and reads the mouse with a slider (src/webkit_mouse.py): there the ring
// is centred on the pointer, to that reading's step (8 px across at most), one of the last frames' while it moves.
const {launch,open,bodyInfo,arena,waitPhys,onFrames}=require('./lib/physics');onFrames();const fs=require('fs');
const V=require('../../shared/js/verdict.js')();const WK=/^(webkit|safari)$/.test(process.env.BROWSER||'');
(async()=>{const f=process.argv[2];const src=fs.readFileSync(f,'utf8');const info=bodyInfo(src);
if(!info)throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const VW=+(src.match(/\.view\{[^}]*width:(\d+)px/)||[])[1]||900;
const b=await launch();const p=await open(b,f,{viewport:{width:1000,height:900}});
// (the tower settles first: 2.5 s of physics time, however loaded the machine)
await waitPhys(p,2500);
const {ar,proj}=await arena(p);const u=ar.width/VW;
// aim at the body nearest the camera among the first few (the tower's bottom box in the default scene)
const st=await p.evaluate(()=>{const c=getComputedStyle(document.getElementById('LS'));return [0,1,2,3].map(i=>[+c.getPropertyValue('--X'+i),+c.getPropertyValue('--Y'+i),+c.getPropertyValue('--Z'+i)])});
const [bx,by]=proj(st[0]);
await p.mouse.move(bx,by);await p.mouse.down();
const sample=(n=1)=>p.evaluate(n=>new Promise(done=>{const all=[],res=s=>{all.push(s);all.length<n?requestAnimationFrame(one):done(all)};
 const one=()=>{const r=s=>{const e=document.querySelector('#ENG '+s);const x=e.getBoundingClientRect();return {x:x.x,y:x.y,w:x.width,h:x.height,cx:x.x+x.width/2,cy:x.y+x.height/2,op:+getComputedStyle(e).opacity}};
 const h=document.querySelector('.gr>b>i:hover');const hc=h&&h.getBoundingClientRect();
 res({ring:r('.ring'),pin:r('.pin'),tether:r('.tether'),cell:hc&&{cx:hc.x+hc.width/2,cy:hc.y+hc.height/2},GI:Math.round(+getComputedStyle(document.getElementById('LS')).getPropertyValue('--GI'))})};requestAnimationFrame(one)}),n);
const fails={ring:[],pin:[],tether:[]};let n=0,held=0;const at=[[bx,by]];
// (no cell is NaN: that fails too. It passed once, and hid that a drag in WebKit lost the pointer)
const offRing=(r,c)=>WK?Math.min(...at.slice(-4).map(([x,y])=>Math.hypot(Math.max(0,Math.abs(r.cx-x)-8),r.cy-y))):c?Math.hypot(r.cx-c.cx,r.cy-c.cy):NaN;
const check=(s,tag)=>{n++;if(!(s.GI>=1&&s.GI<=info.length))return;held++;const [mx,my]=WK?at.at(-1):s.cell?[s.cell.cx,s.cell.cy]:[NaN,NaN];
 const bad=(k,m)=>fails[k].length<6&&fails[k].push(`${tag}: ${m}`);
 if(s.ring.op<0.99)bad('ring',`ring opacity ${s.ring.op}`);
 if(!(offRing(s.ring,s.cell)<=3))bad('ring',`ring centre ${s.ring.cx.toFixed(1)},${s.ring.cy.toFixed(1)} vs ${WK?'the pointer':'hovered cell'} ${mx.toFixed(1)},${my.toFixed(1)}`);
 if(Math.abs(s.ring.w-16*u)>1.5||Math.abs(s.ring.h-16*u)>1.5)bad('ring',`ring size ${s.ring.w.toFixed(1)}x${s.ring.h.toFixed(1)}, expected ${(16*u).toFixed(1)}`);
 if(Math.abs(s.pin.w-8)>0.5||Math.abs(s.pin.h-8)>0.5)bad('pin',`pin size ${s.pin.w.toFixed(1)}x${s.pin.h.toFixed(1)}`);
 if(s.pin.cx<ar.x||s.pin.cx>ar.x+ar.width||s.pin.cy<ar.y||s.pin.cy>ar.y+ar.height)bad('pin',`pin outside the arena at ${s.pin.cx.toFixed(0)},${s.pin.cy.toFixed(0)}`);
 const t=s.tether,x0=Math.min(s.pin.cx,s.ring.cx),x1=Math.max(s.pin.cx,s.ring.cx),y0=Math.min(s.pin.cy,s.ring.cy),y1=Math.max(s.pin.cy,s.ring.cy);
 if(Math.abs(t.x-x0)>4||Math.abs(t.x+t.w-x1)>4||Math.abs(t.y-y0)>4||Math.abs(t.y+t.h-y1)>4)
  bad('tether',`tether box ${t.x.toFixed(0)},${t.y.toFixed(0)} ${t.w.toFixed(0)}x${t.h.toFixed(0)} vs pin→ring ${x0.toFixed(0)},${y0.toFixed(0)}–${x1.toFixed(0)},${y1.toFixed(0)}`)};
for(let k=0;k<25;k++){at.push([bx+6*k,by-3*k]);await p.mouse.move(...at.at(-1));check((await sample())[0],`drag ${k}`)}
(await sample(40)).forEach((s,k)=>{if(k===4)at.splice(0,at.length-1);check(s,`hold ${k}`)});     // (40 frames in a row, read in the page)
await p.mouse.up();await b.close();
V.ok('held',held>=30,`${held} of ${n} frames held a body (at least 30)`);
V.ok('ring',!fails.ring.length,fails.ring.join('; ')||`centred on ${WK?'the pointer':"the pointer's cell"}, 16 units wide, opaque in ${held} frames`);
V.ok('pin',!fails.pin.length,fails.pin.join('; ')||`8 px, inside the arena in ${held} frames`);
V.ok('tether',!fails.tether.length,fails.tether.join('; ')||`spans pin to ring in ${held} frames`);
V.done()})().catch(V.crash);
