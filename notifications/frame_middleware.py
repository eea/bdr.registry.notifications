import logging

import requests
from django.conf import settings
from frame import middleware
from frame.utils import get_forwarded_cookies

logger = logging.getLogger(__name__)


class UserMiddleware(middleware.UserMiddleware):
    """eea.frame's UserMiddleware, with a timeout on the request to the frame
    (it runs on every request, a slow frame would block the workers),
    certificate verification unless FRAME_VERIFY_SSL is turned off, and an
    unexpected answer treated like no answer (eea.frame would fail every
    page on a missing key)."""

    FRAME_KEYS = ("user_id", "user_roles", "groups")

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
            return {}
        if not isinstance(data, dict) or not all(
            key in data for key in self.FRAME_KEYS
        ):
            logger.error("Unexpected answer from the frame %s", settings.FRAME_URL)
            return {}
        if not isinstance(data["user_id"], (str, type(None))):
            logger.error("Unexpected user_id from the frame %s", settings.FRAME_URL)
            return {}
        data.setdefault("frame_html", "")
        return data
