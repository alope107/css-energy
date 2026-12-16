// node experiments/sleep/rewake.js page.html [maxPhysMs=25000] : how good the sleep was. Runs a PLAIN page's first
// scene with no input until every body has slept for 1 s (or maxPhysMs of physics time), then reloads it from that
// state with every body awake and at rest (a copy beside it whose start values are the snapshot, velocities 0, sleep
// counters 0) and runs it again until all sleep. A body that slept at rest hardly moves the second time; one frozen
// mid-motion (tipping, sliding) carries on. Prints one JSON line:
//   settle     the first run: asleepAt (physics ms, null: never), wakes, awake (bodies never asleep)
//   again      the second run: the same
//   moved      per body, its travel from the snapshot to the end of the second run: [px, rad]
//   worst      the largest px and rad, and how many bodies moved more than 2 px or 0.05 rad
// Run from css-physics/. The page's encoding comes from its <!--ORIENT--> comment (src/solver/orient.py).
const {launch,open,bodyInfo}=require('../../tools/lib/physics');
const fs=require('fs'),path=require('path');

// in the page: run until all asleep for 1 s (or T ms of physics time); returns the run and each body's state
const run=([info,T,cap,K])=>new Promise(res=>{const ls=document.getElementById('LS'),N=info.length;
 let ORI='quat';for(const c of document.body.childNodes)if(c.nodeType===8&&/^ORIENT /.test(c.data))ORI=c.data.slice(7).trim();
 const OF=ORI==='quat'?['QX','QY','QZ']:['OA','OB','OC'];
 const t0=performance.now();let last=t0,phys=0,since=null,wakes=0,prev=null;
 const read=()=>{const st=getComputedStyle(ls);const g=k=>parseFloat(st.getPropertyValue('--'+k));
  return info.map((bi,i)=>({x:g('X'+i),y:g('Y'+i),z:g('Z'+i),o:OF.map(k=>g(k+i)),sc:g('SC'+i)}))};
 function f(){const now=performance.now();phys+=Math.min(now-last,cap);last=now;const B=read();const asleep=B.map(o=>o.sc>K+0.5);
  if(prev)asleep.forEach((a,i)=>{if(prev[i]&&!a)wakes++});prev=asleep;
  since=asleep.every(Boolean)?(since??phys):null;
  const stop=since!==null&&phys-since>=1000?'asleep':phys>=T?'time':now-t0>8*T?'wall':null;
  if(!stop)return requestAnimationFrame(f);
  res({ORI,run:{asleepAt:since===null?null:Math.round(since),wakes,stop,awake:asleep.map((a,i)=>a?null:i).filter(x=>x!==null)},B})}
 requestAnimationFrame(f)});

// src/solver/orient.py's decode and encode, for the quaternion fields every encoding's scenes declare too
const decode=(ORI,[a,b,c])=>{if(ORI==='quat')return[Math.sqrt(Math.max(0,1-a*a-b*b-c*c)),a,b,c];
 if(ORI==='euler'){const h=t=>[Math.cos(t/2),Math.sin(t/2)],[ca,sa]=h(a),[cb,sb]=h(b),[cc,sc]=h(c);
  return[cc*cb*ca+sc*sb*sa,cc*cb*sa-sc*sb*ca,cc*sb*ca+sc*cb*sa,sc*cb*ca-cc*sb*sa]}
 if(ORI==='rotvec'){const t=Math.hypot(a,b,c),k=Math.sin(t/2)/Math.max(t,1e-9);return[Math.cos(t/2),a*k,b*k,c*k]}
 const s=a*a+b*b+c*c;return[(1-s)/(1+s),2*a/(1+s),2*b/(1+s),2*c/(1+s)]};
const angle=(p,q)=>2*Math.acos(Math.min(1,Math.abs(p.reduce((s,v,j)=>s+v*q[j],0))));

(async()=>{const page=process.argv[2],T=+(process.argv[3]||25000);const html=fs.readFileSync(page,'utf8');const info=bodyInfo(html);
 // the sleep count that means asleep: K + 1 (SLEEP_K, from the writeback's min(K, SC + 1))
 const K=+(html.match(/min\((\d+), var\(--SC0\) \+ 1\)/)||[0,45])[1];
 const cap=(1000/90)*2,b=await launch();
 const go=async src=>{const p=await open(b,src,{viewport:{width:1000,height:800}});const r=await p.evaluate(run,[info,T,cap,K]);await p.close();return r};
 const A=await go(page);
 // the copy: every start value of every scene rule set to the snapshot, at rest and awake
 const OFL=A.ORI==='quat'?['qx','qy','qz']:['oa','ob','oc'];
 let h2=html;const set=(k,v)=>{h2=h2.replace(new RegExp(`--${k}:[^;}]*`,'g'),`--${k}:${+v.toFixed(6)}`)};
 A.B.forEach((o,i)=>{set('ix'+i,o.x);set('iy'+i,o.y);set('iz'+i,o.z);OFL.forEach((fl,j)=>set(`i${fl}${i}`,o.o[j]));
  {const q=decode(A.ORI,o.o),c=q[0]<0?-1:1;['qw','qx','qy','qz'].forEach((fl,j)=>set(`i${fl}${i}`,c*q[j]))}
  for(const v of ['vx','vy','vz','wx','wy','wz'])set(`i${v}${i}`,0);set('isc'+i,0)});
 const tmp=path.join(path.dirname(page),`_rewake${process.pid}.html`);fs.writeFileSync(tmp,h2);
 let B2;try{B2=await go(tmp)}finally{fs.unlinkSync(tmp)}
 await b.close();
 const moved=A.B.map((o,i)=>{const e=B2.B[i];return[+Math.hypot(e.x-o.x,e.y-o.y,e.z-o.z).toFixed(2),+angle(decode(A.ORI,o.o),decode(A.ORI,e.o)).toFixed(4)]});
 const px=Math.max(...moved.map(m=>m[0])),rad=Math.max(...moved.map(m=>m[1]));
 console.log(JSON.stringify({page,K,settle:A.run,again:B2.run,worst:{px,rad,n:moved.filter(m=>m[0]>2||m[1]>0.05).length},moved}))})();
