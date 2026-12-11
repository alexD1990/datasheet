# datasheet-api. Bygges fra roten av repoet: docker build -f api/Dockerfile .
# Bildet brukes både av API-et og av migreringsjobben (alembic upgrade head) som kjører før det.

# Steg 1: admin-web (fase 3) bygges med Node 22 og Vite. Påloggingen er koden fra Excel-tillegget
# (addin/src), som admin-web importerer direkte. Trenger nett for npm ci; selve bildet gjør ikke.
FROM node:22.23.5-alpine3.23 AS admin
WORKDIR /bygg/admin
COPY admin/package.json admin/package-lock.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts
COPY addin/src /bygg/addin/src
COPY admin/ ./
RUN npm run build

# Steg 2: API-et.
FROM python:3.12.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin datasheet

WORKDIR /srv/api
# Låste avhengigheter med hasher (uv export fra uv.lock).
COPY api/requirements.lock ./
RUN pip install --require-hashes -r requirements.lock

COPY api/alembic.ini ./
COPY api/app ./app
COPY db/migrations /srv/db/migrations
COPY --from=admin /bygg/admin/dist /srv/admin
# Admin-web serveres av API-et under /admin/ (B5).
ENV DATASHEET_ADMIN_MAPPE=/srv/admin

ARG VERSJON=dev
LABEL org.opencontainers.image.title="datasheet-api" \
      org.opencontainers.image.version="${VERSJON}" \
      org.opencontainers.image.source="https://github.com/alexD1990/datasheet"

USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/helse', timeout=3)"]
CMD ["uvicorn", "--factory", "app.main:lag_app", "--host", "0.0.0.0", "--port", "8000"]
