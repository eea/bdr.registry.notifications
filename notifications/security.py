"""Security headers that Django does not set by itself, and the sources of
the Content-Security-Policy (sent by Django's ContentSecurityPolicyMiddleware,
see SECURE_CSP in the settings)."""

from urllib.parse import urlsplit

from django.http import HttpResponseBadRequest

# The app uses none of these browser features
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
    "microphone=(), payment=(), usb=()"
)


def dsn_origin(dsn):
    """The origin (scheme://host[:port]) of a Sentry DSN, or None."""
    try:
        parts = urlsplit(dsn or "")
        if not (parts.scheme and parts.hostname):
            return None
        port = ":{}".format(parts.port) if parts.port else ""
        return "{}://{}{}".format(parts.scheme, parts.hostname, port)
    except ValueError:
        return None


def sentry_csp_report_uri(dsn):
    """The Sentry security (CSP report) endpoint of a DSN, or None."""
    try:
        parts = urlsplit(dsn or "")
        project_id = parts.path.strip("/").split("/")[-1]
        if not (parts.scheme and parts.hostname and parts.username and project_id):
            return None
        port = ":{}".format(parts.port) if parts.port else ""
        return "{}://{}{}/api/{}/security/?sentry_key={}".format(
            parts.scheme, parts.hostname, port, project_id, parts.username
        )
    except ValueError:
        return None


def _has_nul(request):
    if "\x00" in request.path:
        return True
    querydicts = [request.GET]
    # only form posts: a multipart body (file upload) is not parsed here,
    # before the authentication
    if request.content_type == "application/x-www-form-urlencoded":
        querydicts.append(request.POST)
    try:
        for querydict in querydicts:
            for key, values in querydict.lists():
                if "\x00" in key or any("\x00" in value for value in values):
                    return True
    except Exception:
        # a body Django cannot parse is answered by the view as usual
        return False
    return False


class SecurityHeadersMiddleware:
    """- 400 for a NUL character in the path, the query string or a form (the
      database driver refuses it, which would be a 500);
    - pages are never stored by browsers or proxies (they show registry
      contacts), unless the view set its own Cache-Control;
    - Permissions-Policy."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if _has_nul(request):
            return HttpResponseBadRequest("Bad request", content_type="text/plain")
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response
