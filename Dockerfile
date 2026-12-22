# Docker Hardened Images (DHI) - requires: docker login dhi.io
# See: https://docs.docker.com/dhi/
ARG REQFILE=requirements.txt
ARG PYTHON_IMAGE=dhi.io/python:3.15-debian13-dev

# ---- build stage ----
FROM ${PYTHON_IMAGE} AS builder

ARG REQFILE

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

COPY requirements*.txt /tmp/req/
RUN pip install --no-cache-dir -r /tmp/req/$REQFILE \
 && pip uninstall -y -q pip \
 && python -m compileall -q /opt/venv

# ---- runtime stage ----
# The -dev variant: it has a shell (bash), needed for the entrypoint and for
# debugging in the container. The app still runs as a non-root user that
# cannot use apt or change the code.
FROM ${PYTHON_IMAGE}
LABEL maintainer="EEA: IDM2 C-TEAM <eea-edw-c-team-alerts@googlegroups.com>"

ARG APP_UID=10001
ARG APP_GID=10001

ENV WORK_DIR=/var/local/bdr.registry.notifications \
    STATIC_ROOT=/var/local/bdr.registry.notifications/static \
    APP_PORT=12301 \
    PATH=/opt/venv/bin:$PATH \
    HOME=/tmp \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# - Remove the C/kernel/Python headers of the -dev variant (nothing is compiled
#   at runtime, and linux-libc-dev alone carries ~150 kernel CVEs for Trivy);
#   purging linux-libc-dev removes the whole header chain, Python stays.
# - Install the security updates published since the base image was built.
#   Over HTTPS: some networks (the Jenkins agents) refuse plain HTTP to dhi.io
#   (403 Forbidden). If the package repositories cannot be reached at all, the
#   build goes on without them (WARNING in the log): the image scan in the
#   pipeline still fails the build for any fixable HIGH/CRITICAL vulnerability.
# - DHI also lists its packages in /var/lib/dpkg/status.d (read by scanners
#   such as Trivy), which apt does not update: after the purge/upgrade above it
#   still shows the removed headers and the old versions. Every package in it
#   is also in the real dpkg database (/var/lib/dpkg/status), so it is removed
#   and scanners report what is actually installed.
# - The image has no useradd: add the app user and group directly. No login
#   shell, no password.
# - The system pip is not needed at runtime (scanners flag its vendored libraries).
RUN apt-get purge -y linux-libc-dev \
 && apt-get autoremove -y --purge \
 && sed -i 's#http://#https://#' /etc/apt/sources.list.d/*.sources \
 && { { apt-get update && apt-get upgrade -y; } \
      || echo "WARNING: the package repositories could not be reached, no security updates installed (the image scan decides)"; } \
 && rm -rf /var/lib/apt/lists/* \
 && rm -rf /var/lib/dpkg/status.d \
 && echo "app:x:${APP_GID}:" >> /etc/group \
 && echo "app:x:${APP_UID}:${APP_GID}:app:/tmp:/bin/false" >> /etc/passwd \
 && (python -m pip uninstall -y -q --break-system-packages pip || true)

COPY --from=builder /opt/venv /opt/venv

WORKDIR $WORK_DIR
# Code stays root-owned: the app user can read but not modify it.
COPY . $WORK_DIR/
# Static files are collected at build time; with DJANGO_COLLECT_STATIC=yes the
# entrypoint refreshes them when STATIC_ROOT is a volume shared with the web
# server. That is the only directory the app user may write to, everything
# else goes to /tmp and /dev/shm.
RUN mv $WORK_DIR/docker-entrypoint.sh /bin/docker-entrypoint.sh \
 && mv $WORK_DIR/docker/healthcheck.py /bin/healthcheck.py \
 && chmod 0755 /bin/docker-entrypoint.sh \
 && python -m compileall -q $WORK_DIR \
 && mkdir -p $STATIC_ROOT \
 && SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput -v 0 \
 && chown -R ${APP_UID}:${APP_GID} $STATIC_ROOT

USER ${APP_UID}:${APP_GID}

EXPOSE 12301

# The web server answers /healthz; the qcluster worker has no HTTP port, its
# check is that Redis answers.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD python /bin/healthcheck.py || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
