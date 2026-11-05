FROM ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 AS uv
FROM python:3.14.10-slim-bookworm@sha256:516b51cb9db2ef061e465c803e50f64361b82cefd91e525b889b967b83e83527 AS python-base
# CVE-2026-109518: bootstrap over HTTPS and pin the Debian security update.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update --error-on=any \
    && apt-get install --yes --no-install-recommends --only-upgrade apt=2.6.2 libapt-pkg6.0=2.6.2 \
    && rm -rf /var/lib/apt/lists/*
# uv installs from the lockfile; pip and its separately vendored packages are unused.
RUN python -m pip uninstall --yes pip

FROM python-base AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_HTTP_TIMEOUT=120 UV_CONCURRENT_DOWNLOADS=4
WORKDIR /opt/finsight
COPY pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml apps/api/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked uv sync --locked --no-dev --all-packages

FROM dependencies AS checks
RUN --mount=type=cache,target=/root/.cache/uv,sharing=locked uv sync --locked --all-packages --no-install-package ruff
COPY apps/api/app apps/api/app
COPY apps/api/tests apps/api/tests
COPY apps/api/alembic apps/api/alembic
COPY apps/api/alembic.ini apps/api/alembic.ini
COPY packages/contracts/openapi.json packages/contracts/openapi.json
COPY scripts/init_local_queue.py scripts/init_local_queue.py
COPY scripts/init_local_storage.py scripts/init_local_storage.py
COPY scripts/init_local_auth.py scripts/init_local_auth.py
COPY scripts/bootstrap_organization.py scripts/stack.py scripts/
ENV PATH="/opt/finsight/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/finsight/apps/api
USER 10001:10001
CMD ["python", "-m", "pytest", "apps/api/tests/integration/redis_queue.py", "-q", "-W", "error", "-p", "no:cacheprovider"]

FROM python-base AS runtime
RUN groupadd --gid 10001 finsight && useradd --uid 10001 --gid 10001 --no-create-home finsight
ENV PATH="/opt/finsight/.venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/finsight/apps/api
COPY --from=dependencies /opt/finsight/.venv /opt/finsight/.venv
COPY apps/api/app ./app
COPY apps/api/alembic ./alembic
COPY apps/api/alembic.ini ./alembic.ini
USER 10001:10001
CMD ["python", "-m", "app.workers", "worker"]
