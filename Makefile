.DEFAULT_GOAL := help

PYTHON ?= python3
INPUT ?= examples/compute.json

.PHONY: help serve apply reconcile test lint format types examples contracts check

help:
	@printf '%s\n' \
	  'Local declarations and synthetic demos only; no infrastructure executor.' \
	  'serve       Run the transient synthetic loopback HTTP demo and stop' \
	  'apply       Validate INPUT locally; no submission or provisioning' \
	  'reconcile   Run synthetic reconciliation proposals and explicit replay' \
	  'check       Tests, lint, format check, strict types and runtime contracts' \
	  'PYTHON selects one executable path; INPUT is a local JSON path.'

serve:
	@"$(PYTHON)" examples/request_demo.py

apply:
	@"$(PYTHON)" -m api.resources "$(INPUT)"

reconcile:
	@"$(PYTHON)" examples/reconcile_demo.py

test:
	@"$(PYTHON)" -m pytest -q --strict-config --strict-markers

lint:
	@"$(PYTHON)" -m ruff check .

format:
	@"$(PYTHON)" -m ruff format --check .

types:
	@"$(PYTHON)" -m mypy --strict api policy reconcile examples tests

examples:
	@"$(PYTHON)" tests/check_examples.py

contracts:
	@"$(PYTHON)" tests/check_contracts.py

check: test lint format types examples contracts
