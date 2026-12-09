import sentry_sdk
from getenv import env


def use_sidemenu(request):
    return {"USE_SIDEMENU": env("USE_SIDEMENU")}


def sentry(request):
    # the id of the error being reported, for the 500 page's feedback dialog
    sentry_id = sentry_sdk.last_event_id() or ""
    return {
        "sentry_id": sentry_id,
        "sentry_public_id": env("SENTRY_PUBLIC_DSN", ""),
    }


def debug(request):
    return {"debug": env("DEBUG")}


def utils(request):
    return {
        "bcc_email_address": env("BCC", ""),
        "USE_ZOPE_LOGIN": env("USE_ZOPE_LOGIN", ""),
        "BDR_SERVER_URL": env("BDR_SERVER_URL", ""),
    }
