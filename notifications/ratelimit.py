"""Attempt counters for the login and password reset forms.

Counted per username, not per IP: behind the proxy every request comes from
the proxy's address. The counters live in the "ratelimit" cache, shared by the
gunicorn workers of a container.
"""

import hashlib

from django.conf import settings
from django.core.cache import caches


def _key(scope, value):
    digest = hashlib.sha256((value or "").strip().lower().encode()).hexdigest()
    return "ratelimit:%s:%s" % (scope, digest)


def attempts(scope, value):
    return caches["ratelimit"].get(_key(scope, value), 0)


def is_limited(scope, value, limit):
    return attempts(scope, value) >= limit


def hit(scope, value):
    cache = caches["ratelimit"]
    key = _key(scope, value)
    # add() only sets the expiry for the first attempt in the window
    cache.add(key, 0, settings.RATELIMIT_WINDOW)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, settings.RATELIMIT_WINDOW)
        return 1


def reset(scope, value):
    caches["ratelimit"].delete(_key(scope, value))
