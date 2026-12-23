#!/bin/sh
# Release steps, then the server. Both steps are safe to repeat; a failure stops the deploy.
# One worker only: the ticker and the login rate limit live in the process.
set -e
python -m alembic upgrade head
python -m scripts.seed
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
