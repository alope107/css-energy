// a collection as a new chunk is made for a run-time key
// collections: gccat galloc
var s = "01234567".repeat(320);
var keep = [], bad = 0;
for (var i = 0; i < 7; i++) {
  var o = {};
  for (var j = 0; j < 4; j++) o["k" + i + "_" + j] = j;
  keep[i % 4] = o;
}
var t = "" + 1.5;
for (var o of keep) for (var n in o)
  if (o[n] != n[n.length - 1]) bad++;
console.log(bad, keep[1]);
