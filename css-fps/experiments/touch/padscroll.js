// node padscroll.js: padscroll.html (the pads inside a scroller): does a drag on a pad scroll it (a gesture CSS can
// see), for a horizontal-first and a vertical-first drag, one finger and two; do the pads still read?
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();
for(const [name,paths] of [['A horizontal-first',[[0.3,0.5,0.03,0.003]]],['A vertical-first',[[0.5,0.7,0.003,-0.03]]],
  ['A horizontal + B vertical at once',[[0.3,0.5,0.03,0],[0.5,0.7,0,-0.03]]]]){
 const ctx=await b.newContext(VIEW);const p=await ctx.newPage();await p.goto('file://'+__dirname+'/padscroll.html');await p.waitForTimeout(300);const c=await ctx.newCDPSession(p);
 const st=()=>p.evaluate(()=>{const S=document.getElementById('S'),s=getComputedStyle(document.body);return [S.scrollLeft-innerWidth,S.scrollTop-innerHeight,...['xa','ya','xb','yb'].map(n=>(+s.getPropertyValue('--'+n)).toFixed(2))].join(' ')});
 const r=async s=>p.evaluate(s=>{const q=document.querySelector(s).getBoundingClientRect();return [q.left,q.top]},s);
 const o=[await r('#pA'),await r('#pB')];const pts={};
 const send=type=>c.send('Input.dispatchTouchEvent',{type,touchPoints:Object.entries(pts).map(([id,[x,y]])=>({x,y,id:+id}))});
 console.log(name,'| pads at',JSON.stringify(o),'| start',await st());
 paths.forEach(([u,v],i)=>pts[i]=[o[i][0]+u*200,o[i][1]+v*200]);await send('touchStart');await p.waitForTimeout(100);
 for(let k=1;k<=12;k++){paths.forEach(([u,v,du,dv],i)=>pts[i]=[o[i][0]+(u+du*k)*200,o[i][1]+(v+dv*k)*200]);await send('touchMove');await p.waitForTimeout(16)}
 await p.waitForTimeout(100);console.log('   held:',await st());
 for(const k in pts)delete pts[k];await send('touchEnd');await p.waitForTimeout(500);console.log('   after lift:',await st());await ctx.close()}
await b.close()})();
