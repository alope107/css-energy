// a variable's or a result's type changes: + must look again
var s = 5;
if (s > 9) s = "a";
console.log(s + 1 + 2);
function f(a) { if (a) return 4; return "x"; }
console.log(f(1) + 1 + 2, f(0) + 1 + 2);
var t = "a";
for (var i = 0; i < 2; i++) { console.log(t + 1 + 2); t = i; }
const c = "k", n = 3;
console.log(c + 1 + n, n + 1 + c);
var q = "5", u, b = true;
console.log(q++ + 1, q, u++, u, b++, b);
var m = "7";
console.log(m-- - 1, m, ++m);
function k() { var c = "1"; return () => c++; }
var g = k();
console.log(g(), g());
