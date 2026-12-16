// node experiments/orient/settle.js page.html [maxPhysMs=25000] : run a page's first scene until every body has slept
// for 1 s (or maxPhysMs of physics time) and print one JSON line:
//   asleepAt  physics ms when the whole scene last fell asleep (null: never)
//   wakes     sleep -> awake transitions (no input is given: each is a neighbour's motion or the body's own drift)
//   rest      per body, its travel in the 1 s before it last fell asleep: [px, rad] (creep / jitter at rest)
//   pen       the deepest floor penetration once asleep (px), stop: asleep | time | wall
// Run from css-physics/. Interleave encodings; physics time is counted in the page (lib/physics.js).
const {launch,open,bodyInfo}=require('../../tools/lib/physics');
const fs=require('fs');
(async()=>{const page=process.argv[2],T=+(process.argv[3]||25000);const info=bodyInfo(fs.readFileSync(page,'utf8'));
const b=await launch();const p=await open(b,page,{viewport:{width:1000,height:800}});
const R=await p.evaluate(([info,T,cap])=>new Promise(res=>{const ls=document.getElementById('LS'),N=info.length;
 const t0=performance.now();let last=t0,phys=0,asleepSince=null,wakes=0,pen=-1e9;const hist=info.map(()=>[]);const prev=[];const restAt=[];
 // the registers' encoding (the page's <!--ORIENT--> comment; src/solver/orient.py's decode)
 let ORI='quat';for(const c of document.body.childNodes)if(c.nodeType===8&&/^ORIENT /.test(c.data))ORI=c.data.slice(7).trim();
 const OF=ORI==='quat'?['QX','QY','QZ']:['OA','OB','OC'];
 const quatOf=(a,b,c)=>{if(ORI==='quat')return[Math.sqrt(Math.max(0,1-a*a-b*b-c*c)),a,b,c];
  if(ORI==='euler'){const h=t=>[Math.cos(t/2),Math.sin(t/2)],[ca,sa]=h(a),[cb,sb]=h(b),[cc,sc]=h(c);
   return[cc*cb*ca+sc*sb*sa,cc*cb*sa-sc*sb*ca,cc*sb*ca+sc*cb*sa,sc*cb*ca-cc*sb*sa]}
  if(ORI==='rotvec'){const t=Math.hypot(a,b,c),k=Math.sin(t/2)/Math.max(t,1e-9);return[Math.cos(t/2),a*k,b*k,c*k]}
  const s=a*a+b*b+c*c;return[(1-s)/(1+s),2*a/(1+s),2*b/(1+s),2*c/(1+s)]};
 const read=()=>{const st=getComputedStyle(ls);const g=k=>parseFloat(st.getPropertyValue('--'+k));
  return info.map((bi,i)=>{const q=quatOf(...OF.map(k=>g(k+i)));const o={x:g('X'+i),y:g('Y'+i),z:g('Z'+i),q,sc:g('SC'+i)};
   if(bi.k==='sph')o.ext=bi.r;else{const [w,x,y,z]=q;const l=Math.hypot(...q);const ay=[2*(x*y+w*z)/l/l,1-2*(x*x+z*z)/l/l,2*(y*z-w*x)/l/l];
    o.ext=ay.reduce((a,v,j)=>a+Math.abs(v)*bi.h[j],0)}o.asleep=o.sc>45;return o})};
 const ang=(a,b)=>{const la=Math.hypot(...a),lb=Math.hypot(...b);const d=Math.abs(a.reduce((s,v,j)=>s+v*b[j],0))/la/lb;return 2*Math.acos(Math.min(1,d))};
 function f(){const now=performance.now();phys+=Math.min(now-last,cap);last=now;const B=read();
  B.forEach((o,i)=>{if(prev[i]&&prev[i].asleep&&!o.asleep)wakes++;if(prev[i]&&!prev[i].asleep&&o.asleep){
    // its travel over the last 1 s of physics time before falling asleep
    const h=hist[i];let px=0,ra=0;for(let k=h.length-1;k>0&&h[k][0]>phys-1000;k--){px+=Math.hypot(h[k][1]-h[k-1][1],h[k][2]-h[k-1][2],h[k][3]-h[k-1][3]);ra+=ang(h[k][4],h[k-1][4])}
    restAt[i]=[+px.toFixed(3),+ra.toFixed(5)]}
   if(!o.asleep){hist[i].push([phys,o.x,o.y,o.z,o.q,o.sc]);if(hist[i].length>400)hist[i].shift()}else pen=Math.max(pen,o.y+o.ext);prev[i]=o});
  const all=B.every(o=>o.asleep);asleepSince=all?(asleepSince??phys):null;
  const stop=all&&phys-asleepSince>=1000?'asleep':phys>=T?'time':now-t0>8*T?'wall':null;
  if(!stop)return requestAnimationFrame(f);
  res({asleepAt:asleepSince===null?null:Math.round(asleepSince),wakes,rest:restAt,pen:+pen.toFixed(2),stop,phys:Math.round(phys),wall:Math.round(now-t0),
   awake:B.map((o,i)=>o.asleep?null:i).filter(x=>x!==null),
   // per body still awake: its travel (px) and turn (rad) over the last 1 s, the highest sleep count it reached there,
   // its kind and |qw| (where the quaternion encoding is worst)
   diag:B.map((o,i)=>{if(o.asleep)return null;const h=hist[i];let px=0,ra=0,sc=0;
    for(let k=h.length-1;k>0&&h[k][0]>phys-1000;k--){px+=Math.hypot(h[k][1]-h[k-1][1],h[k][2]-h[k-1][2],h[k][3]-h[k-1][3]);ra+=ang(h[k][4],h[k-1][4]);sc=Math.max(sc,h[k][5])}
    return {i,k:info[i].k,px:+px.toFixed(2),rad:+ra.toFixed(4),scMax:sc,qw:+Math.abs(o.q[0]).toFixed(4),y:+o.y.toFixed(1)}}).filter(Boolean)})}
 requestAnimationFrame(f)}),[info,T,(1000/90)*2]);
console.log(JSON.stringify({page,...R}));await b.close()})();
