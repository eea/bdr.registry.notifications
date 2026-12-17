#!/bin/sh
# Start the image the way production runs it (non-root, read-only root
# filesystem, Postgres, Redis, migrations, static files volume, the web server
# and the qcluster worker) and check that it serves.
#
# Usage: test/smoke.sh <image>
#
# No bind mounts: on Jenkins the agent runs in a container, so its workspace
# does not exist for the Docker daemon. Requests are made from inside the app
# container, so no port is published on the host.
set -eu

IMAGE="$1"
POSTGRES_IMAGE="${POSTGRES_IMAGE:-postgres:16-alpine}"
REDIS_IMAGE="${REDIS_IMAGE:-redis:alpine}"
NAME="${SMOKE_NAME:-notifications-smoke-$$}"
NET="$NAME-net"
DB="$NAME-db"
REDIS="$NAME-redis"
APP="$NAME-app"
WORKER="$NAME-worker"
STATIC="$NAME-static"

cleanup() {
  docker rm -f -v "$APP" "$WORKER" "$DB" "$REDIS" > /dev/null 2>&1 || true
  docker volume rm "$STATIC" > /dev/null 2>&1 || true
  docker network rm "$NET" > /dev/null 2>&1 || true
}
fail() {
  echo "SMOKE TEST FAILED: $1" >&2
  for c in "$APP" "$WORKER"; do
    echo "----- $c logs -----" >&2
    docker logs "$c" >&2 2>&1 || true
  done
  exit 1
}
wait_healthy() {
  echo "Waiting for $1 to become healthy..."
  status=""
  for _ in $(seq 120); do
    status=$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$1")
    case "$status" in
      "running healthy") return 0 ;;
      exited* | dead* | *unhealthy) fail "$1 is '$status'" ;;
    esac
    sleep 2
  done
  fail "$1 not healthy after 4 minutes ('$status')"
}
trap cleanup EXIT

docker network create "$NET" > /dev/null
# Hosts are short network aliases: the container names hold the Jenkins build tag
# and can be longer than a DNS label (63 characters), which does not resolve.
docker run -d --name "$DB" --network "$NET" --network-alias db \
  -e POSTGRES_USER=bdr -e POSTGRES_PASSWORD=bdr -e POSTGRES_DB=notifications \
  "$POSTGRES_IMAGE" > /dev/null
docker run -d --name "$REDIS" --network "$NET" --network-alias redis "$REDIS_IMAGE" > /dev/null

ENV_FILE=$(mktemp)
cat > "$ENV_FILE" << EOF_ENV
SECRET_KEY=smoke-test-$$
DATABASES_ENGINE=django.db.backends.postgresql
DATABASES_HOST=db
DATABASES_NAME=notifications
DATABASES_USER=bdr
DATABASES_PASSWORD=bdr
REDIS_HOST=redis
NOTIFICATIONS_TOKEN=smoke-token-$$
EOF_ENV

# A new named volume is filled from the image, like the static files volume
# shared with Apache in production.
docker run -d --name "$APP" --network "$NET" \
  --read-only --tmpfs /tmp \
  -v "$STATIC:/var/local/bdr.registry.notifications/static" \
  --env-file "$ENV_FILE" \
  -e DJANGO_MIGRATE=yes -e DJANGO_COLLECT_STATIC=yes -e DJANGO_LOAD_FIXTURES=yes \
  "$IMAGE" > /dev/null
wait_healthy "$APP"

docker run -d --name "$WORKER" --network "$NET" \
  --read-only --tmpfs /tmp \
  --env-file "$ENV_FILE" \
  "$IMAGE" qcluster > /dev/null
rm -f "$ENV_FILE"
wait_healthy "$WORKER"

for c in "$APP" "$WORKER"; do
  [ "$(docker exec "$c" id -u)" != "0" ] || fail "$c runs as root"
done
docker exec "$APP" sh -c 'touch /var/local/bdr.registry.notifications/x' 2> /dev/null \
  && fail "the application directory is writable"
docker exec "$APP" test -f /var/local/bdr.registry.notifications/static/js/jquery.min.js \
  || fail "the static files were not collected"
docker logs "$APP" 2>&1 | grep -q "WARNING: could not update the static files" \
  && fail "the static files volume could not be updated"
docker logs "$WORKER" 2>&1 | grep -qi "Q Cluster .* running" \
  || fail "the qcluster worker did not start"

# The e-mails are sent by the worker: a task queued by the web app must run.
docker exec "$APP" python manage.py shell -c "
from django_q.tasks import async_task, result
task = async_task('math.copysign', 2, -1)
assert result(task, wait=60000) == -2.0, 'the task did not run'
print('ok   a task queued in Redis ran in the qcluster worker')
" || fail "background task"

# expected status code, method, path
docker exec -i "$APP" python - << 'EOF_PY' || fail "HTTP checks"
import sys
import urllib.error
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)

CHECKS = [
    (200, "GET", "/healthz"),
    (200, "GET", "/accounts/login/"),  # reads the database (session)
    (200, "GET", "/admin/login/"),
    (302, "GET", "/"),  # staff pages need a login
    (302, "GET", "/template/1/trigger/"),
    (403, "GET", "/fetch/"),  # needs the token
]

failed = False
for expected, method, path in CHECKS:
    request = urllib.request.Request("http://127.0.0.1:12301" + path, method=method)
    try:
        status = opener.open(request, timeout=30).status
    except urllib.error.HTTPError as e:
        status = e.code
    ok = status == expected
    failed = failed or not ok
    print(f"{'ok  ' if ok else 'FAIL'} {method} {path} -> {status} (expected {expected})")
sys.exit(1 if failed else 0)
EOF_PY

echo "Smoke test passed"
