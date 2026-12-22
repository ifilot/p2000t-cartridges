# Handleiding bouwen:     make            -> build/handleiding.pdf
# Tekeningen opnieuw:     make tekeningen (Blender, zie README.md)
.PHONY: all pdf tekeningen clean

all: pdf

pdf:
	latexmk

tekeningen:
	python3 render/render.py

clean:
	rm -rf build
