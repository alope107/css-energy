// node tools/floatcheck.js [--load] page.html [page2.html …] : regression test for bodies asleep in mid-air
// For each PLAIN page: selects every scene in turn with a real press on its label, the page's own scene last (its start
// states are the ones the others' override), then checks on every frame from 0.3 s to MS (1500) ms of physics time after
// the press (lib/physics.js frameLoop) whether any ASLEEP body (sleep counter > SLEEP_K) is unsupported: its lowest point is more than TOL px
// above the floor and its bounding sphere doesn't reach another body's. A sleeping body is frozen, so one that
// starts asleep in the air hangs there until something hits it: it shows at once (smoke.js watches whole runs). That bug has come back more than once (scene start
// states leaking between scenes; upper layers starting asleep). --load also checks each page's scene as loaded,
// which smoke.js does on every frame of its runs (smoke.sh runs this without it).
// Exit 1 on a failure, 2 if the harness breaks.
const {launch,open,bodyInfo,frameLoop,onFrames,JOBS}=require('./lib/physics');onFrames();const fs=require('fs');
const V=require('../../shared/js/verdict.js')();
const TOL=+(process.env.TOL||2),MS=+(process.env.MS||1500);
const args=process.argv.slice(2),LOAD=args.includes('--load');
(async()=>{const b=await launch();
await V.run(args.filter(a=>a!=='--load'),async f=>{
const src=fs.readFileSync(f,'utf8');const info=bodyInfo(src);if(!info)throw new Error(`${f}: no BODYINFO: build with COUNTS=<n> PLAIN=1`);
const scenes=[...src.matchAll(/id="lb-([a-z]+)"/g)].map(x=>x[1]);
const own=(src.match(/id="sc-([a-z]+)"[^>]*\bchecked/)||[])[1];if(!scenes.includes(own))throw new Error(`${f}: which scene it starts in?`);
const runs=[...(LOAD?[[own,false]]:[]),...scenes.filter(s=>s!==own).map(s=>[s,true]),[own,true]];
const p=await open(b,f,{viewport:{width:1000,height:900}});
for(const [sc,click] of runs){
 // a real press: the label's :active must last through a style pass, or the scene radio flips without the reset
 if(click){await p.waitForTimeout(300);const lb=await p.locator(`#lb-${sc}`).boundingBox();await p.mouse.move(lb.x+lb.width/2,lb.y+lb.height/2);
  await p.mouse.down();await p.waitForTimeout(150);await p.mouse.up()}
 const r=await frameLoop(p,{ms:MS,info,float:{from:300,tol:TOL},sleep:1000,min:1300});
 const bad=[...new Set(r.float.bad.map(([t,i,g])=>`t=${t}ms body ${i} asleep ${g}px above the floor, touching nothing`))];
 V.ok(`${f} ${sc}${click?' (selected)':' (on load)'}`,r.float.frames>0&&!bad.length,bad.length?bad.slice(0,6).join('; '):
  `no body asleep in mid-air in ${r.float.frames} frames, ${(r.phys/1000).toFixed(1)} s of physics${r.stop==='asleep'?' (every body asleep)':''}`)}
await p.close()},JOBS());
await b.close();V.done()})().catch(V.crash);
