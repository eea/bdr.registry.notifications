import logging

import requests
from django.conf import settings
from frame import middleware
from frame.utils import get_forwarded_cookies

logger = logging.getLogger(__name__)


class UserMiddleware(middleware.UserMiddleware):
    """eea.frame's UserMiddleware, with a timeout on the request to the frame
    (it runs on every request, a slow frame would block the workers) and
    certificate verification unless FRAME_VERIFY_SSL is turned off."""

    def _fetch_data(self):
        request = middleware.get_current_request()
        try:
            resp = requests.get(
                settings.FRAME_URL,
                cookies=get_forwarded_cookies(request),
                verify=getattr(settings, "FRAME_VERIFY_SSL", True),
                timeout=getattr(settings, "FRAME_TIMEOUT", 10),
            )
            data = resp.json()
        except Exception:
            logger.exception("Could not fetch the frame from %s", settings.FRAME_URL)
            data = {}
        else:
            data.setdefault("frame_html", "")
        return data
