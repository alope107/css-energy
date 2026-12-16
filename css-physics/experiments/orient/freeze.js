// node experiments/orient/freeze.js src.html ms tgt-<enc>.html… : freeze3.js across orientation encodings. Snapshots the
// registers of src (a quat page) at ms and bakes them into each target, whose name ends in -quat, -euler[L], -rotvec[L]
// or -mrp[L] (src/orient.py): the orientation registers are converted, so every target holds the same physical state.
// Writes <dir>/frozen_<name>. PLAIN single-file pages only (as freeze3.js).
const {launch,open,vars,registerNames,bakeRegisters}=require('../../tools/lib/physics');const fs=require('fs'),path=require('path');
const enc={
 euler:([w,x,y,z])=>{const m21=2*(w*x+y*z),m22=w*w-x*x-y*y+z*z;return [Math.atan2(m21,m22),Math.atan2(2*(w*y-x*z),Math.hypot(m21,m22)),Math.atan2(2*(w*z+x*y),w*w+x*x-y*y-z*z)]},
 rotvec:([w,x,y,z])=>{const s=Math.hypot(x,y,z),k=2*Math.atan2(s,w)/Math.max(s,1e-9);return [x*k,y*k,z*k]},
 mrp:([w,x,y,z])=>[x/(1+w),y/(1+w),z/(1+w)]};
(async()=>{const [src,ms,...tgts]=process.argv.slice(2);const names=registerNames(fs.readFileSync(src,'utf8'));
const b=await launch();const p=await open(b,src,{viewport:{width:1000,height:900}});await p.waitForTimeout(+ms);
const vals=await vars(p,'#LS',names);await b.close();const V=Object.fromEntries(names.map((n,i)=>[n,+vals[i]]));
for(const t of tgts){const kind=path.basename(t,'.html').match(/-(quat|euler|rotvec|mrp)L?$/)[1];const s0=fs.readFileSync(t,'utf8');
 const tn=registerNames(s0);const tv=tn.map(n=>{if(n in V)return V[n];const m=n.match(/^O([ABC])(\d+)$/);if(!m)throw new Error('no value for '+n);
  const i=m[2],q=[V['QX'+i],V['QY'+i],V['QZ'+i]];const w=Math.sqrt(Math.max(0,1-q.reduce((a,c)=>a+c*c,0)));return enc[kind]([w,...q])['ABC'.indexOf(m[1])]});
 fs.writeFileSync(path.join(path.dirname(t),'frozen_'+path.basename(t)),bakeRegisters(s0,tn,tv.map(String)))}
const sc=names.filter(n=>/^SC\d+$/.test(n));console.log('froze',names.length,'registers at',ms,'ms; awake',sc.filter(n=>V[n]<=45).length,'of',sc.length)})();
