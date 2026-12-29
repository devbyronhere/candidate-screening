# One image for the whole service: portal, Twilio webhook, scheduler and catch-up
# (docs/decisions/hosting-railway-always-on.md). Nothing Railway-specific, so Fly is a swap.
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

# Dependencies first, so a code change doesn't reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

# The SQLite file lives in /app/data (database_url in config/defaults.yaml): mount the volume
# there. Migrations run on every start, then the app listens on $PORT.
# No USER line on purpose: Railway mounts volumes as root, so another user couldn't write the
# database. The decision file above has the source and the cleaner fix for the pilot.
CMD ["uv", "run", "--no-sync", "screening-serve"]
