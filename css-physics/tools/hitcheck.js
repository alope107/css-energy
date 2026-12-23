// node tools/hitcheck.js page.html : a body asleep takes a hit as an awake one does (exit 1 on failure, 2 if the harness breaks)
// PLAIN single-engine page. A sleeping body is immovable and wakes only for the next step, so it has to be woken before
// the hit (solver/broadphase.py): else the thrown body bounces off it as if off a wall and it wakes with no speed.
// One body rests on the floor, another is thrown at it along x: a ball at a ball, a ball at a box, a box at a ball, from
// slow to fast and from several distances, since where in a step they meet decides how the hit goes. Each is run with
// the target asleep and awake, and its top speed must be the same. One step at a time from set states (lib/stepper.js):
// not real time, so load changes nothing.
const {launch,fileUrl,bodyInfo,engineOf}=require('./lib/physics');const {stepper}=require('./lib/stepper');const fs=require('fs');
const V=require('../../shared/js/verdict.js')();
const SPEEDS=[100,400,900,1800,3000];    // px/s (settings.py FAST: a slower body wakes what it touches a step late)
const GAPS=[1.05,1.3,1.6,1.9];           // steps before they meet: more than one, as after any throw
const STEPS=14,SAME=0.02,LEFT=-150;      // (steps run; the top speeds' relative difference allowed; the target's x)
const f=process.argv[2];const src=fs.readFileSync(f,'utf8');const info=bodyInfo(src);if(!info)throw new Error('no BODYINFO: build with COUNTS=<n> PLAIN=1');
const high=i=>info[i].r||info[i].h[1],wide=i=>info[i].r||info[i].h[0];
(async()=>{const b=await launch();const p=await b.newPage({viewport:{width:900,height:700}});await p.goto(fileUrl(f));
const {SLEEP_K,RATE}=await engineOf(p);const S=await stepper(p,src);
const balls=info.map((_,i)=>i).filter(i=>info[i].r),box=info.findIndex(b=>!b.r);
// a body on the floor, upright; the others wait asleep, far outside the tray
const at=(i,x,vx,count)=>({...Object.fromEntries(['Y','VY','VZ','WX','WY','WZ','OA','OB','OC'].map(k=>[k+i,0])),
 ['X'+i]:x,['Y'+i]:-high(i),['Z'+i]:0,['VX'+i]:vx,['SC'+i]:count});
const away=Object.assign({},...info.map((_,i)=>({...at(i,-3000-200*i,0,SLEEP_K+1)})));
const top=async(thrown,target,v,gap,count)=>{
 const touch=info[thrown].r&&info[target].r?2*Math.sqrt(high(thrown)*high(target)):wide(thrown)+wide(target);
 const {rows}=await S.run({...away,...at(target,LEFT,0,count),...at(thrown,LEFT-touch-gap*v/RATE,v,0)},STEPS,['VX','VY','VZ'].map(k=>k+target));
 return Math.max(...rows.map(r=>Math.hypot(...r)))};
for(const [name,thrown,target] of [['ball at ball',balls[0],balls[1]],['ball at box',balls[0],box],['box at ball',box,balls[1]]]){
 let worst={off:-1},n=0,through=0;
 for(const v of SPEEDS)for(const gap of GAPS){const asleep=await top(thrown,target,v,gap,SLEEP_K+1),awake=await top(thrown,target,v,gap,0);
  // (over a body's size a step, one can land centred in the other and leave on its far side: no hit to compare)
  if(v>=3000&&awake<v/20){through++;continue}
  if(awake<v/20)throw new Error(`${name}: thrown at ${v} px/s, it never hit`);
  n++;const off=Math.abs(asleep-awake)/awake;if(off>worst.off)worst={off,v,gap,asleep,awake}}
 V.ok(name,worst.off<=SAME,`${n} throws${through?` (${through} more went right through)`:''}; worst: at ${worst.v} px/s from ${worst.gap} steps away the target reached ${worst.asleep.toFixed(0)} px/s asleep, ${worst.awake.toFixed(0)} awake`)}
await b.close();V.done()})().catch(V.crash);
