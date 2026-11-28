# Postgres 16 + PostGIS 3 + pgvector, multi-arch (works natively on Apple Silicon).
# The official postgres image already has the apt.postgresql.org (PGDG) repo configured.
FROM postgres:16-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      postgresql-16-postgis-3 \
      postgresql-16-pgvector \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*
