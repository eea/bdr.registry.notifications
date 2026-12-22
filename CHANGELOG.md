Changelog
=========

1.6.0 (unreleased)
------------------
* Docker image: the app runs as uid/gid 10001 (was 1000): an existing static
  files volume needs a `chown -R 10001:10001` once
* Security: Content-Security-Policy (Django's own, with a nonce on the inline
  scripts; CSP_REPORT_ONLY to only report), Permissions-Policy, pages not
  stored by browsers (Cache-Control: no-store), 400 for a NUL character in a
  request, the CSRF cookie is HttpOnly, sessions last 12 hours
  (SESSION_COOKIE_AGE)
* Security: logout is a POST (the toolbar button); a GET only asks for
  confirmation. The print and full screen links no longer use javascript: URLs
* Sentry: nested personal data (passwords, tokens, e-mail addresses) is
  filtered from the events; SENTRY_ENVIRONMENT
* The recipient table answers 400 to invalid paging/sorting parameters
  instead of an error, and can show all rows; unknown templates are a 404;
  a CSV filter file that is not UTF-8 is a 400
* Fix: the test e-mail page crashed when the random company had no contacts;
  reusing a template with an invalid id crashed
* Fix: adding a reporting cycle in the admin crashed (the templates are
  created with each stage, like on the "Add reporting cycle" page)
* Fix: the login form without ?next= redirected to a missing page; the error
  page (500) was never used
* Fix: the create_test_companies command (could not create the contacts)
* Jenkins: flake8, black and the tests with coverage (test/run-tests.sh), and
  a SonarQube analysis with the coverage and the test results
* Fix: a company or contact name with a line break stopped the sending
  (nobody got the e-mail, but every notification was recorded): the names
  are put in the subject on one line
* E-mail templates whose parameters cannot be filled in (unknown {PARAMETER},
  single braces, ex: CSS) are refused when saved and are not sent or tested
  (they used to fail halfway and stay "processing"); the text of a template
  is never changed
* The login links encode the current address (came_from/next could carry
  extra parameters)
* An unexpected answer of the frame (FRAME_URL) is treated like no answer
  instead of failing every page
* No empty BCC recipient when BCC is not set
* sentry-sdk 3.1.0, redis 8.2.1, Sentry browser SDK 11.29.0
  [dianaboiangiu]

1.5.1 (2026-12-17)
------------------
* Docker image: install the security updates over HTTPS (the Jenkins agents
  get 403 Forbidden on plain HTTP to dhi.io); if the package repositories
  cannot be reached the build goes on and the Trivy scan decides
* Docker image: never copy the Jenkins docker login (.docker/) into the image
* Smoke test: reach Postgres and Redis through short network aliases (the
  Jenkins container names are longer than a DNS label)
  [dianaboiangiu]

1.5.0 (2026-12-09)
------------------
* Security: the recipient list and the sending of a template are staff
  only; only companies of the template's group can be notified, and a sent
  template cannot be sent again
* Security: escape the registry values (contact and company names) in the
  recipient table, the e-mails and the preview; no more eval() for the
  template parameters
* Security: require SECRET_KEY outside DEBUG; Secure session and CSRF cookies
  when DEBUG is off; /fetch/ refuses every request when NOTIFICATIONS_TOKEN is
  not set; rate limit failed logins (per username); verify the frame TLS
  certificate by default (FRAME_VERIFY_SSL) and time out its request
  (FRAME_TIMEOUT); time out the side menu request
* Upgrade to Python 3.15, Django 6.1 and the latest versions of all packages;
  requires PostgreSQL 15 or later; docker/init.sql.example creates the database
  owned by the application user (on PostgreSQL 15+ only the owner can create
  tables in the public schema)
* Replace the deprecated raven client with sentry-sdk, and raven.js with the
  Sentry browser SDK (served with the static files, in both layouts)
* jQuery 3.7.1, DataTables 1.13.11 and jQuery UI 1.14.2 served with the static
  files instead of from external CDNs
* Replace the end-of-life CKEditor 4 (django-ckeditor) with CKEditor 5
  (django-ckeditor-5, self-hosted, GPL): same toolbar, the HTML of the
  existing templates is kept (General HTML Support), no file uploads;
  migration 0015 (no database change)
* Migration 0014: history table indexes (django-simple-history) and the
  default year of a cycle is the current year, not the server start year
* Docker image: Docker Hardened Images (dhi.io) base, multi-stage build, runs
  as a non-root user (uid 1000) with read-only code, can run with a read-only
  root filesystem; gunicorn instead of uWSGI; no Postfix, netcat or build
  tools in the image; /healthz health check; the "cronjob" command is
  removed (the cron jobs use their own image)
* Jenkins pipeline: build, tests, smoke test, Trivy scan, release of X.Y.Z
  tags to Docker Hub; Dependabot updates for the Python requirements
* Remove dead code (views/actions.py, scratch.py) and old CI configuration
* Deploying this version: set SECRET_KEY, make the static files volume
  writable by uid 1000
  [dianaboiangiu]

1.4.7 (2026-02-17)
------------------
* Switch from alpine to slim
  [dianaboiangiu]

1.4.6 (2026-02-10)
------------------
* Remove ECR_ACCEPTED_COMPANIES_STATUS
  [dianaboiangiu]

1.4.5 (2025-04-15)
------------------
* Add blessed package for q_info command
  [dianaboiangiu]

1.4.4 (2025-04-15)
------------------
* Supress ckeditor warning that causes health-check to fail
  [dianaboiangiu]

1.4.3 (2025-04-10)
------------------
* Fix middleware order
  [dianaboiangiu]

1.4.2 (2025-04-10)
------------------
* Fix debug toolbar
  [dianaboiangiu]

1.4.1 (2025-04-09)
------------------
* Upgrade eea.frame package
  [dianaboiangiu]

1.4.0 (2025-04-01)
------------------
* Upgraded packages
* Upgraded python version
  [dianaboiangiu]

1.3.4 (2025-04-07)
------------------
* Extend length of notification subject
  [dianaboiangiu]

1.3.3 (2024-09-23)
------------------
* Add endpoint for triggering the fetch of BDR and ECR data
  [dianaboiangiu]

1.3.2 (2023-02-14)
------------------
* Fix ODS/FGAS companies have the same ID
* Fix timeout on fetch ecr
  [dianaboiangiu]

1.3.1 (2022-02-15)
------------------
* Set higher django q timeout
  [dianaboiangiu]

1.3.0 (2021-06-24)
------------------
* Upgrade Django to 3.2
* Upgrade python to 3.8
* Upgrade all other packages to the latest version
* Add black and flake8 for formatting
  [gabrielastrezea]

1.2.14 (2021-02-15)
-------------------
* Fetch GB as EU/NON-EU based on representative existence
  [dianaboiangiu]

1.2.13 (2021-02-15)
-------------------
* Fix GB country type
  [dianaboiangiu]

1.2.12 (2020-08-27)
-------------------
* Use zope login/logout
  [dianaboiangiu]

1.2.11 (2020-08-21)
-------------------
* Move BDR API call from auth to token
  [dianaboiangiu]

1.2.10 (2020-06-25)
-------------------
* Remove None from contact name
  [dianaboiangiu]

1.2.9 (2020-06-25)
------------------
* Fix email send test and data table
  [dianaboiangiu]

1.2.8 (2020-06-22)
------------------
* Prepare for vans/cars notifications
  [dianaboiangiu]

1.2.7 (2020-03-16)
------------------
* Fix pagination url for production
  [dianaboiangiu]

1.2.6 (2020-03-16)
------------------
* Paginate e-mail listing for trigger page for before/after notifications are sent
  [dianaboiangiu]

1.2.5 (2020-03-13)
------------------
* Fix user uniqueness check
  [dianaboiangiu]

1.2.4 (2020-03-09)
------------------
* Add BCC email address to global template context
  [dianaboiangiu]

1.2.3 (2020-02-12)
------------------
* Fix PersonCompany integrity error on save on fetch_ecr
  [dianaboiangiu]

1.2.2 (2020-02-12)
------------------
* Add current user to through model person-company 
  [dianaboiangiu]

1.2.1 (2020-02-12)
------------------
* Fix inactive companies from ODS/FGAS
  [dianaboiangiu]

1.2.0 (2019-08-22)
------------------
* Grab sidemenu from bdr
  [dianaboiangiu]

1.1.32 (2019-07-09)
------------------
* Fix security issues (Django)
  [catalinjitea]

1.1.31 (2019-06-20)
------------------
* Split cars and vans groups
  [catalinjitea]

1.1.30 (2019-05-21)
------------------
* Updated entry for fetch in docker-compose
  [olimpiurob]

1.1.29 (2019-04-15)
------------------
* Allow ECR Revision companies in the application
  [dianaboiangiu]

1.1.28 (2019-04-11)
------------------
* Grab all companies in fetch
  [dianaboiangiu]

1.1.27 (2019-04-11)
------------------
* Fix ecr companies create or update
  [dianaboiangiu]

1.1.26 (2019-04-11)
------------------
* Add command for fetching both BDR and ECR companies
  [dianaboiangiu]

1.1.25 (2019-04-11)
------------------
* Fix entrypoint for fetch service
  [dianaboiangiu]

1.1.24 (2019-04-11)
------------------
* Take old commits
  [dianaboiangiu]

1.1.23 (2019-04-11)
------------------
* Set logger for commands
  [dianaboiangiu]

1.1.22 (2019-04-11)
------------------
* Fix fetch service
  [nico4]

1.1.21 (2019-04-09)
------------------
* Improve fetching
* Check companies fetched from ECR
  [dianaboiangiu]

1.1.20 (2019-04-04)
------------------
* Reuse email template
  [dianaboiangiu]

1.1.19 (2019-04-03)
------------------
* Set OTRS email headers
  [dianaboiangiu]

1.1.18 (2019-04-02)
-------------------
* Remove unique from email
  [dianaboiangiu]

1.1.17 (2019-04-02)
------------------
* Fix create person
  [dianaboiangiu]

1.1.16 (2019-03-28)
------------------
* Allow admin to delete cyclenotifications
  [dianaboiangiu]

1.1.15 (2019-03-28)
------------------
* Fix person fetch email/username
  [dianaboiangiu]

1.1.14 (2019-03-27)
------------------
* Fix fetch ecr persons
  [dianaboiangiu]

1.1.13 (2019-03-27)
------------------
* Add representative details to company
  [dianaboiangiu]

1.1.12 (2019-03-27)
------------------
* Fix details in pages
  [dianaboiangiu]

1.1.11 (2019-03-26)
------------------
* Add DEBUG to context
  [dianaboiangiu]

1.1.10 (2019-03-26)
------------------
* Fix text trigger page
  [dianaboiangiu]

1.1.9 (2019-03-26)
-----------------
* Do not send bcc in test template
  [dianaboiangiu]

1.1.8 (2019-03-26)
-----------------
* Add details on template trigger page
  [dianaboiangiu]

1.1.7 (2019-03-26)
-----------------
* Add BCC to send mail
  [dianaboiangiu]

1.1.6 (2019-03-25)
-----------------
* Remove buttons from ckeditor
  [dianaboiangiu]

1.1.5 (2019-03-25)
-----------------
* Fix companies title
  [dianaboiangiu]

1.1.4 (2019-03-25)
-----------------
* Refactor design
  [dianaboiangiu]

1.1.3 (2019-03-25)
-----------------
* Fix mail filtering for many-to-many relations
* Improve frontend
  [dianaboiangiu]

1.1.2 (2019-03-22)
-----------------
* Add mail filtering
* Fix bugs
  [dianaboiangiu]

1.1.1 (2019-02-26)
-----------------
* Optimize async
  [dianaboiangiu]

1.1.0 (2019-02-26)
------------------
* Switch from gunicorn to uwsgi
  [dianaboiangiu]

1.0.11(2019-02-26)
-----------------
* Add timeout to gunicorn
  [dianaboiangiu]

1.0.10 (2019-02-25)
-----------------
* Add params to subject
  [dianaboiangiu]

1.0.9 (2019-02-25)
-----------------
* Fix email templates editing and creation
  [dianaboiangiu]

1.0.8 (2019-02-22)
-----------------
* Rewrite alpine entrypoint commands
  [dianaboiangiu]

1.0.7 (2019-02-22)
-----------------
* Set entrypoint variables
  [dianaboiangiu]

1.0.6 (2019-02-22)
------------------
* Fix alpine sh
  [dianaboiangiu]

1.0.5 (2019-02-22)
------------------
* Fix fetching errors
* Refactor docker-compose
  [dianaboiangiu]

1.0.2 (2019-01-16)
------------------
* Upgrade gunicorn to 19.5.0
  [dianaboiangiu]

1.0.1 (2019-01-15)
------------------
* Semantic Versioning
* Upgrade Django to 1.11
  [dianaboiangiu]

1.0.dev0 - (unreleased)
-----------------------
* Initial commit
  [chiridra refs #84117]
