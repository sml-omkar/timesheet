FROM node:24-bookworm-slim AS node-dependencies

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=timesheet_site.settings \
    PGLITE_STATE_DIR=/app/.pglite \
    PGLITE_PORT=55432

WORKDIR /app

# The Node binary copied from the build stage needs libstdc++ at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=node-dependencies /usr/local/bin/node /usr/local/bin/node
COPY --from=node-dependencies /app/node_modules ./node_modules

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY deploy/docker-entrypoint.sh /usr/local/bin/timesheet-entrypoint

RUN groupadd --system timesheet \
    && useradd --system --gid timesheet --home-dir /app --no-create-home timesheet \
    && mkdir -p /app/.pglite \
    && chown -R timesheet:timesheet /app/.pglite \
    && chmod 755 /usr/local/bin/timesheet-entrypoint \
    && TIMESHEET_PGLITE_MANAGED=1 python manage.py check \
    && TIMESHEET_PGLITE_MANAGED=1 python manage.py collectstatic --noinput

USER timesheet
EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/timesheet-entrypoint"]
CMD ["waitress-serve", "--listen=0.0.0.0:8000", "--threads=1", "timesheet_site.wsgi:application"]
