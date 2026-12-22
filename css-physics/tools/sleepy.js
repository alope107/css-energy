// node tools/sleepy.js page.html N [seconds] : every 0.5 s print how many of the N bodies are asleep (SC > SLEEP_K), with the awake indices once 6 or fewer remain
const {launch,open,engineOf}=require('./lib/physics');
(async()=>{const b=await launch();
const p=await open(b,process.argv[2],{viewport:{width:1000,height:800}});
const {SLEEP_K:K}=await engineOf(p);const N=+process.argv[3],S=+process.argv[4]||15;const out=[];
for(let t=0;t<S*2;t++){await p.waitForTimeout(500);out.push(await p.evaluate(([N,K])=>{const c=getComputedStyle(document.getElementById('LS'));let a=0;const aw=[];for(let i=0;i<N;i++){if(+c.getPropertyValue('--SC'+i)>K+0.5)a++;else aw.push(i)}return a+(aw.length<=6?'['+aw.join(',')+']':'')},[N,K]))}
console.log(process.argv[2],out.join(' '));await b.close()})();
