// compact JSON with UTF-8 in it, from httpbin (it decodes the
// base64): the answer's bytes come back exact, José's é as 195
// 169 and the € as 226 130 172
var u = "https://httpbin.org/base64/eyJuYW1lIjoiSm9zw6kiLCJ"
  + "wcmljZSI6IjEy4oKsIiwib2siOnRydWUsIm4iOlsxLDIsM119";
var st = fetch(u), n = 0, h = 0, a = "", z = "", c = read();
while (c >= 0) {
  if (n >= 12 && n < 14) a += c + " ";
  if (n >= 27 && n < 30) z += c + " ";
  h = (h * 31 + c) % 8191; n++; c = read();
}
console.log(st, n, h);
console.log(a);
console.log(z);
