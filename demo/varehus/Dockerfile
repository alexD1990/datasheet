# Demo-varehus: Postgres med syntetiske data fra kontoscript-generatoren.
# Dataene lages når bildet bygges, så containeren trenger verken Python eller nett ved kjøring.
FROM python:3.12.12-slim AS generator
WORKDIR /gen
COPY generator/ ./
RUN python lag_data.py /varehus-data

FROM postgres:17.7-alpine
LABEL org.opencontainers.image.title="datasheet-demo-varehus" \
      org.opencontainers.image.description="Syntetisk datavarehus for utvikling og demo. Bare oppdiktede data."
COPY --from=generator /varehus-data/ /varehus-data/
COPY sql/ /docker-entrypoint-initdb.d/
