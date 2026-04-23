.PHONY: all venv run test test-only perf playtest clean

# Pure-Python. No engine bootstrap.

all: venv

venv: .venv/bin/python
.venv/bin/python:
	python3 -m venv .venv
	.venv/bin/pip install -e .

run: venv
	.venv/bin/python pacman.py

# Full QA suite.
test: venv
	.venv/bin/python -m tests.qa

# Scenario subset by name pattern.  make test-only PAT=ghost
test-only: venv
	.venv/bin/python -m tests.qa $(PAT)

perf: venv
	.venv/bin/python -m tests.perf

playtest: venv
	.venv/bin/python -m tests.playtest

clean:
	rm -rf __pycache__ */__pycache__ tests/out/*.svg
