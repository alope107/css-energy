# d3.css: `make page` writes d3.css and index.html; `make check` runs tools/check.js on them (pass/fail).
.PHONY: page check
page: d3.css
d3.css index.html: build.py ../shared/py/csslabel.py
	python3 build.py
check: d3.css
	node tools/check.js index.html
