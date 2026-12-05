// node frames.js: two sticks in two iframes (same-origin, then cross-site OOPIFs): can two fingers scroll both?
const B=require('../../../shared/js/browser.js').profile('physics');
const VIEW={viewport:{width:915,height:412},deviceScaleFactor:2.625,isMobile:true,hasTouch:true};
const P=process.argv[2]||'8791';
(async()=>{const b=await B.launch();
for(const [label,q] of [['same-origin',''],['cross-site',`?o=http://127.0.0.1:${P}/&o2=http://[::1]:${P}/`]]){
 const ctx=await b.newContext(VIEW);const p=await ctx.newPage();await p.goto(`http://localhost:${P}/frames.html${q}`);await p.waitForTimeout(800);
 const c=await ctx.newCDPSession(p);const T=(type,pts)=>c.send('Input.dispatchTouchEvent',{type,touchPoints:pts.map(([x,y],i)=>({x,y,id:i}))});
 const off=async()=>Promise.all(p.frames().slice(1).map(f=>f.evaluate(()=>[S.scrollLeft-2000,S.scrollTop-2000,!!document.querySelector(':active')]).catch(e=>'?')));
 const Lc=[110,302],Rc=[805,302];
 await T('touchStart',[Lc]);await p.waitForTimeout(150);for(let k=1;k<=10;k++){await T('touchMove',[[Lc[0],Lc[1]-6*k]]);await p.waitForTimeout(16)}
 const L1=[Lc[0],Lc[1]-60];console.log(label,'after left drag up 60:',JSON.stringify(await off()));
 await T('touchStart',[L1,Rc]);await p.waitForTimeout(150);for(let k=1;k<=10;k++){await T('touchMove',[L1,[Rc[0]-6*k,Rc[1]]]);await p.waitForTimeout(16)}
 console.log(label,'after right finger left 60:',JSON.stringify(await off()));
 await T('touchEnd',[]);await p.waitForTimeout(300);
 await T('touchStart',[Lc,Rc]);await p.waitForTimeout(150);for(let k=1;k<=10;k++){await T('touchMove',[[Lc[0],Lc[1]-6*k],[Rc[0]-6*k,Rc[1]]]);await p.waitForTimeout(16)}
 console.log(label,'both down at once, moved:',JSON.stringify(await off()));await T('touchEnd',[]);
 console.log(label,'oopif?',p.frames().slice(1).map(f=>f.url()).join(' '));await ctx.close()}
await b.close()})();
