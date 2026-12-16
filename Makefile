.PHONY: install run run-db test cov lint format typecheck check docker clean

PY ?= python3

install:            ## Geliştirme ortamını kur
	$(PY) -m pip install -e ".[dev]"

run:                ## Bellek içi modda çalıştır (http://127.0.0.1:8000)
	$(PY) -m smarthome

run-db:             ## SQLite ile kalıcı modda çalıştır
	$(PY) -m smarthome --db data/home.db

test:               ## Tüm testleri çalıştır
	$(PY) -m pytest

cov:                ## Kapsama raporu (htmlcov/index.html)
	$(PY) -m pytest --cov=smarthome --cov-report=term-missing --cov-report=html

lint:               ## Ruff ile statik analiz
	$(PY) -m ruff check src tests benchmarks examples

format:             ## Kodu otomatik biçimlendir
	$(PY) -m ruff format src tests benchmarks examples && $(PY) -m ruff check --fix src tests benchmarks examples

typecheck:          ## Mypy ile tip denetimi
	$(PY) -m mypy

check: lint typecheck test  ## CI'daki tüm kontroller

docker:             ## Docker ile ayağa kaldır
	docker compose up --build

clean:
	rm -rf .pytest_cache .coverage htmlcov build dist *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
