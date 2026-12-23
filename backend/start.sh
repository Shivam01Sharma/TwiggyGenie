#!/bin/sh
# Release steps, then the server. Safe to repeat; a failure stops the deploy.
# One worker only: the ticker and the login rate limit live in the process.
set -e
python -m scripts.release
exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
