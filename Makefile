.PHONY: install dev test lint format check docker

install:
	pip install -e '.[dev,local]'
	pre-commit install || true

dev:
	quillbird --reload

test:
	pytest --cov=quillbird --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .
	mypy src

format:
	ruff check --fix .
	ruff format .

check: lint test

docker:
	docker build -t quillbird:dev .
