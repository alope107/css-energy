// stopped partway (test.sh STOPTEST=1): GET httpbin's JSON,
// print its bytes as they come; the next fetch mustn't get them
var st = fetch("https://httpbin.org/json"), n = 0, c = read();
while (c >= 0) { if (n < 99) putc(c); n++; c = read(); }
console.log("");
console.log(st, n);
