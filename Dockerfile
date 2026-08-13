# Two stages: Node builds the frontend, Python serves it alongside the API.
#
# The result is a single container and therefore a single origin, which removes
# CORS from production entirely and leaves one service to deploy and one URL to
# hand out. It also runs identically on a laptop and on the host.

FROM node:22-alpine AS web
WORKDIR /build

# Copied before the sources so the dependency layer is reused when only
# application code changes.
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY web/ ./
RUN npm run build


FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY scripts/ ./scripts/
COPY --from=web /build/dist ./web/dist

# Nothing here needs root.
RUN useradd --create-home --uid 10001 strata && chown -R strata:strata /srv
USER strata

EXPOSE 8000

# The platform supplies PORT; 8000 is the local default.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
