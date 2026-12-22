// var of a name the function has already: the same variable
function f(a, b) { var a = a || 5; var b; return a + b; }
console.log(f(0, 1), f(2, 3));
function g() {
  var x = 1; var x; x++;
  for (var i = 0; i < 2; i++) { var y = i; }
  for (var i = 5; i < 7; i++) { var y = y + i; }
  { let x = 9; }
  return x + ":" + y + ":" + i;
}
console.log(g());
function h(n) {
  var add = () => { var n = 1; var n = n + 1; return n; };
  return add() + n;
}
console.log(h(10));
