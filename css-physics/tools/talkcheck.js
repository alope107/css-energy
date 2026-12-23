// node tools/talkcheck.js out/talk.html : the talk's page (make talk; src/talk.py, talk.css), pass/fail. PLAIN page (any ROWS).
//   empty      the 2D playfield starts out empty: every square waits above the view, the ball isn't drawn, hands off
//   drops      the squares land one after the other, in their order
//   pyramid    they stand as the pyramid, each in its place, upright, asleep, in the front row's plane; the rows behind (ROWS
//              over 1) aren't drawn, and drawn they would be exactly behind it
//   2D drag    a dragged square follows the pointer (the ray through the 2D camera), in the plane, its copies with it
//   keys       a drag leaves the focus on the step, so the arrow keys still change it (Firefox: a click does. A press
//              that moves isn't a click on a label there)
//   back       the 2D step again: the playfield is empty again
//   early      into 3D with two squares in play: the others drop at once and it is the pyramid all the same
//   before     up to the throw nothing has moved, the ball isn't drawn, hands off
//   camera     it ends exactly where css-physics's is (its projection: lib/physics.js), with no animation left on it
//   over       the ball knocks it over: every pyramid's top is down, and all of it is inside the tray
//   3D drag    then the buttons are there and a dragged body follows the pointer through the 3D camera
// The page's own animations are stopped and moved on in step with physics time (play()), so load makes this slower, not
// weaker (~35 s).
const {launch,fileUrl,bodyInfo,waitPhys,engineOf,arena}=require('./lib/physics');const fs=require('fs');
const V=require('../../shared/js/verdict.js')();const FRONT=6;
const f=process.argv[2];const info=bodyInfo(fs.readFileSync(f,'utf8'));if(!info)throw new Error('no BODYINFO: build with PLAIN=1');
const BALL=info.length-1,SQUARES=[...Array(BALL).keys()],BEHIND=SQUARES.slice(FRONT),ALL=[...SQUARES,BALL];
const PLACE=[[-56,-25],[0,-25],[56,-25],[-28,-75],[28,-75],[0,-125]];        // (talk.py SQUARES)
(async()=>{const b=await launch();const p=await b.newPage({viewport:{width:1000,height:800}});await p.goto(fileUrl(f));
const {SLEEP_K}=await engineOf(p);
// every body's registers, read together
const state=()=>p.evaluate(n=>{const c=getComputedStyle(document.getElementById('LS')),g=k=>+c.getPropertyValue('--'+k);
 return {gi:Math.round(g('GI')),b:[...Array(n).keys()].map(i=>Object.fromEntries(['X','Y','Z','OA','OB','OC','VX','VY','VZ','SC'].map(k=>[k,g(k+i)])))}},info.length);
const eng=k=>p.evaluate(k=>+getComputedStyle(document.querySelector('.eng')).getPropertyValue('--'+k),k);
const max=(is,fn)=>is.length?Math.max(...is.map(fn)):0;
// the page's sequence: its animations (talk.css's: talk-…), stopped at `ms` of the step's time
const at=ms=>p.evaluate(t=>{for(const a of document.getAnimations())if(/^talk-/.test(a.animationName)){a.pause();a.currentTime=t}},ms);
// … and played from one time to another, the physics keeping up
const play=async(from,to,each)=>{for(let t=from;t<to;t+=50){await at(t);await waitPhys(p,50);if(each)each(t,await state())}await at(to)};
const time=k=>p.evaluate(k=>{const v=getComputedStyle(document.getElementById('app')).getPropertyValue(k).trim();return parseFloat(v)*(/ms$/.test(v)?1:1000)},k);
const [DROPPED,THROW,PLAY]=[await time('--dropped'),await time('--throw'),await time('--play')];
const left=()=>p.evaluate(()=>document.getAnimations().filter(a=>/^talk-/.test(a.animationName)&&a.effect.getComputedTiming().progress!==null).length);
const shown=s=>p.evaluate(s=>[...document.querySelectorAll(s)].filter(e=>e.checkVisibility({visibilityProperty:true})).length,s);
const hands=()=>shown('.gr');
// where the squares are off their places (px; the turn's part across a square), and the rows off the front one
const z0=(await state()).b.map(o=>o.Z);
const off=s=>max(SQUARES,i=>{const o=s.b[i],[x,y]=PLACE[i%FRONT];return Math.max(Math.hypot(o.X-x,o.Y-y,o.Z-z0[i]),100*Math.hypot(o.OA,o.OB,o.OC))});
const offPlane=s=>max(SQUARES,i=>Math.max(Math.abs(s.b[i].Z-z0[i]),100*Math.abs(s.b[i].OA),100*Math.abs(s.b[i].OB)));
const offFront=s=>max(BEHIND,i=>Math.hypot(s.b[i].X-s.b[i%FRONT].X,s.b[i].Y-s.b[i%FRONT].Y));
const speed=s=>max(SQUARES,i=>Math.hypot(s.b[i].VX,s.b[i].VY,s.b[i].VZ));
// (a copy is a step behind the front row: allow what the fastest body does in two)
const lag=s=>0.1+speed(s)/30;
// a body's centre on the page (its wrapper's origin, wherever the camera is)
const centre=i=>p.evaluate(i=>{const r=document.getElementById('w'+i).getBoundingClientRect();return [r.x,r.y]},i);
const drag=async(i,dx,dy)=>{const [x,y]=await centre(i);await p.mouse.move(x,y);await p.mouse.down();await waitPhys(p,150);const {gi}=await state();
 for(let k=1;k<=8;k++){await p.mouse.move(x+dx*k/8,y+dy*k/8);await waitPhys(p,60)}
 // (the point it is held by, where the page draws the pin: a square hangs from it, its centre is elsewhere. It arrives when
 // it arrives, out of a pile later than in the open: 4 s of physics at most, then a moment to see that it stays)
 const pin=()=>p.evaluate(()=>{const r=document.querySelector('.pin').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]});
 let c;for(let k=0;k<20;k++){await waitPhys(p,200);c=await pin();if(Math.hypot(c[0]-x-dx,c[1]-y-dy)<8)break}await waitPhys(p,300);c=await pin();
 const s=await state();const now=await centre(i);await p.mouse.up();return {gi,miss:Math.hypot(c[0]-x-dx,c[1]-y-dy),went:Math.hypot(now[0]-x,now[1]-y),s}};
// the playfield is empty: every square's lower edge above the view's top
const empty=async()=>{const top=(await arena(p)).ar.y;const low=await p.evaluate(n=>Math.max(...[...Array(n).keys()].map(i=>Math.max(...[...document.querySelectorAll('#b'+i+' .f')].map(e=>e.getBoundingClientRect().bottom)))),FRONT);return low-top};
const FF=process.env.BROWSER==='firefox';
const arrow=async k=>{if(FF){await p.mouse.down();await p.mouse.up()}await p.keyboard.press(k)};

// 2D, from its start
await p.evaluate(()=>{document.getElementById('s-3d').click();document.getElementById('s-2d').click()});
await at(0);await waitPhys(p,200);await play(150,900);
{const low=await empty();const s=await state();V.ok('empty',low<0&&await shown('.ball .disc')===0&&await hands()===0&&await eng('entered')===0&&s.b.every(o=>Math.hypot(o.VX,o.VY)<0.01||o===s.b[BALL]),
 `the lowest square ${(-low).toFixed(0)} px above the view, the ball ${await shown('.ball .disc')?'drawn':'not drawn'}, the pointer ${await hands()?'live':'off'}`)}
{const land=Array(FRONT).fill(null);await play(900,DROPPED,(t,s)=>{for(let i=0;i<FRONT;i++)if(land[i]===null&&Math.abs(s.b[i].Y-PLACE[i][1])<3)land[i]=t});
 V.ok('drops',land.every((t,i)=>t!==null&&(!i||t>land[i-1]+200)),`landed at ${land.map(t=>t===null?'never':(t/1000).toFixed(2)).join(', ')} s`)}
await waitPhys(p,300);
{const s=await state();const r=await p.evaluate(([n,F])=>{const e=i=>document.getElementById('w'+i);let vis=0,off=0;
  for(let i=F;i<n;i++){vis+=getComputedStyle(e(i)).visibility!=='hidden';const a=e(i).getBoundingClientRect(),c=e(i%F).getBoundingClientRect();off=Math.max(off,Math.hypot(a.x-c.x,a.y-c.y))}return {vis,off}},[BALL,FRONT]);
 const awake=SQUARES.filter(i=>s.b[i].SC<SLEEP_K+0.5).length;
 V.ok('pyramid',off(s)<1&&!awake&&await eng('flat')===1&&r.vis===0&&r.off<0.5&&await hands()===1&&!await left(),
  `at most ${off(s).toFixed(2)} px off its place, ${awake} awake${BEHIND.length?`; ${r.vis} of the ${BEHIND.length} behind drawn, at most ${r.off.toFixed(2)} px on the screen from the ones in front`:''}`)}
// (the top square: out to the left, up in the air)
{const d=await drag(5,-180,-60);V.ok('2D drag',d.gi===6&&d.miss<12&&d.went>120&&offPlane(d.s)<0.01&&offFront(d.s)<lag(d.s),
  `body ${d.gi-1} held ${d.miss.toFixed(1)} px from the pointer, ${d.went.toFixed(0)} px from where it was, ${offPlane(d.s).toFixed(4)} px off the plane`)}
await arrow('ArrowRight');
{const now=await p.evaluate(()=>document.querySelector('.step:checked').id);V.ok('keys',now==='s-3d',`a drag${FF?', a click':''}, then the right arrow: ${now}`);if(now!=='s-3d')throw new Error('no transition to check')}

// back, and early into 3D
await p.keyboard.press('ArrowLeft');await at(0);await waitPhys(p,200);await play(150,500);
{const low=await empty();V.ok('back',low<0&&await eng('flat')===1&&await eng('entered')===0,`the lowest square ${(-low).toFixed(0)} px above the view`)}
await play(500,1900);const before=await eng('entered');
await p.keyboard.press('ArrowRight');await at(0);await play(0,THROW-20);
{const s=await state();V.ok('early',before===2&&off(s)<1,`${before} squares in play when the step came; just before the throw at most ${off(s).toFixed(2)} px off the pyramid`);
 const b0=s.b[BALL];V.ok('before',await eng('flat')===0&&await shown('.ball .disc')===0&&await hands()===0&&await shown('.behind')===BEHIND.length&&Math.hypot(b0.X-(-180),b0.Y-(-150),b0.Z-850)<1,
  `the ball ${await shown('.ball .disc')?'drawn':'not drawn'}, at ${[b0.X,b0.Y,b0.Z].map(v=>v.toFixed(0))}; the pointer ${await hands()?'live':'off'}`)}
await play(THROW-20,THROW+250);const flying=await shown('.ball .disc');
await play(THROW+250,PLAY+600);await waitPhys(p,1500);
// (the tray's four posts: their boxes on the page, from their two ends' projections)
{const {proj}=await arena(p);const at=await p.evaluate(()=>['.p1','.p2','.p3','.p4'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.bottom]}));
 const want=[[-280,-180],[280,-180],[-280,180],[280,180]].map(([x,z])=>{const [a,c]=[proj([x,-280,z]),proj([x,0,z])];return [Math.min(a[0],c[0]),a[1],c[1]]});
 const d=Math.max(...at.flatMap((a,k)=>a.map((v,j)=>Math.abs(v-want[k][j]))));const n=await left();
 V.ok('camera',d<1&&!n,`the tray's posts at most ${d.toFixed(2)} px from css-physics's, ${n} animations left`)}
{const s=await state();const out=ALL.filter(i=>{const o=s.b[i];return !(Math.abs(o.X)<283&&Math.abs(o.Z)<183&&o.Y<3&&o.Y>-283)});
 const tops=SQUARES.filter(i=>i%FRONT===5),down=tops.filter(i=>s.b[i].Y>-100).length;
 const moved=SQUARES.filter(i=>Math.hypot(s.b[i].X-PLACE[i%FRONT][0],s.b[i].Y-PLACE[i%FRONT][1],s.b[i].Z-z0[i])>20).length;
 V.ok('over',flying===1&&down===tops.length&&moved>=SQUARES.length*2/3&&!out.length,`the ball ${flying?'drawn':'not drawn'} in the air; ${down} of ${tops.length} tops down, ${moved} of ${SQUARES.length} squares moved over 20 px; outside the tray: ${out.join(', ')||'none'}`)}
// (the body nearest the camera that a ray meets first: the lowest on the screen)
{const c=await Promise.all(ALL.map(centre));const i=ALL.reduce((a,k)=>c[k][1]>c[a][1]?k:a,0);const d=await drag(i,60,-120);
 V.ok('3D drag',d.gi===i+1&&d.miss<14&&d.went>80&&await shown('#shake')===1,`body ${i}: GI ${d.gi}, held ${d.miss.toFixed(1)} px from the pointer, ${d.went.toFixed(0)} px from where it was; the buttons ${await shown('#shake')?'there':'missing'}`)}
await b.close();V.done()})().catch(V.crash);
