from django.conf import settings
from django.shortcuts import redirect
from . import license

class LicenseMiddleware:
    def __init__(self, get_response): self.get_response = get_response
    def __call__(self, request):
        if settings.LICENSE_REQUIRED and not request.path.startswith(("/static/", "/activate/")) and not license.status()[0]:
            return redirect("/activate/")
        return self.get_response(request)
