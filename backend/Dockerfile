# Relay backend image (used for the API, the Celery worker and Celery Beat).
#
# Base image: Debian slim + Python 3.12 + uv, published by the uv project.
# Linux x86_64 images run natively on your Intel Mac through Docker Desktop.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    # Keep the virtual environment outside /app, so mounting your source code
    # into /app during development doesn't hide the installed packages.
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# 1) Install dependencies first (this layer is cached until pyproject/uv.lock change).
COPY pyproject.toml uv.lock* ./
RUN if [ -f uv.lock ]; then uv sync --frozen --no-install-project; \
    else uv sync --no-install-project; fi

# 2) Copy the application code.
COPY . .

# Run as a normal user, not root.
RUN useradd --create-home --uid 1000 relay && chown -R relay /app /opt/venv
USER relay

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
