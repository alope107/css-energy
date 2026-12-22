// a property's name after a literal of 17 digits and more
var o = {a: 12345678901234567890, bcde: 3};
console.log(o);
console.log({x: 99999999999999999, yz: 1}, o.bcde);
console.log([123456789012345678901, o.a].length);
