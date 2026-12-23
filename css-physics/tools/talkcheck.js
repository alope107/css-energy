// node tools/talkcheck.js out/talk.html : the talk's page (make talk; src/talk.py, talk.css), pass/fail. PLAIN page.
//   2D start   the front row is in its plane, the rows behind aren't drawn, and drawn they would be exactly behind it
//   2D drag    a dragged body follows the pointer (the ray through the 2D camera) and takes its copies with it
//   2D shake   shaken for half a second, nothing leaves the plane or turns out of it
//   as one     on the way into 3D the rows still move as one (just before the kick)
//   camera     it ends exactly where css-physics's is (its projection: lib/physics.js), with no animation left on it
//   apart      then each body is on its own: the rows differ, off their planes, inside the tray
//   3D drag    a dragged body follows the pointer through the 3D camera
//   keys       a drag leaves the focus on the step, so the arrow keys still change it (Firefox: a click does. A press
//              that moves isn't a click on a label there)
//   back       the 2D step again: the start of the scene, in the plane
// Physics is waited for in physics time and the transition on its own clock, so load makes this slower, not weaker (~25 s).
const {launch,fileUrl,bodyInfo,waitPhys,pollUntil,arena}=require('./lib/physics');const fs=require('fs');
const V=require('../../shared/js/verdict.js')();const FRONT=8,DEG=180/Math.PI;
const f=process.argv[2];const info=bodyInfo(fs.readFileSync(f,'utf8'));if(!info)throw new Error('no BODYINFO: build with PLAIN=1');
const N=info.length,ALL=[...Array(N).keys()],BEHIND=ALL.slice(FRONT);
(async()=>{const b=await launch();const p=await b.newPage({viewport:{width:1000,height:800}});await p.goto(fileUrl(f));
// every body's registers, read together
const state=()=>p.evaluate(n=>{const c=getComputedStyle(document.getElementById('LS')),g=k=>+c.getPropertyValue('--'+k);
 return {gi:Math.round(g('GI')),b:[...Array(n).keys()].map(i=>Object.fromEntries(['X','Y','Z','OA','OB','OC','VX','VY','VZ','WX','WY'].map(k=>[k,g(k+i)])))}},N);
const eng=k=>p.evaluate(k=>+getComputedStyle(document.querySelector('.eng')).getPropertyValue('--'+k),k);
const max=(is,fn)=>Math.max(...is.map(fn));
const z0=(await state()).b.map(o=>o.Z);
// how far a state is from its planes (px, and the orientation's part across them), and the rows from the front one (px)
const offPlane=s=>max(ALL,i=>Math.max(Math.abs(s.b[i].Z-z0[i]),100*Math.abs(s.b[i].OA),100*Math.abs(s.b[i].OB)));
const offFront=s=>max(BEHIND,i=>Math.hypot(s.b[i].X-s.b[i%FRONT].X,s.b[i].Y-s.b[i%FRONT].Y));
const speed=s=>max(ALL,i=>Math.hypot(s.b[i].VX,s.b[i].VY,s.b[i].VZ));
// (a copy is a step behind the front row: allow what the fastest body does in two)
const lag=s=>0.1+speed(s)/30;
// a body's centre on the page (its wrapper's origin, wherever the camera is)
const centre=i=>p.evaluate(i=>{const r=document.getElementById('w'+i).getBoundingClientRect();return [r.x,r.y]},i);
const drag=async(i,dx,dy)=>{const [x,y]=await centre(i);await p.mouse.move(x,y);await p.mouse.down();await waitPhys(p,150);const {gi}=await state();
 for(let k=1;k<=8;k++){await p.mouse.move(x+dx*k/8,y+dy*k/8);await waitPhys(p,60)}await waitPhys(p,900);
 const c=await centre(i);const s=await state();await p.mouse.up();return {gi,miss:Math.hypot(c[0]-x-dx,c[1]-y-dy),s}};

// an arrow key after a drag (Firefox: after a click too)
const FF=process.env.BROWSER==='firefox';
const arrow=async k=>{if(FF){await p.mouse.down();await p.mouse.up()}await p.keyboard.press(k)};

await waitPhys(p,2500);
{const s=await state();
 const r=await p.evaluate(([n,F])=>{const e=i=>document.getElementById('w'+i),vis=[];let off=0;
  for(let i=F;i<n;i++){vis.push(getComputedStyle(e(i)).visibility);const a=e(i).getBoundingClientRect(),c=e(i%F).getBoundingClientRect();off=Math.max(off,Math.hypot(a.x-c.x,a.y-c.y))}
  return {drawn:vis.filter(v=>v!=='hidden').length,off}},[N,FRONT]);
 V.ok('2D start',await eng('flat')===1&&offPlane(s)<0.01&&r.drawn===0&&r.off<0.5,`${offPlane(s).toFixed(4)} px off the plane, ${r.drawn} of the ${N-FRONT} bodies behind drawn, at most ${r.off.toFixed(2)} px on the screen from the ones in front`)}
// (the ball on top of the tower: out to the left, up in the air)
{const d=await drag(6,-180,-60);V.ok('2D drag',d.gi===7&&d.miss<12&&offPlane(d.s)<0.01&&offFront(d.s)<lag(d.s),
  `body ${d.gi-1} held, ${d.miss.toFixed(1)} px from the pointer, ${offPlane(d.s).toFixed(4)} px off the plane, the rows ${offFront(d.s).toFixed(2)} px apart`)}
{const l=await p.locator('#shake').boundingBox();await p.mouse.move(l.x+9,l.y+9);await p.mouse.down();let off=0,apart=0,v=0;
 for(let k=0;k<8;k++){await waitPhys(p,60);const s=await state();off=Math.max(off,offPlane(s));apart=Math.max(apart,offFront(s)/lag(s));v=Math.max(v,speed(s))}
 await p.mouse.up();V.ok('2D shake',v>100&&off<0.01&&apart<1,`up to ${v.toFixed(0)} px/s, ${off.toFixed(4)} px off the plane, the rows together`)}

// into 3D: the transition stopped just before the kick (its animations' own clock), then let go
await waitPhys(p,1500);await drag(4,-40,0);await arrow('ArrowRight');
{const at=await p.evaluate(()=>document.querySelector('.step:checked').id);V.ok('keys',at==='s-3d',`a drag${FF?', a click':''}, then the right arrow: ${at}`);if(at!=='s-3d')throw new Error('no transition to check')}
const ends=()=>p.evaluate(()=>document.querySelector('.eng').getAnimations().map(a=>[a.animationName,a.effect.getComputedTiming().delay,a.effect.getComputedTiming().endTime]));
const kick=(await ends()).find(a=>a[0]==='talk-kick');
await p.evaluate(t=>document.querySelector('.eng').getAnimations().forEach(a=>{a.pause();a.currentTime=t}),kick[1]-20);
await waitPhys(p,300);
{const s=await state();const vis=await p.evaluate(()=>[...document.querySelectorAll('.behind')].filter(e=>getComputedStyle(e).visibility!=='visible').length);
 V.ok('as one',await eng('flat')===1&&vis===0&&offPlane(s)<0.01&&offFront(s)<lag(s),`${kick[1]-20} ms in: every row drawn, ${offFront(s).toFixed(2)} px apart, ${offPlane(s).toFixed(4)} px off their planes`)}
await p.evaluate(()=>document.querySelector('.eng').getAnimations().forEach(a=>a.play()));
await pollUntil(p,async()=>!(await ends()).length,{interval:100,timeout:20000});await waitPhys(p,1500);
// (the tray's four posts: their boxes on the page, from their two ends' projections)
{const {proj}=await arena(p);const at=await p.evaluate(()=>['.p1','.p2','.p3','.p4'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.bottom]}));
 const want=[[-280,-180],[280,-180],[-280,180],[280,180]].map(([x,z])=>{const [a,c]=[proj([x,-280,z]),proj([x,0,z])];return [Math.min(a[0],c[0]),a[1],c[1]]});
 const off=Math.max(...at.flatMap((a,k)=>a.map((v,j)=>Math.abs(v-want[k][j]))));
 V.ok('camera',off<1&&!(await ends()).length,`the tray's posts at most ${off.toFixed(2)} px from css-physics's, ${(await ends()).length} animations left`)}
{const s=await state();const apart=max(BEHIND,i=>Math.hypot(s.b[i].X-s.b[i%FRONT].X,s.b[i].Y-s.b[i%FRONT].Y));
 const out=ALL.filter(i=>{const o=s.b[i];return !(Math.abs(o.X)<283&&Math.abs(o.Z)<183&&o.Y<3&&o.Y>-283)});const turned=max(ALL,i=>2*DEG*2*Math.atan(Math.hypot(s.b[i].OA,s.b[i].OB)));
 V.ok('apart',await eng('flat')===0&&apart>20&&offPlane(s)>5&&!out.length,`the rows up to ${apart.toFixed(0)} px apart, up to ${max(ALL,i=>Math.abs(s.b[i].Z-z0[i])).toFixed(0)} px off their planes and turned ${turned.toFixed(0)}° out of them; outside the tray: ${out.join(', ')||'none'}`)}
// (the body nearest the camera that a ray meets first: the lowest on the screen)
{const c=await Promise.all(ALL.map(centre));const i=ALL.reduce((a,k)=>c[k][1]>c[a][1]?k:a,0);const d=await drag(i,60,-120);
 V.ok('3D drag',d.gi===i+1&&d.miss<14,`body ${i}: GI ${d.gi}, ${d.miss.toFixed(1)} px from the pointer`)}
await arrow('ArrowLeft');await waitPhys(p,600);
// (the tower stands again; not where: the balls rolling in push it a little, how far depends on when this looks)
{const s=await state();const ys=[0,1,2,3].map(i=>-s.b[i].Y);
 V.ok('back',await eng('flat')===1&&offPlane(s)<0.01&&offFront(s)<lag(s)&&[25,75,118,145].every((y,i)=>Math.abs(ys[i]-y)<3),
  `the tower's boxes at heights ${ys.map(y=>y.toFixed(0)).join(', ')}, ${offPlane(s).toFixed(4)} px off the plane`)}
await b.close();V.done()})().catch(V.crash);
