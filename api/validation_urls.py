from django.urls import path

from . import validation

urlpatterns = [
    path("products/<slug:slug>/feedback/", validation.feedback, name="product-feedback"),
    path("products/<slug:slug>/contributions/", validation.contributions, name="product-contributions"),
    path("products/<slug:slug>/analytics/", validation.analytics, name="product-analytics"),
    path("feedback/<int:pk>/", validation.thread, {"kind": "feedback"}, name="feedback-thread"),
    path("feedback/<int:pk>/replies/", validation.replies, {"kind": "feedback"}, name="feedback-replies"),
    path("contributions/<int:pk>/", validation.thread, {"kind": "contribution"}, name="contribution-thread"),
    path("contributions/<int:pk>/replies/", validation.replies, {"kind": "contribution"}, name="contribution-replies"),
    path("contributions/<int:pk>/vote/", validation.vote, name="contribution-vote"),
    path("contributions/<int:pk>/status/", validation.status, name="contribution-status"),
]
