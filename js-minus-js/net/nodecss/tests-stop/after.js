// the fetch after a stopped one: httpbin decodes "stop ok"
var st = fetch("https://httpbin.org/base64/c3RvcCBvaw==");
var s = "", c = read();
while (c >= 0) { s += String.fromCharCode(c); c = read(); }
console.log(st, s.length);
console.log(s);
