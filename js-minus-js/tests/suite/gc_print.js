// a collection as an object that holds doubles prints
// collections: galloc
var s = "01234567".repeat(324);
for (var i = 0; i < 6; i++) {
  var o = {a: i + 0.5, b: [i / 4], c: 0.1 * i, d: "e"};
  console.log(o, i / 8);
}
console.log(s.length);
