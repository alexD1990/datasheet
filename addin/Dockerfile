# addin-web: serverer tilleggets statiske filer (B5). I fase 0 bare en plassholderside;
# fra fase 2 bygges tillegget med Vite i et eget steg og kopieres inn her.
FROM nginxinc/nginx-unprivileged:1.28.2-alpine3.23
LABEL org.opencontainers.image.title="datasheet-addin-web" \
      org.opencontainers.image.description="Statiske filer for Datasheet-tillegget til Excel"
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY plassholder/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD wget -qO /dev/null http://127.0.0.1:8080/helse || exit 1
