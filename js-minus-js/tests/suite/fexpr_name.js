// a named function expression, called by its name in its body
var fact = function p(n) {
  return n < 2 ? 1 : n * p(n - 1);
};
console.log(fact(5), typeof p);
(function loop(i) {
  if (i < 3) { console.log(i); loop(i + 1); }
})(0);
function mk(k) {
  return function pow(n) {
    return n ? k * pow(n - 1) : 1;
  };
}
console.log(mk(2)(8), mk(3)(3), typeof pow);
var o = {t: function t(n) {
  console.log(this === globalThis);
  if (n) t(n - 1);
}};
o.t(1);
function q(n) { return -n; }
console.log(q(2), fact(3));
