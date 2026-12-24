from django.contrib import admin
from django.urls import include, path

from accounts import views

admin.site.site_header = "Spark administration"
admin.site.site_title = "Spark administration"
admin.site.index_title = "Platform management"

urlpatterns = [
    path("api/v1/", include("api.urls")),
    path("admin/queue/", admin.site.admin_view(views.moderation), name="moderation"),
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("products.urls")),
    path("", include("community.urls")),
    path("", include("validation.urls")),
]

handler400 = "api.errors.bad_request"
handler500 = "api.errors.server_error"
