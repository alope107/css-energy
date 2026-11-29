// node.css: answers computed by CSS in a headless Chrome.
// /echo/ returns the rest of the URL, /count counts its GETs
function get(u) {
  var st = fetch(u), s = "", c = read();
  while (c >= 0) { s += String.fromCharCode(c); c = read(); }
  return st + ":" + s;
}
console.log(get("/echo/hi"));
console.log(get("echo/CSS"));
var a = get("/count"), b = get("/count");
console.log(parseInt(b.slice(4)) - parseInt(a.slice(4)));
console.log(get("/nope"), get("http://x/"));
