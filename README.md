
BDR Registry Notifications
============================

[![Travis](https://travis-ci.org/eea/bdr.registry.notifications.svg?branch=master)](https://travis-ci.org/eea/bdr.registry.notifications)
[![Coverage](https://coveralls.io/repos/github/eea/bdr.registry.notifications/badge.svg?branch=master)](https://coveralls.io/github/eea/bdr.registry.notifications?branch=master)
[![Docker build](https://img.shields.io/docker/automated/eeacms/bdr.registry.notifications)](https://hub.docker.com/r/eeacms/bdr.registry.notifications)
[![Docker latest version](https://img.shields.io/docker/v/eeacms/bdr.registry.notifications)]()

WIP
---

Docker orchestration
--------------------

## 1. Prerequisites

1. Install [Docker](https://www.docker.com/).

2. Install [Docker Compose](https://docs.docker.com/compose/).

3. The image is built on a [Docker Hardened Image](https://docs.docker.com/dhi/)
   (`dhi.io`): log in with a Docker Hub account that has access to them:

        $ docker login dhi.io

## 3. Clone project

    $ git clone https://github.com/eea/bdr.registry.notifications
    $ cd bdr.registry.notifications/

## 2. Set database environemnt

    $ cp docker/init.sql.example docker/init.sql
    $ vim docker/init.sql

## 3. Set the other services:
    $ cp docker/app.env.example docker/app.env
    $ vim docker/app.env
    $ cp docker/redis.env.example docker/redis.env 
    $ vim redis.env.example

## 4. Start stack:
    $ cp docker-compose.override.yml.example docker-compose.override.yml
    $ vim docker-compose.override.yml
    $ docker-compose up -d

## 5. Initial setup

Step into app's container:

    $ docker exec -it not.app bash

Create initial database structure:

    $ python manage.py migrate

Load fixtures data into the database:

    $ python manage.py loaddata notifications/fixtures/companiesgroups.json

Create a super user to be able to use the app:

    $ python manage.py createsuperuser

Start as service:

    $ ./docker-entrypoint.sh

or in debug mode:

    $ python manage.py runserver 0.0.0.0:12301

## 6 Fetching data from BDR and ECR:

Fetch information from BDR:

    $ python manage.py fetch_bdr

Fetch information from ECR:

    $ python manage.py fetch_ecr

Fetch information from both sources:

    $ python manage.py fetch_all

There is also a URL "/fetch/" which triggers both scripts.

## 7 Running tests

Run tests:

    $ python manage.py test --settings=bdr.testsettings

Check coverage (the configuration is in `setup.cfg`):

    $ coverage run manage.py test --settings=bdr.testsettings
    $ coverage report

Lint: `flake8` and `black --check .` (also in `setup.cfg`).

`test/run-tests.sh <test image>` runs the lint, the tests and the coverage in
the image built with `REQFILE=requirements-dev.txt`, like Jenkins does, and
writes `test-reports/coverage.xml` and `test-reports/tests/junit.xml` for
SonarQube.


# Production

The configuration for production deployment is detailed in the BDR/BDR-TEST stack.

## Docker image

The application runs as a non-root user (uid/gid 10001, 1000 before 1.6.0)
and its code is read-only. It can run with a read-only root filesystem: mount
a tmpfs on `/tmp`, and a volume writable by uid 10001 on
`/var/local/bdr.registry.notifications/static` (`STATIC_ROOT`), the static
files served by the web server. A volume created from this image already has
the right owner; an existing one needs a `chown -R 10001:10001` once (or can be
deleted, its content is regenerated), otherwise the static files are not
updated and a warning is logged.

Required settings: `SECRET_KEY` and the `DATABASES_*` settings. At startup
`DJANGO_MIGRATE=yes` runs the migrations, `DJANGO_COLLECT_STATIC=yes`
updates the static files and `DJANGO_LOAD_FIXTURES=yes` loads the fixtures.

Security settings (environment):

* `CSP_REPORT_ONLY=True`: send the Content-Security-Policy as
  `Content-Security-Policy-Report-Only` (violations are reported, nothing is
  blocked), ex: if the BDR side menu (`USE_SIDEMENU`) needs scripts from
  another server. The reports go to `CSP_REPORT_URI`, by default the security
  endpoint of `SENTRY_DSN`;
* `CSP_EIONET_SERVERS`: the servers the Zope layout loads its scripts and
  styles from (default `https://www.eionet.europa.eu` and
  `https://bdr.eionet.europa.eu`);
* `SESSION_COOKIE_AGE`: session lifetime in seconds (default 12 hours);
* `SENTRY_ENVIRONMENT`: the Sentry environment (default `production`).

Commands:

* no command (or `web`): the web server (gunicorn) on `UWSGI_PORT` or
  `APP_PORT` (12301), its health check is `/healthz`;
* `qcluster`: the worker sending the e-mails, its health check is that Redis
  (`REDIS_HOST`) answers;
* `manage <command>`: a Django management command, e.g. `manage fetch_all`;
* any other command, e.g. `bash`.

Releases are built by Jenkins (`Jenkinsfile`): every branch and pull request
is built, linted and tested with coverage (`test/run-tests.sh`), smoke tested
(`test/smoke.sh`), scanned with Trivy and analysed by SonarQube (project
`bdr.registry.notifications`); a `X.Y.Z` tag on master is also published to
Docker Hub.


Local development and deployment without Docker
--------------------------------

1. Create a virtual environment:
    ```
    $ virtualenv bdr
    $ cd bdr
    $ source bin/activate
    ```

2. Clone the repository:
    ```
    $ git clone https://github.com/eea/bdr.registry.notifications
    $ cd bdr.registry.notifications
    ```

3. Install dependencies:
    ```
    $ pip install -r requirements.txt
    ```

4. Create a local configuration file:
    ```
    $ cd bdr
    $ vi localsettings.py
    ```

5. Set up the MySQL database and grant privileges:
    ```
    $ mysql -u root -p
    mysql> CREATE DATABASE DB_NAME CHARACTER SET utf8 COLLATE utf8_general_ci;
    mysql> CREATE USER 'DB_USER'@'%' IDENTIFIED BY 'DB_PASSWORD';
    mysql> GRANT ALL PRIVILEGES ON DB_NAME.* TO 'DB_USER'@'%';
    ```

    where:
    ```
    * DB_NAME: database name (e.g. **bdr_registry_notifications**)
    * DB_USER: database access user (e.g. **bdr**)
    * DB_PASSWORD: user's password (e.g. **bdr**)
    ```

    If you decide to change the password:
    ```
    mysql> SET PASSWORD FOR 'DB_USER'@'%' = 'NEW_DB_PASSWORD';
    ```

6. Create initial database structure:
    ```
    $ python manage.py migrate
    ```

7. Load fixtures data into the database:
    ```
    $ python manage.py loaddata notifications/fixtures/companiesgroups.json
    ```

8. Create a super user to gain access:
    ```
    $ python manage.py createsuperuser
    ```

9. Start server in debug more:
    ```
    $ python manage.py runserver 0.0.0.0:12301
    ```

10. In your browser type http://localhost:12301/notifications/.

Testing
-------
    ```
    $ python manage.py test --settings=bdr.testsettings
    ```

Sending emails issues
---------------------

For sending a large number of emails (>3000) make sure that the Memory reservation and Memory Limit are set at 2GB

## Copyright and license

The Initial Owner of the Original Code is European Environment Agency (EEA).
All Rights Reserved.

The Original Code is free software;
you can redistribute it and/or modify it under the terms of the GNU
General Public License as published by the Free Software Foundation;
either version 2 of the License, or (at your option) any later
version.


## Funding

[European Environment Agency (EU)](http://eea.europa.eu)
