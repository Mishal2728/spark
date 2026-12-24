from django.urls import include, path, re_path

from .http import endpoint, error, success

app_name = "api"


@endpoint("GET")
def index(request):
    return success({"version": 1, "authentication": "Bearer"})


@endpoint("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
def not_found(request):
    return error("not_found", "The requested API resource was not found.", status=404)


urlpatterns = [
    path("", index, name="index"),
    path("", include("api.account_urls")),
    path("", include("api.product_urls")),
    path("", include("api.validation_urls")),
    path("", include("api.community_urls")),
    path("", include("api.profile_action_urls")),
    re_path(r"^.*$", not_found),
]
