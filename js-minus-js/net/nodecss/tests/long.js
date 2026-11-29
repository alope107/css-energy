// a long URL (331 bytes) and a long answer (228): httpbin
// decodes the base64, so every byte of both is checked
var u = "https://httpbin.org/base64/bm9kZS5jc3Mgc3BlbGxzIHR"
  + "oaXMgVVJMIGEgYnl0ZSBhIGZyYW1lLCBub2RlLmNzcyBzcGVsbHMgdGh"
  + "pcyBVUkwgYSBieXRlIGEgZnJhbWUsIG5vZGUuY3NzIHNwZWxscyB0aGl"
  + "zIFVSTCBhIGJ5dGUgYSBmcmFtZSwgbm9kZS5jc3Mgc3BlbGxzIHRoaXM"
  + "gVVJMIGEgYnl0ZSBhIGZyYW1lLCBub2RlLmNzcyBzcGVsbHMgdGhpcyB"
  + "VUkwgYSBieXRlIGEgZnJhbWUsIG5vZGUuY3NzIHNwZWxscyB0aGlzIFV"
  + "S";
var st = fetch(u), n = 0, h = 0, a = "", z = "", c = read();
while (c >= 0) {
  if (n < 9) a += String.fromCharCode(c);
  h = (h * 31 + c) % 8191; n++;
  z = String.fromCharCode(c); c = read();
}
console.log(st, n, h);
console.log(u.length, a, z);
