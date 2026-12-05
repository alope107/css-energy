// node flip.js: two sliders whose rotation flips 0/90deg every frame (script, in the harness page); two fingers move
// along known paths: does each slider's value alternate between its finger's x and y?
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
(async()=>{const b=await B.launch();const ctx=await b.newContext(VIEW);const p=await ctx.newPage();
await p.goto('file://'+__dirname+'/'+(process.argv[2]||'flip.html'));await p.waitForTimeout(300);const c=await ctx.newCDPSession(p);
await p.evaluate(()=>{window.LOG=[];(function f(){LOG.push([N,document.body.classList.contains('r')?'r':'-',A.value,B.value]);requestAnimationFrame(f)})()});
const ctr=s=>p.evaluate(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]},s);
const a=await ctr('#A'),bb=await ctr('#B');const pts={};
const send=type=>c.send('Input.dispatchTouchEvent',{type,touchPoints:Object.entries(pts).map(([id,[x,y]])=>({x,y,id:+id}))});
pts[0]=[a[0]+20,a[1]-30];pts[1]=[bb[0]-40,bb[1]+10];await send('touchStart');await p.waitForTimeout(100);
// finger 0: x +2/step, y -3/step from (20,-30); finger 1: x -1/step, y +2/step from (-40,10)
for(let k=1;k<=30;k++){pts[0]=[a[0]+20+2*k,a[1]-30-3*k];pts[1]=[bb[0]-40-k,bb[1]+10+2*k];await send('touchMove');await p.waitForTimeout(16)}
await send('touchEnd');await p.waitForTimeout(100);
const lg=await p.evaluate(()=>LOG);for(const l of lg.slice(-45,-5))console.log(l.join(' '));
console.log('px per unit: 2400 units over 240-ish px; finger 0 ends at (',80,',',-120,') px from A centre; finger 1 at (',-70,',',70,')');
await b.close()})();
