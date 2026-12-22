// a call changes a local whose value waits in the expression
function f() {
  var x = 1, a = [1, 2];
  function set() { x = 5; a = [7, 8]; return 1; }
  return x + set() + x + a[0];
}
console.log(f());
function g() {
  var x = 1, a = [1, 2], b = a;
  var set = () => { x = 5; a = [7, 8]; return 1; };
  x += set();
  a[set()] = x;
  return [x, a, b, b[set()] + x];
}
console.log(g());
function h(o, n) {
  var k = {m: function () { n = 9; o = {v: 3}; return 0; }};
  return [n, n + k.m(), o.v];
}
console.log(h({v: 1}, 2));
