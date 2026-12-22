#!/bin/bash
set -e

if [ -z "$POSTGRES_ADDR" ]; then
  export POSTGRES_ADDR="${DATABASES_HOST:-postgres}"
fi

# UWSGI_PORT is the name existing deployments use, APP_PORT the new one
PORT="${UWSGI_PORT:-${APP_PORT:-12301}}"

# Python instead of netcat: the hardened base image has no nc
postgres_ready() {
  python -c "import socket, sys; socket.create_connection((sys.argv[1], 5432), timeout=2).close()" "$POSTGRES_ADDR" 2> /dev/null
}

while ! postgres_ready; do
  echo "Waiting for Postgres server at '$POSTGRES_ADDR' to accept connections on port 5432..."
  sleep 1s
done

if [ "x$DJANGO_MIGRATE" = 'xyes' ]; then
  python manage.py migrate --noinput
fi

# The static files are collected in the image. When STATIC_ROOT is a volume
# shared with the web server, refresh it with this version's files (the volume
# must be writable by the app user, uid 10001).
if [ "x$DJANGO_COLLECT_STATIC" = "xyes" ]; then
  if ! python manage.py collectstatic --noinput -v 0; then
    echo "WARNING: could not update the static files in '$STATIC_ROOT'," \
         "make it writable by uid $(id -u)." >&2
  fi
fi

if [ "x$DJANGO_LOAD_FIXTURES" = "xyes" ]; then
  echo "Loading fixtures"
  python manage.py loaddata notifications/fixtures/companiesgroups.json
fi

# for the health check: the web server answers /healthz, the worker does not
echo "${1:-web}" > /tmp/.role

case "$1" in
  qcluster)
    exec python manage.py qcluster
    ;;
  manage)
    shift
    exec python manage.py "$@"
    ;;
  "" | web)
    # /fetch/ runs the registry sync in the request: long timeout
    exec gunicorn bdr.wsgi:application \
      --name bdr_registry_notifications \
      --bind 0.0.0.0:$PORT \
      --workers 4 \
      --threads 2 \
      --timeout 600 \
      --worker-tmp-dir /dev/shm \
      --access-logfile - \
      --access-logformat '%(h)s %(l)s %(u)s %(t)s "%(m)s %(U)s %(H)s" %(s)s %(b)s "%(a)s"' \
      --error-logfile -
    ;;
  *)
    exec "$@"
    ;;
esac
