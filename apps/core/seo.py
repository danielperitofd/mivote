"""Conservative indexing policy: private routes never become indexable."""
from django.conf import settings
from django.urls import resolve, Resolver404


PUBLIC_ROUTES = {"landing", "pricing"}


class RobotsPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            route = resolve(request.path_info).url_name
        except Resolver404:
            route = None
        if not (getattr(settings, "MIVOTE_PUBLIC_INDEXING_ENABLED", False)
                and not settings.DEBUG and route in PUBLIC_ROUTES):
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response
