from django.views import View

from notifications.context import sentry

from .base import CompaniesView, DashboardView, PersonsView
from .cycle import CycleAdd, CycleDetailView, StageAdd
from .emailtemplate import (
    CycleEmailTemplateEdit,
    CycleEmailTemplateTest,
    CycleEmailTemplateTrigger,
    CycleEmailTemplateTriggerNotificationsJson,
    CycleEmailTemplateView,
    ViewSentNotificationForCompany,
)
from .fetch import FetchView, editor_upload

__all__ = [
    "CompaniesView",
    "Crashme",
    "CycleAdd",
    "CycleDetailView",
    "CycleEmailTemplateEdit",
    "CycleEmailTemplateTest",
    "CycleEmailTemplateTrigger",
    "CycleEmailTemplateTriggerNotificationsJson",
    "CycleEmailTemplateView",
    "DashboardView",
    "FetchView",
    "PersonsView",
    "StageAdd",
    "ViewSentNotificationForCompany",
    "editor_upload",
    "handler500",
    "logout_view",
]

from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponse, HttpResponseServerError
from django.middleware.csp import get_nonce
from django.shortcuts import redirect, render
from django.template import TemplateDoesNotExist, loader
from django.views.decorators.http import require_http_methods


@require_http_methods(["GET", "POST"])
def logout_view(request):
    """Logs out on POST only (the form of the layout): a GET, ex: from a link
    on another site, only asks for confirmation."""
    if request.method != "POST":
        return render(request, "notifications/logout.html")
    logout(request)
    messages.add_message(request, messages.INFO, "You have been logged out.")
    return redirect("notifications:dashboard")


class Crashme(View):
    def get(self, request):
        if request.user.is_superuser:
            raise RuntimeError("Crashing as requested")
        else:
            return HttpResponse("Must be administrator")


def handler500(request, template_name="notifications/500.html"):
    try:
        template = loader.get_template(template_name)
    except TemplateDoesNotExist:
        return HttpResponseServerError(
            "<h1>Server Error (500)</h1>", content_type="text/html"
        )

    # no context processors: the error may come from them
    context = dict(sentry(request), csp_nonce=get_nonce(request))
    return HttpResponseServerError(template.render(context=context))
