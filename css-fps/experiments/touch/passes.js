// node passes.js: a register that adds 1 per style pass (mod 8): how much it advances per frame = passes per frame
const B=require('../../../shared/js/browser.js').profile('physics');
(async()=>{const b=await B.launch();const p=await b.newPage();await p.goto('file://'+__dirname+'/passes.html');await p.waitForTimeout(500);
const F=await p.evaluate(()=>new Promise(r=>{const F=[];const z=getComputedStyle(document.querySelector('.z'));
 (function f(){F.push(Math.round(+z.getPropertyValue('--C')));if(F.length<20)requestAnimationFrame(f);else r(F)})()}));
console.log(F.join(' '));await b.close()})();
