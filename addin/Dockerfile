# addin-web: serverer Excel-tillegget som statiske filer (B5). Ingen data og ingen hemmeligheter.
#
# Steg 1 bygger tillegget med Vite (trenger nett for npm ci). Steg 2 er bare nginx: ved oppstart
# lager den oppsett.json, manifest.xml og CSP-en fra miljøvariabler (se docker/), så samme bilde
# brukes hos alle kunder og virker uten nett.
FROM node:20.20.1-alpine3.23 AS bygg
WORKDIR /bygg
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts
COPY tsconfig.json vite.config.ts eslint.config.js taskpane.html palogging.html ./
COPY src/ src/
COPY public/ public/
COPY manifest/ manifest/
RUN DATASHEET_UTEN_NETTLESER=1 npm run build \
 && rm -f dist/oppsett.json dist/nettleser.html

FROM nginxinc/nginx-unprivileged:1.28.2-alpine3.23
LABEL org.opencontainers.image.title="datasheet-addin-web" \
      org.opencontainers.image.description="Statiske filer for Datasheet-tillegget til Excel"
USER root
RUN rm -f /etc/nginx/conf.d/default.conf \
 && mkdir -p /tmp/datasheet && chown 101:101 /tmp/datasheet
USER 101
COPY docker/default.conf.template /etc/nginx/templates/default.conf.template
COPY --chmod=0755 docker/15-datasheet-oppsett.envsh /docker-entrypoint.d/15-datasheet-oppsett.envsh
COPY manifest/manifest.mal.xml /usr/share/datasheet/manifest.mal.xml
COPY --from=bygg /bygg/dist/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD wget -qO /dev/null http://127.0.0.1:8080/helse || exit 1
