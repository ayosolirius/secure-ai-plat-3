PYTHON ?= python3
VENV   := .venv

.PHONY: diagrams venv clean

## Regenerate every architecture diagram into docs/img/ as PNG and SVG.
diagrams: $(VENV)/bin/python
	@command -v dot >/dev/null || { echo "graphviz not on PATH: brew install graphviz"; exit 1; }
	$(VENV)/bin/python diagram-src/build.py

$(VENV)/bin/python:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --quiet --upgrade pip
	$(VENV)/bin/pip install --quiet -r requirements.txt

venv: $(VENV)/bin/python

clean:
	rm -rf $(VENV) docs/img/*.png docs/img/*.svg
