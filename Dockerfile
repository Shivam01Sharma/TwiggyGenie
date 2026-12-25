# Backend image for Railway or Render. Built from the repo root because the seed reads data/.
FROM python:3.12-slim
RUN pip install --no-cache-dir uv==0.14.0
ENV PYTHONUNBUFFERED=1 PATH="/srv/backend/.venv/bin:$PATH"
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/ ./
COPY data/ /srv/data/
# The saved results, for the Evals page.
COPY evals/ /srv/evals/
RUN useradd --system app
USER app
CMD ["sh", "start.sh"]
