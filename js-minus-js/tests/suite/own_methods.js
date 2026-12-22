// an object's own methods named like the built-in ones
function Stack() { this.a = []; this.n = 0; }
Stack.prototype.push = function (x) {
  this.a.push(x); this.n += x; return this.n;
};
Stack.prototype.pop = function () { return this.a.pop() * 2; };
Stack.prototype.toString = function () { return "S" + this.n; };
var s = new Stack();
s.push(4);
console.log(s.push(3), s.pop(), s.toString(), s.a);
console.log((5).toString() + 1, [1, 2].toString());
var o = {slice: (a, b, c) => a + b + c, join: 1};
console.log(o.slice(1, 2, 3), "abcd".slice(1, 3));
console.log([1, 2].join("+"), {}.toString());
String.prototype.trim = function () {
  return "T" + this.length;
};
console.log(" a ".trim());
var x = 1, w = {fill: function () { x = 5; return 1; }};
console.log(x + w.fill(0), x, [1, 2].fill(3));
