from django.urls import path

from . import views

app_name = "products"
urlpatterns = [
    path("products/", views.discover, name="discover"),
    path("products/categories/", views.categories, name="categories"),
    path("products/category/<slug:slug>/", views.discover, name="category"),
    path("products/new/", views.edit, name="create"),
    path("products/manage/", views.manage, name="manage"),
    path("products/image/<int:pk>/", views.media, name="media"),
    path("products/image/<int:pk>/remove/", views.remove_media, name="remove_media"),
    path("products/p/<slug:slug>/", views.detail, name="detail"),
    path("products/p/<slug:slug>/edit/", views.edit, name="edit"),
    path("products/p/<slug:slug>/archive/", views.archive, name="archive"),
    path("products/p/<slug:slug>/delete/", views.delete, name="delete"),
    path("products/p/<slug:slug>/update/", views.update_create, name="update_create"),
    path("products/p/<slug:slug>/activity/<slug:kind>/", views.action, name="action"),
]
