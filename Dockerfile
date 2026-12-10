FROM python:3.12-slim

LABEL org.opencontainers.image.title="gh-hub"
LABEL org.opencontainers.image.description="Manage GitHub repositories, stars and fork sync from the browser"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml ./
COPY src/ src/

RUN pip install --no-cache-dir .

EXPOSE 8000

CMD ["ghh", "--config", "/app/config.yaml", "--host", "0.0.0.0", "--port", "8000"]
