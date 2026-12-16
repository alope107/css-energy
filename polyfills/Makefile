.PHONY: setup test gen demo

setup:
	npm ci

# make test [T=case1,case2] [ENGINES=firefox] [NATIVE=1]
test:
	node test/run.js $(subst $(comma), ,$(T))

comma := ,

gen:
	python3 gen/color.py
	python3 gen/corner.py
	python3 gen/format.py
	python3 gen/table.py
	python3 gen/form.py

demo:
	python3 demo/inline.py demo/index.html out/gallery.html
