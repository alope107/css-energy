// the queue: ties, an interval's next turn, times of any size
var n = 0;
var t = setInterval(function () {
  n++; console.log("i" + n);
  if (n == 3) clearInterval(t);
}, 10);
setTimeout(function () { console.log("20"); }, 20);
setTimeout(function () { console.log("big"); }, 300000);
setTimeout(function () { console.log("1.9"); }, 1.9);
setTimeout(function () { console.log("1"); }, 1);
setTimeout(function () { console.log("neg"); }, -5);
setTimeout(function () { console.log("nan"); }, NaN);
var c = 0;
function chain() { c++; if (c < 1000) setTimeout(chain, 0); }
chain();
setTimeout(function () { console.log(c); }, 5);
