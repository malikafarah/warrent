#!/bin/sh
# First start builds the synthetic dataset and trains the models (kept in volumes, so later starts are instant).
set -e
[ -f data/sessions.jsonl ] || python -m warrant.generate
[ -f models/warrant.pkl ]  || python -m warrant.train
alembic upgrade head
exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers "${API_WORKERS:-2}" --proxy-headers
