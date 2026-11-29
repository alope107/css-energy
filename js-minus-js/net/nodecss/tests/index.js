// the index route: its status and length, and its first word
var st = fetch("/"), n = 0, s = "", c = read();
while (c >= 0) {
  if (n < 8) s += String.fromCharCode(c);
  n++; c = read();
}
console.log(st, n);
console.log(s, c);
