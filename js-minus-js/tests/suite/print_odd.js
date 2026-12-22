// key order, odd strings and wrappers printed, Math edges
var o = {};
o[-1] = "m"; o.x = 1; o[2] = "t";
for (var k in o) console.log(k, o[k]);
console.log({$a: 1}, ["it's", 'a"b', 'b\'"c'], ["\b\v\f"]);
console.log("" + new Number(5), [new String("w")] + "!");
console.log([1, 2].concat({}) + "", String({}));
console.log(Math.pow(1, Infinity), Math.pow(2, NaN));
console.log(1 / Math.max(-0, 0), 1 / Math.min(0, -0));
