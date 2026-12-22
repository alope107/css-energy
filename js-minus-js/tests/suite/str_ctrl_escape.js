// \b \v \f, and any other character after a backslash is itself
var s = "a\bb\vc\fd\te\n";
console.log(s.length, s.charCodeAt(1), s.charCodeAt(3));
console.log(s.charCodeAt(5), s.charCodeAt(7), s.charCodeAt(9));
console.log('it\'s', "q\"\\", "\a\-\c");
