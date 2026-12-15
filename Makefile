.PHONY: setup data train eval test lint api web demo

PY := uv run
DATA_CMD ?= $(PY) python -m traffic.build --out data/sessions.jsonl

setup:
	uv sync --group dev --group traffic
	cd web && npm ci

# Build data/sessions.jsonl. Override DATA_CMD if the generator entry point differs.
data:
	$(DATA_CMD)

train:
	$(PY) python -m warrant.train --data data/sessions.jsonl --out models --keys data/keys

# Writes eval/results.json and eval/RESULTS.md. BOOT sets the bootstrap resamples.
BOOT ?= 1000
eval:
	$(PY) python -m eval.run --boot $(BOOT)

lint:
	$(PY) ruff check .

test: lint
	$(PY) pytest -q
	cd web && npm run typecheck && npm test

api:
	$(PY) uvicorn warrant.api.main:app --host 127.0.0.1 --port 8180

web:
	cd web && npm run dev

# API on 8180 and web on 5180; open http://127.0.0.1:5180
demo: models/meta.json
	$(MAKE) -j2 api web

models/meta.json:
	$(MAKE) train
