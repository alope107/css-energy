// lines that go on with the statement before: = and operators
var a
= 5, b /* = */
  // =>
  = 2
a
+= 2
a
/* ++ */ -= b
console.log(a
  == b, a
  /* -- */ + b)
var o = {}
o.k
= a => a
  * 2
var f = (x
  , y
) =>
  x + y
console.log(o.k(a), f(a, b))
/* - */ ++a
console.log(a)
