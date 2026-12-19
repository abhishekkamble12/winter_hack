.PHONY: setup lint test eval deploy demo-seed

PYTHON := python

setup:
	$(PYTHON) -m pip install -r requirements-dev.txt

lint:
	$(PYTHON) -m ruff check src tests scripts

test:
	$(PYTHON) -m pytest

eval:
	$(PYTHON) eval/run_eval.py

deploy:
	sam build
	sam deploy --guided

demo-seed:
	@echo "ERROR: demo-seed target is not implemented yet (no seed script)."
	@exit 1
