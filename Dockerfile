# Stage 1: install the Python dependencies into a self-contained virtualenv.
FROM python:3.12-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install -r requirements.txt

# Stage 2: the runtime image. Gets only the finished virtualenv and the app
# code: no build leftovers or pip caches from stage 1.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/venv/bin:$PATH

# Pull in Debian security fixes released since the base image was built, so
# the CI Trivy scan doesn't fail on already-fixed OS packages (glibc, openssl…).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 appuser
WORKDIR /app

COPY --from=build /venv /venv
# Code stays owned by root, so the app user can read it but not change it.
COPY . .
USER appuser

EXPOSE 8000

# Docker marks the container unhealthy if /health (which also checks the
# database) stops answering. Uses Python because the slim image has no curl.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# Migrations are NOT run here: the one-off "migrate" service in
# docker-compose.yml runs them once per deploy, before this starts.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
