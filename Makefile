# Each recipe line is a single `python -m ...` command so Windows contributors
# can run the same commands without make (design engine-cli K-11).
# Run inside the activated virtualenv: source .venv/bin/activate

.PHONY: lint test schema

lint:
	python -m ruff check src tests
	python -m ruff format --check src tests

test:
	python -m coverage run -m pytest
	python -m coverage report

schema:
	python -m platypus_cd.cli.write_schema schemas/service-v1.json
