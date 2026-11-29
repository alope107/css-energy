// forwarding: node.css GETs the URL from the internet, and CSS
// it injects into the answer reads it back (httpbin decodes it)
function get(u) {
  var st = fetch(u), s = "", c = read();
  while (c >= 0) { s += String.fromCharCode(c); c = read(); }
  return st + ":" + s;
}
console.log(get("https://httpbin.org/base64/bm9kZS5jc3M="));
