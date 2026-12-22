// typeof a name that is declared or assigned further on
function f() { return typeof x; }
console.log(f(), typeof y, typeof never);
var x = 1;
y = "s";
console.log(f(), typeof y);
for (var i = 0; i < 2; i++) { console.log(typeof z); z = i; }
