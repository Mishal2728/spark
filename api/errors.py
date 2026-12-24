from django.views import defaults

from .http import error


def _api_error(code, message, status):
    response = error(code, message, status=status)
    response["Cache-Control"] = "no-store"
    return response


def bad_request(request, exception):
    if request.path_info.startswith("/api/v1/"):
        return _api_error("bad_request", "Check the request and try again.", 400)
    return defaults.bad_request(request, exception)


def server_error(request):
    if request.path_info.startswith("/api/v1/"):
        return _api_error("server_error", "Spark could not complete the request. Try again shortly.", 500)
    return defaults.server_error(request)
