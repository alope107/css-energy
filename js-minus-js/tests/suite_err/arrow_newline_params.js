// no line break before =>, a comment's included
var f = (a, b) /*
*/ => a + b;
console.log(f(1, 2));
