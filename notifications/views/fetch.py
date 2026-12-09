import hmac
import json

from django.conf import settings
from django.core.management import call_command
from django.http import HttpResponseForbidden, HttpResponse, JsonResponse
from django.views import View


class FetchView(View):
    def get(self, request, *args, **kwargs):
        # Check for authorization token in request headers
        auth_token = request.headers.get("Authorization", "")
        token = settings.NOTIFICATIONS_TOKEN
        # Fail closed: without a configured token, refuse every request.
        if not token or not hmac.compare_digest(
            auth_token.encode(), "Bearer {}".format(token).encode()
        ):
            return HttpResponseForbidden("Authorization token is missing")

        bdr_result = call_command("fetch_bdr")
        ecr_result = call_command("fetch_ecr")
        data = {
            "bdr": bdr_result,
            "ecr": ecr_result,
        }
        return HttpResponse(json.dumps(data, indent=2), content_type="application/json")


def editor_upload(request):
    """The upload URL of the e-mail template editor: uploads are disabled."""
    return JsonResponse(
        {"error": {"message": "File uploads are not allowed."}}, status=403
    )
