PYTHON ?= python3
PIP ?= $(PYTHON) -m pip
export PYTHONPATH := $(CURDIR)/src:$(CURDIR)

.PHONY: install test lint mock mock-docker demo record-demo clean

install:
	$(PIP) install -e ".[dev]"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src mock_server tests

mock:
	DATA360_ACCESS_TOKEN=$${DATA360_ACCESS_TOKEN:-local-mock-token} \
	MOCK_FAIL_FIRST=$${MOCK_FAIL_FIRST:-2} \
	$(PYTHON) -m mock_server

mock-docker:
	docker compose up --build mock

demo:
	./scripts/demo.sh

record-demo:
	./scripts/record_demo.sh

clean:
	rm -rf out .pytest_cache src/*.egg-info *.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
