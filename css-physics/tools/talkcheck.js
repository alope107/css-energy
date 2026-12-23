// node tools/talkcheck.js out/talk.html : the talk's page (make talk; src/talk.py, talk.css), pass/fail. PLAIN page.
//   empty      the 2D playfield starts out empty: every square waits above the view, nothing else is drawn, hands off
//   drops      the squares land one after the other, in their order
//   triangle   they stand as a triangle: each at its layer's height, near its place (the physics' own, so a bit crooked), asleep
//   2D drag    a dragged square follows the pointer (the ray through the 2D camera), in the plane
//   keys       a drag leaves the focus on the step, so the arrow keys still change it (Firefox: a click does. A press
//              that moves isn't a click on a label there. WebKit: a click on the step's button: the slider that reads the
//              mouse has the focus after a drag)
//   back       the 2D step again: the playfield is empty again
//   early      into 3D with two squares in play: the others drop at once, and wherever they land it is in the plane and the tray
//   fill       on the camera's way around the other cubes land one after the other, each out of view until it drops
//   pyramid    up to the throw: every cube at its layer's height, near its place, asleep; the ball isn't drawn, hands off
//   camera     it ends exactly where css-physics's is (its projection: lib/physics.js), with no animation left on it
//   over       the ball knocks it over: the top is down, most cubes are elsewhere, and all of it is inside the tray
//   3D drag    then the buttons are there and a dragged body follows the pointer through the 3D camera
//   2D touch, 3D touch   the same by finger on a phone: it holds nothing while the sequence plays, then the body it is on (Chromium)
// The page's own animations are stopped and moved on in step with physics time (play()), so load makes this slower, not
// weaker (on issued frames in Chromium, lib/physics.js onFrames; ~65 s in real time, PUMP=0).
const {launch,fileUrl,bodyInfo,waitPhys,engineOf,arena,onFrames,JOBS}=require('./lib/physics');onFrames();const fs=require('fs');
const V=require('../../shared/js/verdict.js')();const DEG=180/Math.PI;
const f=process.argv[2];const info=bodyInfo(fs.readFileSync(f,'utf8'));if(!info)throw new Error('no BODYINFO: build with PLAIN=1');
// (talk.py SQUARES, then FILL)
const PLACE=[[-56,-25,0],[0,-25,0],[56,-25,0],[-28,-75,0],[28,-75,0],[0,-125,0],...[-56,56].flatMap(z=>[-56,0,56].map(x=>[x,-25,z])),[0,-75,-56],[0,-75,56]];
const BALL=info.length-1,CUBES=[...PLACE.keys()],SQUARES=CUBES.slice(0,6),FILL=CUBES.slice(6),ALL=[...CUBES,BALL];if(BALL!==PLACE.length)throw new Error(`${BALL} cubes on the page`);
// (30 frames a second where the harness issues them: two physics steps in each, so half the frames)
const FRAMES={fps:30};
// what a part of the check does with its page
const tools=async p=>{
const {SLEEP_K}=await engineOf(p);
// every body's registers, read together
const state=()=>p.evaluate(n=>{const c=getComputedStyle(document.getElementById('LS')),g=k=>+c.getPropertyValue('--'+k);
 return {gi:Math.round(g('GI')),b:[...Array(n).keys()].map(i=>Object.fromEntries(['X','Y','Z','OA','OB','OC','VX','VY','VZ','SC'].map(k=>[k,g(k+i)])))}},info.length);
const eng=k=>p.evaluate(k=>+getComputedStyle(document.querySelector('.eng')).getPropertyValue('--'+k),k);
const max=(is,fn)=>is.length?Math.max(...is.map(fn)):0;
// a step's animations start again and stopped, at 0, as soon as it is picked: with at() alone a loaded machine was past the
// end of talk-reset (150 ms) by then, the bodies weren't put back, and a square stood in the empty playfield. (getAnimations()
// brings the style up to date, so of two clicks at once both count: the step the page is on already starts again)
await p.evaluate(()=>{for(const r of document.querySelectorAll('.step'))r.addEventListener('change',()=>{
 for(const a of document.getAnimations())if(/^talk-/.test(a.animationName)){a.pause();a.currentTime=0}})});
// the page's sequence: its animations (talk.css's: talk-…), stopped at `ms` of the step's time
const at=ms=>p.evaluate(t=>{for(const a of document.getAnimations())if(/^talk-/.test(a.animationName)){a.pause();a.currentTime=t}},ms);
// … and played from one time to another, the physics keeping up
// (two issued frames a time, or 50 ms)
const STEP=p.pump?2000/FRAMES.fps:50;
const play=async(from,to,each)=>{for(let t=from;t<to;t+=STEP){await at(t);await waitPhys(p,STEP-1);if(each)await each(t,await state())}await at(to)};
const time=k=>p.evaluate(k=>{const v=getComputedStyle(document.getElementById('app')).getPropertyValue(k).trim();return parseFloat(v)*(/ms$/.test(v)?1:1000)},k);
const [DROPPED,FILLS,THROW,PLAY]=[await time('--dropped'),await time('--fill'),await time('--throw'),await time('--play')];
// (in 2D the other step's stay on what content-visibility skips)
const left=()=>p.evaluate(()=>document.getAnimations().filter(a=>/^talk-/.test(a.animationName)&&a.effect.getComputedTiming().progress!==null&&a.effect.target.checkVisibility()).length);
const shown=s=>p.evaluate(s=>[...document.querySelectorAll(s)].filter(e=>e.checkVisibility({visibilityProperty:true})).length,s);
const hands=()=>shown('.gr, #fg0');     // (the mouse's grid; WebKit's slider)
// how far bodies are off their places: along their layer, in height (px), and turned (degrees)
const off=(s,is)=>[max(is,i=>Math.hypot(s.b[i].X-PLACE[i][0],s.b[i].Z-PLACE[i][2])),max(is,i=>Math.abs(s.b[i].Y-PLACE[i][1])),max(is,i=>4*DEG*Math.atan(Math.hypot(s.b[i].OA,s.b[i].OB,s.b[i].OC)))];
const stand=(s,is)=>{const [a,y,t]=off(s,is);return a<36&&y<3&&t<15&&!awake(s,is)};     // (36: a square that slid further is off one of its two)
const said=(s,is)=>{const [a,y,t]=off(s,is);return `at most ${a.toFixed(0)} px along from its place, ${y.toFixed(1)} px in height, turned ${t.toFixed(0)}°, ${awake(s,is)} awake`};
const offPlane=s=>max(SQUARES,i=>Math.max(Math.abs(s.b[i].Z),100*Math.abs(s.b[i].OA),100*Math.abs(s.b[i].OB)));
const awake=(s,is)=>is.filter(i=>s.b[i].SC<SLEEP_K+0.5).length;
// a body's centre on the page (its wrapper's origin, wherever the camera is)
const centre=i=>p.evaluate(i=>{const r=document.getElementById('w'+i).getBoundingClientRect();return [r.x,r.y]},i);
const drag=async(i,dx,dy)=>{const [x,y]=await centre(i);await p.mouse.move(x,y);await p.mouse.down();await waitPhys(p,150);const {gi}=await state();
 for(let k=1;k<=8;k++){await p.mouse.move(x+dx*k/8,y+dy*k/8);await waitPhys(p,60)}
 // (the point it is held by, where the page draws the pin: a square hangs from it, its centre is elsewhere. It arrives when
 // it arrives, out of a pile later than in the open: 4 s of physics at most, then a moment to see that it stays)
 const pin=()=>p.evaluate(()=>{const r=document.querySelector('.pin').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]});
 let c;for(let k=0;k<20;k++){await waitPhys(p,200);c=await pin();if(Math.hypot(c[0]-x-dx,c[1]-y-dy)<8)break}await waitPhys(p,300);c=await pin();
 const s=await state();const now=await centre(i);await p.mouse.up();return {gi,miss:Math.hypot(c[0]-x-dx,c[1]-y-dy),went:Math.hypot(now[0]-x,now[1]-y),s}};
// how far down cubes reach from the view's top (px; negative: all above it)
const reach=async is=>{const top=(await arena(p)).ar.y;const low=await p.evaluate(is=>Math.max(...is.map(i=>Math.max(...[...document.querySelectorAll('#b'+i+' .f')].map(e=>e.getBoundingClientRect().bottom)))),is);return low-top};
const arrow=async k=>{if(FF){await p.mouse.down();await p.mouse.up()}
 if(WK){const [x,y]=await p.evaluate(()=>{const r=document.querySelector(`.steps>[for=${document.querySelector('.step:checked').id}]`).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]});await p.mouse.move(x,y);await p.mouse.down();await p.mouse.up()}
 await p.keyboard.press(k)};
// a step of the page picked (and focused, so the arrow keys change it), from its start
const start=async s=>{await p.evaluate(s=>{const o=document.getElementById(s==='s-2d'?'s-3d':'s-2d'),e=document.getElementById(s);o.click();e.click();e.focus()},s);await at(0);await waitPhys(p,200)};
return {state,eng,at,play,DROPPED,FILLS,THROW,PLAY,left,shown,hands,stand,said,offPlane,centre,drag,reach,arrow,start}};
const FF=process.env.BROWSER==='firefox',WK=/^(webkit|safari)$/.test(process.env.BROWSER||'');

// on a phone: a finger on a body, while the sequence plays and after it, in both steps (touch: src/touch3d.py), beside the rest
const phone=async b=>{const {PHONE,fingers}=require('../../shared/js/touch.js');
 const c=await b.newContext({...PHONE,...(onFrames()&&FRAMES)}),q=await c.newPage();await q.goto(fileUrl(f));const F=fingers(await c.newCDPSession(q)),{at,play,DROPPED,THROW,PLAY}=await tools(q);
 const now=i=>q.evaluate(i=>{const c=getComputedStyle(document.getElementById('LS')),r=document.getElementById('w'+i).getBoundingClientRect();
  return {gi:Math.round(+c.getPropertyValue('--GIr')),z:+c.getPropertyValue('--Z'+i),c:[r.x,r.y]}},i);
 // a finger lands on body i, goes (dx, dy) and is lifted: {what it held, how far the body went}
 const touch=async(i,dx,dy)=>{const a=await now(i);await F.down(0,a.c);await waitPhys(q,150);const {gi}=await now(i);
  for(let k=1;k<=8;k++){await F.to(0,[a.c[0]+dx*k/8,a.c[1]+dy*k/8]);await waitPhys(q,60)}
  await waitPhys(q,600);const c=await now(i);await F.lift(0);await waitPhys(q,150);return {gi,left:(await now(i)).gi,z:c.z,went:Math.hypot(c.c[0]-a.c[0],c.c[1]-a.c[1])}};
 return {q,c,at,play,touch,DROPPED,THROW,PLAY}};
const touch2D=async b=>{const {q,c,at,play,touch,DROPPED}=await phone(b);
 await q.evaluate(()=>{document.getElementById('s-3d').click();document.getElementById('s-2d').click()});
 await at(0);await waitPhys(q,200);await play(150,DROPPED-300);const early=await touch(5,0,-40);
 await at(DROPPED);await waitPhys(q,300);const flat=await touch(5,-50,-40);
 V.ok('2D touch',early.gi===0&&flat.gi===6&&flat.left===0&&flat.went>30&&Math.abs(flat.z)<0.01,
  `while the squares drop a finger holds ${early.gi||'nothing'}; then body ${flat.gi-1}, ${flat.went.toFixed(0)} px from where it was, ${Math.abs(flat.z).toFixed(4)} px off the plane`);await c.close()};
const touch3D=async b=>{const {q,c,at,play,touch,DROPPED,THROW,PLAY}=await phone(b);
 await q.evaluate(()=>{document.getElementById('s-3d').click();document.getElementById('s-2d').click()});await at(0);await waitPhys(q,200);await at(DROPPED);await waitPhys(q,2000);
 await q.evaluate(()=>document.getElementById('s-3d').click());await at(0);await play(0,THROW-300);const mid=await touch(12,0,-30);
 await play(THROW-300,PLAY+600);await waitPhys(q,1500);
 const low=await q.evaluate(n=>[...Array(n).keys()].map(i=>[document.getElementById('w'+i).getBoundingClientRect().y,i]).sort((a,b)=>b[0]-a[0])[0][1],info.length);
 const deep=await touch(low,20,-50);
 V.ok('3D touch',mid.gi===0&&deep.gi===low+1&&deep.left===0&&deep.went>30,`on the camera's way a finger holds ${mid.gi||'nothing'}; then body ${deep.gi-1} (touched: ${low}), ${deep.went.toFixed(0)} px from where it was`);await c.close()};

// a part on a page of its own
const on=fn=>async b=>{const p=await b.newPage({viewport:{width:1000,height:800},...(onFrames()&&FRAMES)});await p.goto(fileUrl(f));await fn(p,await tools(p));if(process.env.V&&p.pump)V.log(`(${p.pump.n} frames, ${(p.pump.t/1000).toFixed(1)} s of page time)`);await p.close()};
// 2D, from its start
const flat=on(async(p,{state,eng,play,DROPPED,left,shown,hands,stand,said,offPlane,drag,reach,arrow,start})=>{
await start('s-2d');await play(150,900);
{const low=await reach(SQUARES);const s=await state();V.ok('empty',low<0&&await shown('.ball .disc, .fill .f')===0&&await hands()===0&&await eng('entered')===0&&CUBES.every(i=>Math.hypot(s.b[i].VX,s.b[i].VY)<0.01),
 `the lowest square ${(-low).toFixed(0)} px above the view, ${await shown('.ball .disc, .fill .f')} other bodies' parts drawn, the pointer ${await hands()?'live':'off'}`)}
{const land=SQUARES.map(()=>null);await play(900,DROPPED,(t,s)=>{for(const i of SQUARES)if(land[i]===null&&Math.abs(s.b[i].Y-PLACE[i][1])<3)land[i]=t});
 V.ok('drops',land.every((t,i)=>t!==null&&(!i||t>land[i-1]+200)),`landed at ${land.map(t=>t===null?'never':(t/1000).toFixed(2)).join(', ')} s`)}
await waitPhys(p,300);
{const s=await state();V.ok('triangle',stand(s,SQUARES)&&await eng('flat')===1&&await shown('.fill .f')===0&&await hands()===1&&!await left(),
  said(s,SQUARES))}
// (the top square: out to the left, up in the air)
{const d=await drag(5,-180,-60);V.ok('2D drag',d.gi===6&&d.miss<12&&d.went>120&&offPlane(d.s)<0.01,
  `body ${d.gi-1} held ${d.miss.toFixed(1)} px from the pointer, ${d.went.toFixed(0)} px from where it was, ${offPlane(d.s).toFixed(4)} px off the plane`)}
await arrow('ArrowRight');
{const now=await p.evaluate(()=>document.querySelector('.step:checked').id);V.ok('keys',now==='s-3d',`a drag${FF?', a click':WK?", a click on the step's button":''}, then the right arrow: ${now}`)}});
// back, and early into 3D
const early=on(async(p,{state,eng,at,play,FILLS,offPlane,reach,start})=>{
await start('s-3d');await play(200,1500);await p.keyboard.press('ArrowLeft');await at(0);await waitPhys(p,200);await play(150,500);
{const low=await reach(SQUARES);V.ok('back',low<0&&await eng('flat')===1&&await eng('entered')===0,`the lowest square ${(-low).toFixed(0)} px above the view`)}
await play(500,1900);const before=await eng('entered');
await p.keyboard.press('ArrowRight');await at(0);await play(0,FILLS-100);
{const s=await state();const out=SQUARES.filter(i=>!(Math.abs(s.b[i].X)<283&&s.b[i].Y<3&&s.b[i].Y>-283));
 V.ok('early',before===2&&offPlane(s)<0.01&&!out.length,`${before} squares in play when the step came; at the fill ${offPlane(s).toFixed(4)} px off the plane; outside the tray: ${out.join(', ')||'none'}`)}});
// from the start and in its time, to the end
const whole=on(async(p,{state,eng,at,play,DROPPED,FILLS,THROW,PLAY,left,shown,hands,stand,said,centre,drag,reach,start})=>{
await start('s-2d');await play(150,DROPPED);await p.keyboard.press('ArrowRight');await at(0);await play(0,FILLS);
{const land=FILL.map(()=>null);let low=-1e9;await play(FILLS,THROW-20,async(t,s)=>{const wait=FILL.filter(i=>s.b[i].VY===0&&land[i-6]===null&&s.b[i].Y<PLACE[i][1]-460);if(wait.length)low=Math.max(low,await reach(wait));
  for(const i of FILL)if(land[i-6]===null&&Math.abs(s.b[i].Y-PLACE[i][1])<3)land[i-6]=t});
 V.ok('fill',await eng('flat')===0&&low<0&&land.every((t,i)=>t!==null&&(!i||t>land[i-1]+200))&&land.at(-1)<THROW-1000,`landed at ${land.map(t=>t===null?'never':(t/1000).toFixed(1)).join(', ')} s; until then ${(-low).toFixed(0)} px above the view or more`)}
{const s=await state();const b0=s.b[BALL];V.ok('pyramid',stand(s,CUBES)&&await shown('.ball .disc')===0&&await hands()===0&&Math.hypot(b0.X+200,b0.Y+150,b0.Z-850)<1,
  `just before the throw ${said(s,CUBES)}; the ball ${await shown('.ball .disc')?'drawn':'not drawn'}, the pointer ${await hands()?'live':'off'}`)}
await play(THROW-20,THROW+250);const flying=await shown('.ball .disc');
await play(THROW+250,PLAY+600);await waitPhys(p,1500);
// (the tray's four posts: their boxes on the page, from their two ends' projections)
{const {proj}=await arena(p);const at=await p.evaluate(()=>['.p1','.p2','.p3','.p4'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.bottom]}));
 const want=[[-280,-180],[280,-180],[-280,180],[280,180]].map(([x,z])=>{const [a,c]=[proj([x,-280,z]),proj([x,0,z])];return [Math.min(a[0],c[0]),a[1],c[1]]});
 const d=Math.max(...at.flatMap((a,k)=>a.map((v,j)=>Math.abs(v-want[k][j]))));const n=await left();
 V.ok('camera',d<1&&!n,`the tray's posts at most ${d.toFixed(2)} px from css-physics's, ${n} animations left`)}
{const s=await state();const out=ALL.filter(i=>{const o=s.b[i];return !(Math.abs(o.X)<283&&Math.abs(o.Z)<183&&o.Y<3&&o.Y>-283)});
 const up=CUBES.filter(i=>s.b[i].Y<-45).length,moved=CUBES.filter(i=>Math.hypot(s.b[i].X-PLACE[i][0],s.b[i].Y-PLACE[i][1],s.b[i].Z-PLACE[i][2])>20).length;
 V.ok('over',flying===1&&s.b[5].Y>-100&&moved>=CUBES.length*0.6&&!out.length,`the ball ${flying?'drawn':'not drawn'} in the air; the top at height ${(-s.b[5].Y).toFixed(0)}, ${moved} of ${CUBES.length} cubes moved over 20 px, ${up} still on others; outside the tray: ${out.join(', ')||'none'}`)}
// (the body nearest the camera that a ray meets first: the lowest on the screen)
{const c=await Promise.all(ALL.map(centre));const i=ALL.reduce((a,k)=>c[k][1]>c[a][1]?k:a,0);const d=await drag(i,60,-120);
 V.ok('3D drag',d.gi===i+1&&d.miss<14&&d.went>80&&await shown('#shake')===1,`body ${i}: GI ${d.gi}, held ${d.miss.toFixed(1)} px from the pointer, ${d.went.toFixed(0)} px from where it was; the buttons ${await shown('#shake')?'there':'missing'}`)}});

// (talkcheck.js page.html [flat,early,whole,touch2D,touch3D]: those parts only; V=1: each one's time)
const PARTS={flat,early,whole,...(/^(firefox|webkit|safari)$/.test(process.env.BROWSER||'')?{}:{touch2D,touch3D})},ONLY=process.argv[3]&&process.argv[3].split(',');
(async()=>{const b=await launch();await V.run(Object.keys(PARTS).filter(n=>!ONLY||ONLY.includes(n)),async n=>{const t0=Date.now();await PARTS[n](b);if(process.env.V)V.log(`(${n}: ${((Date.now()-t0)/1000).toFixed(1)} s)`)},JOBS());
await b.close();V.done()})().catch(V.crash);
