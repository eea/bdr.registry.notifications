# Settings module for running tests
# Use:  python manage.py test --settings=bdr.testsettings

import os

os.environ.setdefault("SECRET_KEY", "app_tests_secret_key")

from .settings import *  # noqa: E402

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.path.join(BASE_DIR, "db.sqlite3"),
    }
}

ASYNC_EMAILS = False
ALLOW_EDITING_COMPANIES = True

SECRET_KEY = "app_tests_secret_key"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
CACHES["ratelimit"] = {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "ratelimit-tests",
}
