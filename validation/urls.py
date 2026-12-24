from django.urls import path

from . import views


app_name = "validation"
urlpatterns = [
    path("product/<int:product_id>/community/", views.community, name="community"),
    path("product/<int:product_id>/feedback/", views.submit, name="submit"),
    path("product/<int:product_id>/participate/<str:tab>/", views.contribute, name="contribute"),
    path("product/<int:product_id>/results/", views.analytics, name="analytics"),
    path("discussion/<int:entry_id>/", views.thread, {"entry_type": "contribution"}, name="thread"),
    path("feedback/<int:entry_id>/", views.thread, {"entry_type": "feedback"}, name="feedback_thread"),
    path("discussion/<int:entry_id>/vote/", views.vote, name="vote"),
    path("discussion/<int:entry_id>/status/", views.status, name="status"),
]
