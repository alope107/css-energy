// node tools/posecheck.js page.html [ms] : does what's drawn follow each body's pose, frame by frame? (exit 1 if not)
// Any built page, PLAIN or published (the bodies are the .bw wrappers it finds). On every frame for ms of physics time
// (default 6000; the probe is lib/physics.js frameLoop's, which smoke.js --pose runs on the rain scene in smoke.sh)
// compares, for every body, the values the pose animation writes on its wrapper (.bw, #w<i>) with the copies its
// drawing reads further down:
//   rotation  .bw's --Ri --Rj --Rk against .bd's (the matrix3d is built from them)
//   shadow    .bw's --Ry against .sh's (the shadow's height, size and fade)
//   faces     .bd's face colours --k0…--k5 against each face's (boxes, .bx)
// and counts the body-frames in which a copy is off (1e-3; colours by their channels) while the body moves.
// Chrome and Firefox pass the values down with an explicit `inherit`; Safari 26 didn't re-apply it when the parent's
// value changed (ARCHITECTURE.md §7): bodies slid without turning and snapped when something else restyled them.
// BROWSER=webkit|safari|firefox as for the other evaluate-based tools. Exit 2 if the harness breaks.
const {launch,open,frameLoop}=require('./lib/physics');
const V=require('../../shared/js/verdict.js')();
(async()=>{const f=process.argv[2];const T=+(process.argv[3]||6000);
const b=await launch();const p=await open(b,f,{viewport:{width:1000,height:760}});
const n=await p.evaluate(()=>document.querySelectorAll('.bw').length);
if(!n)throw new Error(`${f}: no body wrappers (.bw)`);
const r=(await frameLoop(p,{ms:T,pose:T})).pose;
await b.close();
// (and a run that checked nothing fails too: too few frames (a hidden window draws one every few seconds) or no body
// moving (the engine didn't run))
const idle=r.frames<T/1000*10||!r.kinds.rotation[0];
for(const [k,[m,off,worst]] of Object.entries(r.kinds))
 V.ok(`pose ${k}`,!idle&&off<=Math.max(2,m*0.01),`${off}/${m} moving body-frames with the drawn copy off (worst ${worst.toPrecision(2)}) in ${r.frames} frames`+
  (idle?': too few frames or none moving, nothing checked':''));
if(V.failed)for(const e of r.ex)console.log('  '+e);
V.done()})().catch(V.crash);
