// JSON from an API: httpbin's sample document, 429 bytes (14 of
// the reader's windows). Its 21 line breaks all end a line with
// text on it, so node.css drops them (README Limits)
var u = "https://httpbin.org/json";
var st = fetch(u), n = 0, h = 0, a = "", z = "", c = read();
while (c >= 0) {
  if (n < 9) a += String.fromCharCode(c);
  if (n >= 111 && n < 120) z += String.fromCharCode(c);
  h = (h * 31 + c) % 8191; n++; c = read();
}
console.log(st, n);
console.log(h);
console.log(a);
console.log(z);
