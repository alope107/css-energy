// string methods with odd arguments
var s = "hello", u, n = null;
console.log(s.charAt(-1) + "|", s.charAt(NaN), s.charAt("1"));
console.log(s.charCodeAt(9), s.charCodeAt(1.9));
console.log(s.slice(-3, -1), s.slice("1", 3.7), s.slice(u, 2));
console.log(s.slice(NaN), s.slice(-99, 99), s.slice(3, 1));
console.log(s.slice(1, u), s.slice(1, n) + "|");
console.log(s.substring(3, 1), s.substring(-5, 2));
console.log(s.substring(NaN, 3), s.substring(2, u));
console.log(s.substring(1e9, 2), s.substring("4"));
console.log("a1null".indexOf(1), "a1null".indexOf(n));
console.log("xundefined".indexOf(u), s.indexOf(""));
console.log(s.lastIndexOf(""), s.lastIndexOf("l"));
console.log("a1b".includes(1), "true".startsWith(true));
console.log("x5".endsWith(5), "a1b1c".split(1));
console.log("a,b".split(u), "abc".split(""));
console.log("ab".repeat(2.9), "ab".repeat("3"));
console.log("".repeat(5e4) + "|");
console.log(s.concat(1), s.concat(n), s.concat([1, 2]));
