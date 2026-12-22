#!/bin/sh
# Run the lint checks and the Django test suite in the test image, the way the
# app runs: non-root, read-only root filesystem, no network. The tests use an
# in-memory SQLite database.
#
# Usage: test/run-tests.sh <test image>
#
# Writes the reports for SonarQube/Jenkins to $REPORTS_DIR (default
# test-reports/): coverage.xml and tests/junit.xml.
#
# No bind mounts: on Jenkins the agent runs in a container, so its workspace
# does not exist for the Docker daemon.
set -eu

IMAGE="$1"
NAME="${TESTS_NAME:-notifications-tests-$$}"
REPORTS="$NAME-reports"
REPORTS_DIR="${REPORTS_DIR:-test-reports}"

cleanup() {
  docker rm -f -v "$REPORTS" > /dev/null 2>&1 || true
  docker volume rm "$REPORTS" > /dev/null 2>&1 || true
}
trap cleanup EXIT

# Every step is a Python command run in the image. The reports go to a
# volume, made writable by the app user, and are copied out at the end.
APP_UID=$(docker run --rm --entrypoint id "$IMAGE" -u)
docker volume create "$REPORTS" > /dev/null
docker run --rm -v "$REPORTS:/reports" --user 0 --entrypoint python "$IMAGE" \
  -c "import os; os.chown('/reports', $APP_UID, $APP_UID)"

run() {
  docker run --rm --network none --read-only --tmpfs /tmp \
    -v "$REPORTS:/reports" \
    -e COVERAGE_FILE=/reports/.coverage \
    -e TEST_OUTPUT_DIR=/reports/tests \
    --entrypoint python "$IMAGE" "$@"
}

run -m flake8
run -m black --check -q .

rc=0
run -m coverage run manage.py test --settings=bdr.testsettings --noinput \
  --testrunner xmlrunner.extra.djangotestrunner.XMLTestRunner || rc=$?
run -m coverage xml -q -o /reports/coverage.xml || true
echo "Coverage: $(run -m coverage report --format=total || echo '?')%"

# copy the reports out (also when tests failed)
rm -rf "$REPORTS_DIR" && mkdir -p "$REPORTS_DIR"
docker create --name "$REPORTS" -v "$REPORTS:/reports" "$IMAGE" > /dev/null
docker cp "$REPORTS:/reports/." "$REPORTS_DIR/"
rm -f "$REPORTS_DIR/.coverage"
ls -l "$REPORTS_DIR" "$REPORTS_DIR/tests"

exit $rc
