"""Error reporting (Sentry) without personal data.

sentry-sdk 3 sets what is collected with ``data_collection``: no user details
or IP address, no cookies, no request bodies (form fields: contacts,
passwords), no query parameters or SQL values, sensitive headers and stack
frame variables filtered. Its filters look only at the top-level names, so
``scrub_event`` also filters nested values."""

import re

FILTERED = "[Filtered]"

# partial, case-insensitive match; added to sentry-sdk's own list (auth,
# token, secret, password, key, csrf, session...)
# "email": the contacts' addresses (email, recipient_email, email_body...)
EXTRA_TERMS = ["cookie", "forwarded", "real-ip", "real_ip", "remote_addr", "email"]

# exact (lower case) names filtered at any depth of an event
SENSITIVE_KEYS = {
    "password",
    "passwd",
    "new_password",
    "new_password_confirm",
    "password_confirm",
    "secret",
    "secret_key",
    "api_key",
    "apikey",
    "auth",
    "authorization",
    "credentials",
    "token",
    "csrf",
    "csrf_token",
    "csrftoken",
    "session",
    "sessionid",
    "cookie",
    "set_cookie",
    "x_forwarded_for",
    "x-forwarded-for",
    "x_real_ip",
    "x-real-ip",
    "remote_addr",
    "ip_address",
    "email",
}


# sensitive URL parameters inside text (like the repr of a request in the
# stack frame variables: <Request 'https://...?token=...'>, or a query string)
SENSITIVE_PARAM = re.compile(
    r"((?:^|[?&'\"])[^=&\s'\"]*(?:token|password|passwd|secret|key|csrf|session|auth)"
    r"[^=&\s'\"]*=)[^&#\s'\"]*",
    re.IGNORECASE,
)


def data_collection():
    denylist = {"mode": "denylist", "terms": EXTRA_TERMS}
    return {
        "user_info": False,
        "cookies": {"mode": "off"},
        "http_headers": {"request": denylist, "response": denylist},
        # form bodies hold contacts and passwords, query parameters names
        "http_bodies": [],
        "url_query_params": {"mode": "off"},
        "database_query_data": False,
        "stack_frame_variables": denylist,
    }


def scrub(value):
    if isinstance(value, dict):
        return {
            key: (
                FILTERED
                if isinstance(key, str) and key.lower() in SENSITIVE_KEYS
                else scrub(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return SENSITIVE_PARAM.sub(r"\1" + FILTERED, value)
    return value


def scrub_event(event, hint):
    return scrub(event)


def init_sentry(dsn, environment=None):
    if not dsn:
        return
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        data_collection=data_collection(),
        before_send=scrub_event,
        environment=environment or "production",
    )
