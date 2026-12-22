// array methods with odd arguments, and elements of all kinds
var a = [1, 2, 3, 4, 5], u;
console.log(a.slice(-2), a.slice(1.9, "3"), a.slice(u, -4));
console.log(a.slice(9), a.slice(NaN, 1), a.slice(3, u));
console.log([1, 2, 3].splice(-2), [1, 2, 3].splice(1, "1"));
console.log([1, 2, 3].splice(0, -1), [1, 2, 3].splice(9, 1));
console.log([1, 2].join(u), [1, 2].join(null), [1, 2].join(0));
console.log([1, [2, [u, 3]], null].join("-"), [u, 1] + "");
console.log(a.indexOf("3"), [0].indexOf(-0));
console.log(a[""], a[" 1 "], a["1"], a["01"], "abc"["2"]);
console.log([4, 5].hasOwnProperty(1), "ab".hasOwnProperty(2));
var o = {};
o[-1] = "m"; o.x = 1; o[2] = "t";
for (var k in o) console.log(k, o[k]);
console.log({$a: 1}, ["it's", 'a"b', 'b\'"c'], ["\b\v\f"]);
console.log("" + new Number(5), [new String("w")] + "!");
console.log([1, 2].concat({}) + "", String({}));
console.log(Math.pow(1, Infinity), Math.pow(2, NaN));
console.log(1 / Math.max(-0, 0), 1 / Math.min(0, -0));
